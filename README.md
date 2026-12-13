# Bikesharing Ciclocertosa

Webapp mobile-first che consente agli utenti del quartiere di prenotare e sbloccare le biciclette della ciclofficina in autonomia. Realizzata in Python con Streamlit (frontend wizard) e FastAPI (pannello admin).

---

## Indice

1. [Requisiti](#requisiti)
2. [Setup rapido](#setup-rapido)
3. [Avvio](#avvio)
4. [Scheduler giornaliero](#scheduler-giornaliero)
5. [Struttura del progetto](#struttura-del-progetto)

---

## Requisiti

- **Python 3.10 o superiore**
- pip
- Un account SMTP per l'invio dei codici OTP via email (es. Gmail, Autistici, ecc.)

---

## Setup rapido

### 1. Clona il repository

```bash
git clone <url-del-repo>
cd bikesharing
```

### 2. Crea e attiva il virtualenv

```bash
# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate

# Windows
python -m venv .venv
.venv\Scripts\activate
```

### 3. Installa le dipendenze

```bash
pip install -r requirements.txt
```

### 4. Configura le variabili d'ambiente

Crea un file `.env` nella radice del progetto (è già in `.gitignore`):

```dotenv
# Percorso del file SQLite (default: bikesharing.db nella working directory)
DB_PATH=bikesharing.db

# Configurazione SMTP per l'invio dei codici OTP
SMTP_HOST=smtp.tuoprovider.com
SMTP_PORT=587
SMTP_USER=tuo@indirizzo.email
SMTP_PASSWORD=la-tua-password
SMTP_FROM=tuo@indirizzo.email

# URL pannello admin (da aggiornare in produzione)
ADMIN_URL=http://localhost:8001/ui
```

### 5. Configura le credenziali admin

Le credenziali del pannello admin stanno in `secrets/admin-credentials.env` (già in `.gitignore`). Il file contiene solo l'**hash** delle password, mai la password in chiaro. Non va modificato a mano: si gestisce con `manage_admins.py`.

```bash
python manage_admins.py set nomeutente      # aggiunge un admin o ne cambia la password (minimo 12 caratteri)
python manage_admins.py remove nomeutente   # rimuove un admin
python manage_admins.py list                # elenca gli admin
```

Puoi avere quanti admin vuoi, almeno uno. Le modifiche hanno effetto al **riavvio** del pannello admin.

> **Aggiornamento da una versione precedente:** se il file usa ancora il vecchio formato `ADMIN_USER_n` / `ADMIN_PASS_n` con le password in chiaro, il pannello non si avvia. Convertilo una volta con `python manage_admins.py migrate`: crea una copia `admin-credentials.env.bak`, che contiene ancora le password in chiaro e va cancellata dopo aver verificato l'accesso.

### 6. Aggiungi il logo (facoltativo)

Copia il logo dell'associazione in `assets/logo.png`. Se il file non è presente, l'app si avvia comunque senza mostrarlo.

---

## Avvio

L'applicazione è composta da **due processi separati** che vanno avviati in parallelo.

### Frontend — Streamlit

```bash
streamlit run app.py
```

L'app sarà disponibile su [http://localhost:8501](http://localhost:8501).

### Pannello admin — FastAPI

```bash
uvicorn admin:app --port 8001 --reload
```

> `--reload` abilita il ricaricamento automatico ad ogni modifica del codice. **Rimuoverlo in produzione.**

Il pannello admin è su [http://localhost:8001/ui](http://localhost:8001/ui): elenco bici, cambio stato e codice, aggiunta (con foto facoltativa), rimozione e ultime prenotazioni. Il layout è responsive e si usa allo stesso modo da PC e da smartphone.
Si accede con un modulo di login (pulsante "Esci" per uscire); la sessione dura 12 ore e si chiude anche al riavvio di uvicorn.
Lo Swagger UI sulle API JSON resta disponibile su [http://localhost:8001/docs](http://localhost:8001/docs), con HTTP Basic Auth (pulsante "Authorize").
In entrambi i casi le credenziali sono quelle configurate in `secrets/admin-credentials.env`.

> **Nota:** il database viene inizializzato dal frontend Streamlit all'avvio (`db.init_db()`). Avviare prima `streamlit run app.py` per creare il database; il pannello admin presuppone che esista già.

### Aggiunta della prima bici

Dopo l'avvio, apri il pannello admin (`/ui`), autenticati e usa il modulo "Aggiungi bici" (oppure `POST /bikes` da Swagger) per aggiungere almeno una bicicletta prima di testare il wizard.

---

## Scheduler giornaliero

Lo script `scheduler.py` ripristina automaticamente lo stato `available` per le bici il cui orario di restituzione stimato è scaduto.

**Linux / macOS (cron) — ogni giorno alle 07:00:**

```cron
0 7 * * * cd /percorso/bikesharing && /percorso/venv/bin/python3 scheduler.py
```

**Windows — Utilità di pianificazione:**

- Trigger: Giornaliero, ore 07:00
- Azione: `C:\percorso\venv\Scripts\python.exe C:\percorso\bikesharing\scheduler.py`
- Avvia in: `C:\percorso\bikesharing`

Puoi anche eseguirlo manualmente per test:

```bash
python scheduler.py
```

---

## Struttura del progetto

```
bikesharing/
├── app.py                  # Frontend Streamlit (wizard prenotazione)
├── admin.py                # Pannello admin FastAPI (Swagger + HTTP Basic Auth)
├── admin_auth.py           # Hash e verifica password admin
├── manage_admins.py        # CLI per aggiungere/rimuovere admin e cambiare password
├── db.py                   # Layer di accesso dati SQLite
├── config.py               # Caricamento configurazione da .env
├── email_service.py        # Invio email OTP
├── scheduler.py            # Script manutenzione giornaliera
├── requirements.txt        # Dipendenze Python
├── .env                    # Variabili d'ambiente (NON in git)
├── bikesharing.db          # Database SQLite generato a runtime (NON in git)
├── .streamlit/
│   └── config.toml         # Tema Streamlit (dark, colori brand Ciclocertosa)
├── assets/
│   └── logo.png            # Logo associazione (da aggiungere manualmente)
└── secrets/
    └── admin-credentials.env  # Hash delle password admin (NON in git)
```

---

## Note di sicurezza

- I file `.env` e `secrets/admin-credentials.env` sono esclusi dal repository via `.gitignore`. Non committarli mai.
- Le password admin sono salvate come hash scrypt e verificate con `secrets.compare_digest`. Il tempo di risposta non cambia tra utente esistente e inesistente.
- I tentativi di accesso falliti vengono scritti nel log di uvicorn con nome utente e IP.
- In produzione esporre il pannello admin **solo in HTTPS** (per esempio dietro un reverse proxy): con HTTP Basic Auth su HTTP la password viaggia leggibile a ogni richiesta.
- Ruotare le password admin periodicamente con `python manage_admins.py set <utente>`.
