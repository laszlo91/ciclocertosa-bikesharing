# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Progetto

Webapp mobile-first per la ciclofficina Ciclocertosa: gli utenti del quartiere prenotano una bici e ricevono il codice del catenaccio in autonomia. Codice, commenti, UI e messaggi sono in **italiano**: mantenere questa convenzione.

Requisiti di aspetto (da [project-context.md](project-context.md)): uso principale da smartphone, colori ad alto contrasto, font ad alta accessibilità, **nessuna emoji** nell'interfaccia (anche `page_icon=None`).

## Comandi

Python 3.10+, virtualenv in `.venv/` (Windows: `.venv\Scripts\activate`).

```bash
pip install -r requirements.txt
streamlit run app.py                      # frontend, http://localhost:8501
uvicorn admin:app --port 8001 --reload    # pannello admin su /ui (login con form), Swagger su /docs (Basic Auth)
python scheduler.py                       # manutenzione: ripristina bici con restituzione scaduta
```

Frontend e admin sono **due processi separati** da avviare in parallelo. Lo schema DB viene creato da `db.init_db()` (chiamato all'avvio di Streamlit e dallo scheduler, non da admin): avviare prima Streamlit su un DB nuovo. Per provare il wizard serve almeno una bici, da aggiungere dal pannello `/ui` (o `POST /bikes`).

Non ci sono test automatici, linter né build configurati.

## Configurazione

- `.env` (caricato da [config.py](config.py)): `DB_PATH`, `SMTP_HOST/PORT/USER/PASSWORD/FROM`, `ADMIN_URL`. Se l'SMTP non è configurato `config.SMTP_CONFIGURED` è `False`.
- `secrets/admin-credentials.env`: una riga `nomeutente='scrypt$...'` per admin (da 1 a N), solo hash, mai password in chiaro. Si gestisce con `python manage_admins.py set|remove|list|migrate <utente>`, non a mano. [admin_auth.py](admin_auth.py) (`hash_password`, `verify_password`, `load_admins`) è condiviso da [admin.py](admin.py) e [manage_admins.py](manage_admins.py). `admin.py` carica il file all'import e solleva `RuntimeError` se manca, è vuoto o contiene password in chiaro / il vecchio formato `ADMIN_USER_n`. Le modifiche valgono dal riavvio di uvicorn. Non far importare `admin.py` agli script, perché fallisce senza credenziali valide.
- `.streamlit/config.toml`: tema dark con i colori del brand (ignorato da git).
- `assets/logo.png` facoltativo; in `assets/` finiscono anche le foto delle bici caricate dall'admin (nome UUID).

## Architettura

Moduli flat nella root, nessun package:

- [db.py](db.py): unico layer di accesso a SQLite (tabelle `bikes`, `bookings`, `emails`). Ogni funzione apre la propria connessione con `_get_conn()` (WAL, foreign keys). Le migrazioni dello schema si fanno dentro `init_db()` con `ALTER TABLE` in try/except (vedi `photo_url`). Usato sia da `app.py` sia da `admin.py` sia da `scheduler.py`.
- [app.py](app.py): wizard Streamlit a step guidato da `st.session_state["step"]` (`landing` → `email` → `otp` (solo email non ancora verificate) → `return_time` → `disclaimer` → `unlock`). Navigazione con `_go(step)` / `_reset()`; CSS custom in `STYLE` iniettato con `unsafe_allow_html` (fare sempre `html.escape` sui valori dinamici). Le foto vengono lette da `assets/` e inserite come base64.
- [admin.py](admin.py): FastAPI con due ingressi e le stesse credenziali, verificate da `_check_password` (per un utente inesistente si verifica comunque un hash fittizio, così i tempi non rivelano i nomi validi; i fallimenti vanno nel log `uvicorn.error`).
  - API JSON + Swagger (`/docs`) dietro Basic Auth (dipendenza `Auth`): health, lista/aggiunta (multipart con foto opzionale)/rimozione bici, cambio stato, cambio codice, ultime N prenotazioni.
  - Pannello HTML responsive sotto `/ui` (`/` reindirizza lì), da usare al posto di Swagger: login con form (`/ui/login`, `/ui/logout`) e cookie di sessione firmato HMAC (dipendenza `UiUser`, cookie `HttpOnly`, `SameSite=Strict`, `path=/ui`, durata 12 h). La chiave è casuale a ogni avvio, quindi riavviare uvicorn (anche il `--reload`) chiude le sessioni. Non usare il popup Basic Auth del browser per `/ui`: Chrome può non mostrarlo. Form classici con Post/Redirect/Get e messaggi in `?msg=`/`?err=`; i POST `/ui/*` passano anche dalla dipendenza `SameOrigin` (controllo `Origin`/`Referer`). Le rotte `/ui` usano le stesse funzioni di `db.py` delle API; la validazione foto è condivisa in `_save_photo`.
- [admin_ui.py](admin_ui.py): solo rendering HTML del pannello `/ui` (funzioni pure, CSS inline, `html.escape` su ogni valore dinamico, date convertite da UTC a ora locale). Non importa `admin.py`.
- [email_service.py](email_service.py): generazione OTP, invio OTP e conferma prenotazione via SMTP; solleva `EmailError`. La mail di conferma è non bloccante.
- [scheduler.py](scheduler.py): da schedulare ogni giorno alle 07:00 (cron / Utilità di pianificazione); exit code 1 su errore.

Invarianti importanti:

- **Concorrenza sulla prenotazione**: `db.create_booking` fa `UPDATE ... WHERE status='available'` e controlla `rowcount`; se la bici è già presa solleva `BikeUnavailableError`, e `app.py` riporta alla landing con `booking_error`. Non sostituire con un SELECT seguito da UPDATE. `remove_bike` usa `BEGIN IMMEDIATE` per lo stesso motivo.
- **Date**: `booked_at` ed `estimated_return_at` sono salvate come ISO **UTC naive** (senza tzinfo). `restore_overdue_bikes` considera attiva la prenotazione con `MAX(booked_at)` per bici e ripristina quelle con `DATE(estimated_return_at)` precedente a oggi (ora locale).
- Le email sono normalizzate con `lower().strip()` prima di salvarle.

## Documentazione di progetto

Le specifiche BMAD (ignorate da git) stanno in `_bmad-output/`: `specs/spec-bikesharing/` (SPEC, stack, user-flow) e `implementation-artifacts/` (spec per funzionalità e `deferred-work.md` con il lavoro rimandato). Leggerle prima di modificare un flusso esistente.
