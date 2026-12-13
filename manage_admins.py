"""
Gestione degli admin del pannello (secrets/admin-credentials.env).

Uso:
    python manage_admins.py set <utente>      aggiunge un admin o ne cambia la password
    python manage_admins.py remove <utente>   rimuove un admin
    python manage_admins.py list              elenca i nomi utente
    python manage_admins.py migrate           converte il vecchio formato ADMIN_USER_n/ADMIN_PASS_n

Le modifiche hanno effetto al riavvio del pannello admin (uvicorn).
"""
import argparse
import getpass
import shutil
import sys

from dotenv import dotenv_values

import admin_auth

MIN_PASSWORD_LEN = 12

_HEADER = (
    "# File gestito da manage_admins.py. NON committare in version control.\n"
    "# Una riga per admin: nomeutente='hash scrypt della password'.\n"
)


def _read() -> dict[str, str]:
    if not admin_auth.CREDS_PATH.exists():
        return {}
    return {k: v or "" for k, v in dotenv_values(admin_auth.CREDS_PATH, interpolate=False).items()}


def _write(admins: dict[str, str]) -> None:
    admin_auth.CREDS_PATH.parent.mkdir(parents=True, exist_ok=True)
    lines = [_HEADER] + [f"{user}='{hashed}'\n" for user, hashed in sorted(admins.items())]
    admin_auth.CREDS_PATH.write_text("".join(lines), encoding="utf-8")


def _ask_password(user: str) -> str:
    while True:
        pw = getpass.getpass(f"Nuova password per {user}: ")
        if len(pw) < MIN_PASSWORD_LEN:
            print(f"La password deve avere almeno {MIN_PASSWORD_LEN} caratteri.")
            continue
        if pw != getpass.getpass("Ripeti la password: "):
            print("Le password non coincidono.")
            continue
        return pw


def _check_current_format(admins: dict[str, str]) -> None:
    if any(not admin_auth.is_hash(v) for v in admins.values()):
        sys.exit("Il file è nel vecchio formato o contiene password in chiaro: eseguire prima 'migrate'.")


def cmd_set(user: str) -> None:
    if not admin_auth.USERNAME_RE.match(user):
        sys.exit("Nome utente non valido: usare solo lettere, numeri, '_', '.', '-'.")
    admins = _read()
    _check_current_format(admins)
    action = "aggiornata" if user in admins else "creato"
    admins[user] = admin_auth.hash_password(_ask_password(user))
    _write(admins)
    print(f"Admin {user} {action}. Riavviare il pannello admin per applicare la modifica.")


def cmd_remove(user: str) -> None:
    admins = _read()
    if user not in admins:
        sys.exit(f"Admin {user} non trovato.")
    if len(admins) == 1:
        sys.exit("Impossibile rimuovere l'ultimo admin.")
    del admins[user]
    _write(admins)
    print(f"Admin {user} rimosso. Riavviare il pannello admin per applicare la modifica.")


def cmd_list() -> None:
    for user in sorted(_read()):
        print(user)


def cmd_migrate() -> None:
    old = _read()
    if old and all(admin_auth.is_hash(v) for v in old.values()):
        print("Il file è già nel nuovo formato: niente da fare.")
        return
    # Rilegge con le stesse regole del vecchio admin.py (interpolazione attiva),
    # così le password convertite sono esattamente quelle che funzionavano prima.
    old = {k: v or "" for k, v in dotenv_values(admin_auth.CREDS_PATH).items()}
    admins: dict[str, str] = {}
    i = 1
    while f"ADMIN_USER_{i}" in old or f"ADMIN_PASS_{i}" in old:
        user, pw = old.get(f"ADMIN_USER_{i}", ""), old.get(f"ADMIN_PASS_{i}", "")
        if user and pw:
            if not admin_auth.USERNAME_RE.match(user):
                sys.exit(f"Nome utente non valido nel vecchio file: {user!r}")
            admins[user] = admin_auth.hash_password(pw)
        i += 1
    if not admins:
        sys.exit("Nessuna coppia ADMIN_USER_n/ADMIN_PASS_n trovata da convertire.")
    backup = admin_auth.CREDS_PATH.with_name(admin_auth.CREDS_PATH.name + ".bak")
    shutil.copy2(admin_auth.CREDS_PATH, backup)
    _write(admins)
    print(f"Convertiti {len(admins)} admin: {', '.join(sorted(admins))}.")
    print(f"Copia del vecchio file (con password in chiaro): {backup}")
    print("Verificato l'accesso, cancellare la copia.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Gestione admin del pannello bikesharing")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("set", help="aggiunge un admin o ne cambia la password").add_argument("user")
    sub.add_parser("remove", help="rimuove un admin").add_argument("user")
    sub.add_parser("list", help="elenca i nomi utente")
    sub.add_parser("migrate", help="converte il vecchio formato ADMIN_USER_n/ADMIN_PASS_n")
    args = parser.parse_args()

    if args.cmd == "set":
        cmd_set(args.user)
    elif args.cmd == "remove":
        cmd_remove(args.user)
    elif args.cmd == "list":
        cmd_list()
    else:
        cmd_migrate()


if __name__ == "__main__":
    main()
