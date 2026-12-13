"""
Pagine HTML del pannello admin (/ui), pensate per lo smartphone.

Solo rendering: funzioni pure che restituiscono stringhe HTML. Le rotte e la logica
stanno in admin.py. Non importare admin.py da qui (fallisce senza credenziali).
Tutti i valori dinamici passano da html.escape.
"""
import html
from datetime import datetime, timezone
from typing import Iterable, Mapping, Optional

_STATUS_LABEL = {"available": "Disponibile", "unavailable": "Non disponibile"}

_CSS = """
* { box-sizing: border-box; }
body {
    margin: 0; background: #111111; color: #FFFFFF;
    font-family: 'DM Sans', Arial, Helvetica, sans-serif; font-size: 18px; line-height: 1.45;
}
main { max-width: 560px; margin: 0 auto; padding: 1rem; }
nav { display: flex; gap: .5rem; padding: .75rem 1rem; background: #1C1C1C; border-bottom: 2px solid #2A2A2A; }
nav a {
    flex: 1; text-align: center; padding: .75rem; border-radius: 6px;
    color: #FFFFFF; text-decoration: none; font-weight: 700; border: 2px solid #444444;
}
nav a.active { background: #D62828; border-color: #D62828; }
nav form { margin: 0; }
nav button { width: auto; height: 100%; }
h1 { font-size: 1.5rem; margin: .5rem 0 1rem; }
h2 { font-size: 1.2rem; margin: 0 0 .5rem; }
.card { background: #1C1C1C; border: 2px solid #2A2A2A; border-radius: 8px; padding: 1rem; margin-bottom: 1rem; }
.row { display: flex; justify-content: space-between; gap: .5rem; flex-wrap: wrap; }
.muted { color: #BBBBBB; font-size: .95rem; }
.badge { display: inline-block; padding: .15rem .6rem; border-radius: 4px; font-weight: 700; font-size: .9rem; }
.badge.available { background: #6FCF97; color: #111111; }
.badge.unavailable { background: #F2C94C; color: #111111; }
.code { font-family: Consolas, monospace; font-size: 1.3rem; font-weight: 700; letter-spacing: .1em; }
form { margin: .75rem 0 0; }
label { display: block; font-weight: 700; margin: .5rem 0 .25rem; }
input[type=text], input[type=password], input[type=file] {
    width: 100%; font-size: 1.1rem; padding: .7rem; border-radius: 6px;
    background: #111111; color: #FFFFFF; border: 2px solid #444444;
}
input[type=text]:focus, input[type=password]:focus { outline: none; border-color: #D62828; }
.inline { display: flex; gap: .5rem; }
.inline input { flex: 1; }
button {
    width: 100%; min-height: 48px; font-size: 1.05rem; font-weight: 700; border-radius: 6px;
    padding: .6rem 1rem; cursor: pointer; border: 2px solid #D62828; background: #D62828; color: #FFFFFF;
}
.inline button { width: auto; }
button.secondary { background: transparent; border-color: #FFFFFF; }
button.danger { background: transparent; border-color: #FF6B6B; color: #FF6B6B; }
.msg, .err { padding: .8rem 1rem; border-radius: 6px; margin-bottom: 1rem; font-weight: 700; }
.msg { background: #1E3B2B; border: 2px solid #6FCF97; }
.err { background: #3B1E1E; border: 2px solid #FF6B6B; }
"""


def _e(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _local_time(iso_utc: Optional[str]) -> str:
    """Converte una data ISO UTC naive (come salvata nel DB) in ora locale leggibile."""
    if not iso_utc:
        return "-"
    try:
        dt = datetime.fromisoformat(iso_utc).replace(tzinfo=timezone.utc).astimezone()
    except ValueError:
        return iso_utc
    return dt.strftime("%d/%m/%Y %H:%M")


def page(title: str, body: str, active: Optional[str], msg: Optional[str] = None, error: Optional[str] = None) -> str:
    """Scheletro HTML comune. `active` è 'bikes' o 'bookings'; None = nessuna barra (login)."""
    def _nav(key: str, href: str, label: str) -> str:
        cls = ' class="active"' if key == active else ""
        return f'<a href="{href}"{cls}>{label}</a>'

    notice = ""
    if msg:
        notice += f'<div class="msg" role="status">{_e(msg)}</div>'
    if error:
        notice += f'<div class="err" role="alert">{_e(error)}</div>'

    nav = ""
    if active:
        nav = (
            f'<nav>{_nav("bikes", "/ui", "Bici")}{_nav("bookings", "/ui/bookings", "Prenotazioni")}'
            '<form method="post" action="/ui/logout"><button type="submit" class="secondary">Esci</button></form>'
            "</nav>"
        )

    return (
        "<!DOCTYPE html>"
        '<html lang="it"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{_e(title)} - Admin Ciclocertosa</title>"
        f"<style>{_CSS}</style></head><body>"
        f"{nav}"
        f"<main><h1>{_e(title)}</h1>{notice}{body}</main>"
        "</body></html>"
    )


def _bike_card(bike: Mapping) -> str:
    bike_id = int(bike["id"])
    status = bike["status"]
    is_available = status == "available"
    next_status = "unavailable" if is_available else "available"
    toggle_label = "Metti non disponibile" if is_available else "Rendi disponibile"
    label = _e(bike["label"])
    return f"""
<section class="card">
  <div class="row">
    <h2>{label}</h2>
    <span class="badge {_e(status)}">{_e(_STATUS_LABEL.get(status, status))}</span>
  </div>
  <div class="muted">Bici n. {bike_id} &middot; codice <span class="code">{_e(bike["unlock_code"])}</span></div>

  <form method="post" action="/ui/bikes/{bike_id}/status">
    <input type="hidden" name="status" value="{next_status}">
    <button type="submit" class="secondary">{toggle_label}</button>
  </form>

  <form method="post" action="/ui/bikes/{bike_id}/code">
    <label for="code-{bike_id}">Nuovo codice</label>
    <div class="inline">
      <input type="text" id="code-{bike_id}" name="unlock_code" required autocomplete="off">
      <button type="submit">Salva</button>
    </div>
  </form>

  <form method="post" action="/ui/bikes/{bike_id}/delete"
        onsubmit="return confirm('Rimuovere definitivamente questa bici?');">
    <button type="submit" class="danger">Rimuovi bici</button>
  </form>
</section>"""


def bikes_page(bikes: Iterable[Mapping], msg: Optional[str] = None, error: Optional[str] = None) -> str:
    cards = "".join(_bike_card(b) for b in bikes) or '<p class="muted">Nessuna bici registrata.</p>'
    add_form = """
<section class="card">
  <h2>Aggiungi bici</h2>
  <form method="post" action="/ui/bikes" enctype="multipart/form-data">
    <label for="new-label">Nome della bici</label>
    <input type="text" id="new-label" name="label" required>
    <label for="new-code">Codice del catenaccio</label>
    <input type="text" id="new-code" name="unlock_code" required autocomplete="off">
    <label for="new-photo">Foto (facoltativa)</label>
    <input type="file" id="new-photo" name="photo" accept="image/jpeg,image/png,image/gif,image/webp">
    <p></p>
    <button type="submit">Aggiungi</button>
  </form>
</section>"""
    return page("Bici", cards + add_form, active="bikes", msg=msg, error=error)


def bookings_page(rows: Iterable[Mapping]) -> str:
    items = []
    for r in rows:
        items.append(f"""
<section class="card">
  <h2>{_e(r["bike_label"])}</h2>
  <div>{_e(r["user_email"])}</div>
  <div class="muted">Prenotata il {_e(_local_time(r["booked_at"]))}</div>
  <div class="muted">Restituzione prevista {_e(_local_time(r["estimated_return_at"]))}</div>
</section>""")
    body = "".join(items) or '<p class="muted">Nessuna prenotazione.</p>'
    return page("Ultime prenotazioni", body, active="bookings")


def login_page(error: Optional[str] = None, username: str = "") -> str:
    body = f"""
<section class="card">
  <form method="post" action="/ui/login">
    <label for="username">Nome utente</label>
    <input type="text" id="username" name="username" value="{_e(username)}" required
           autocomplete="username" autocapitalize="none" autofocus>
    <label for="password">Password</label>
    <input type="password" id="password" name="password" required autocomplete="current-password">
    <p></p>
    <button type="submit">Entra</button>
  </form>
</section>"""
    return page("Accesso admin", body, active=None, error=error)
