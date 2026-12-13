"""
Layer Admin — CAP-5.

FastAPI app con due ingressi, stesse credenziali:
- /ui: pannello HTML responsive (rendering in admin_ui.py), login con form e cookie di sessione
- /docs: Swagger UI sulle API JSON, protette da HTTP Basic Auth
Credenziali (hash scrypt) caricate da secrets/admin-credentials.env,
gestite con manage_admins.py.

Avvio:
    uvicorn admin:app --port 8001 --reload
"""
import hashlib
import hmac
import logging
import os
import time
import shutil
import sqlite3
import uuid
from pathlib import Path
from typing import Annotated, Optional

from urllib.parse import quote, urlsplit

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field

import admin_auth
import admin_ui
import db

ASSETS_DIR = Path(__file__).parent / "assets"
_ALLOWED_IMG_CONTENT_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp"}
_ALLOWED_IMG_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}

# ---------------------------------------------------------------------------
# Credenziali admin
# ---------------------------------------------------------------------------

# {nomeutente: hash}. Letto una volta all'avvio: dopo una modifica riavviare uvicorn.
ADMINS: dict[str, str] = admin_auth.load_admins()

# Hash fittizio usato quando l'utente non esiste, per avere lo stesso tempo di risposta
# e non rivelare quali nomi utente sono validi.
_DUMMY_HASH = admin_auth.hash_password(os.urandom(16).hex())

_log = logging.getLogger("uvicorn.error")

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Bikesharing Admin API",
    description="Gestione parco bici — richiede HTTP Basic Auth su tutti gli endpoint.",
    version="1.0.0",
)

_security = HTTPBasic()


def _check_password(request: Request, username: str, password: str) -> bool:
    """
    Verifica la password contro l'hash scrypt dell'utente. Se l'utente non esiste
    verifica comunque contro un hash fittizio, così il tempo di risposta non rivela
    quali nomi utente sono validi. I fallimenti finiscono nel log.
    """
    stored = ADMINS.get(username)
    password_ok = admin_auth.verify_password(password, stored or _DUMMY_HASH)
    if stored and password_ok:
        return True
    client = request.client.host if request.client else "sconosciuto"
    _log.warning("Accesso admin fallito: utente=%r ip=%s", username, client)
    return False


def _verify_credentials(
    request: Request,
    credentials: Annotated[HTTPBasicCredentials, Depends(_security)],
) -> HTTPBasicCredentials:
    """Basic Auth per le API JSON e Swagger."""
    if not _check_password(request, credentials.username, credentials.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenziali non valide",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials


Auth = Annotated[HTTPBasicCredentials, Depends(_verify_credentials)]

# ---------------------------------------------------------------------------
# Schemi Pydantic
# ---------------------------------------------------------------------------


class BikeCreate(BaseModel):
    label: str = Field(..., min_length=1, description="Nome/etichetta della bici")
    unlock_code: str = Field(..., min_length=1, description="Codice del catenaccio")


class BikeStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(available|unavailable)$", description="Nuovo status della bici")


class BikeCodeUpdate(BaseModel):
    unlock_code: str = Field(..., min_length=1, description="Nuovo codice di sblocco")


def _save_photo(photo: Optional[UploadFile]) -> Optional[str]:
    """
    Valida e salva la foto in assets/ con nome UUID. Restituisce il nome del file,
    oppure None se non è stata caricata alcuna foto. Solleva HTTPException 422 se non valida.
    """
    if not (photo and photo.filename):
        return None
    content_type = photo.content_type or ""
    if content_type not in _ALLOWED_IMG_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Il file caricato non e' un'immagine valida. Usa jpg, png, gif o webp.",
        )
    ext = Path(photo.filename).suffix.lower()
    if ext not in _ALLOWED_IMG_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Estensione '{ext}' non supportata. Usa jpg, png, gif o webp.",
        )
    ASSETS_DIR.mkdir(exist_ok=True)
    safe_name = f"{uuid.uuid4().hex}{ext}"
    with (ASSETS_DIR / safe_name).open("wb") as buf:
        shutil.copyfileobj(photo.file, buf)
    return safe_name


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------


@app.get("/health", summary="Health check")
def health(_: Auth) -> dict:
    """Verifica la raggiungibilità del DB SQLite."""
    try:
        db.ping_db()
        return {"status": "ok"}
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"DB non raggiungibile: {exc}",
        ) from exc


@app.get("/bikes", summary="Elenco tutte le bici")
def list_bikes(_: Auth) -> list[dict]:
    """Restituisce tutte le bici con id, label, status, unlock_code."""
    rows = db.list_all_bikes()
    return [dict(r) for r in rows]


@app.post("/bikes", status_code=status.HTTP_201_CREATED, summary="Aggiungi bici")
async def add_bike(
    _: Auth,
    label: str = Form(..., min_length=1, description="Nome/etichetta della bici"),
    unlock_code: str = Form(..., min_length=1, description="Codice del catenaccio"),
    photo: Optional[UploadFile] = File(None, description="Foto della bici (opzionale; jpg/png/gif/webp)"),
) -> dict:
    """Inserisce una nuova bici con status='available'. La foto e' opzionale."""
    photo_filename = _save_photo(photo)
    new_id = db.add_bike(label=label, unlock_code=unlock_code, photo_url=photo_filename)
    return {"id": new_id, "label": label, "unlock_code": unlock_code, "status": "available", "photo_url": photo_filename}


@app.delete("/bikes/{bike_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Rimuovi bici")
def remove_bike(bike_id: int, _: Auth) -> Response:
    """
    Rimuove la bici. Errore 409 se la bici è unavailable (potenzialmente in uso).
    Errore 404 se non esiste.
    """
    try:
        db.remove_bike(bike_id)
    except db.BikeNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Bici {bike_id} non trovata")
    except db.BikeUnavailableError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Bici {bike_id} è unavailable (in uso) — impossibile rimuovere",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.patch("/bikes/{bike_id}/status", summary="Cambia stato bici")
def change_bike_status(bike_id: int, body: BikeStatusUpdate, _: Auth) -> dict:
    """Imposta lo status della bici ('available' o 'unavailable')."""
    try:
        db.update_bike_status(bike_id=bike_id, status=body.status)
    except db.BikeNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Bici {bike_id} non trovata")
    return {"id": bike_id, "status": body.status}


@app.patch("/bikes/{bike_id}/code", summary="Aggiorna codice sblocco")
def change_bike_code(bike_id: int, body: BikeCodeUpdate, _: Auth) -> dict:
    """Aggiorna il codice del catenaccio per la bici specificata."""
    try:
        db.update_bike_unlock_code(bike_id=bike_id, code=body.unlock_code)
    except db.BikeNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Bici {bike_id} non trovata")
    return {"id": bike_id, "unlock_code": body.unlock_code}


@app.get("/bookings", summary="Ultime N prenotazioni")
def last_bookings(
    _: Auth,
    n: int = Query(default=50, ge=1, le=10_000, description="Numero massimo di prenotazioni da restituire"),
) -> list[dict]:
    """Restituisce le ultime n prenotazioni ordinate per booked_at DESC."""
    rows = db.get_last_n_bookings(n)
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Pannello HTML (/ui)
# ---------------------------------------------------------------------------
# Form HTML classici + Post/Redirect/Get. Login con form e cookie di sessione firmato
# (HMAC, solo libreria standard): il popup Basic Auth del browser non è affidabile.

# Chiave generata a ogni avvio: riavviare uvicorn chiude tutte le sessioni.
_SESSION_KEY = os.urandom(32)
_SESSION_COOKIE = "admin_session"
_SESSION_TTL = 12 * 3600  # secondi


def _sign(payload: str) -> str:
    return hmac.new(_SESSION_KEY, payload.encode(), hashlib.sha256).hexdigest()


def _make_session(username: str) -> str:
    payload = f"{username}|{int(time.time()) + _SESSION_TTL}"
    return f"{payload}|{_sign(payload)}"


def _session_user(request: Request) -> Optional[str]:
    """Restituisce l'utente del cookie di sessione se valido, non scaduto e ancora admin."""
    token = request.cookies.get(_SESSION_COOKIE, "")
    payload, _, signature = token.rpartition("|")
    if not payload or not hmac.compare_digest(signature, _sign(payload)):
        return None
    username, _, expires = payload.rpartition("|")
    if not expires.isdigit() or int(expires) < time.time() or username not in ADMINS:
        return None
    return username


def _require_session(request: Request) -> str:
    """Dipendenza delle pagine /ui: senza sessione valida rimanda al login."""
    username = _session_user(request)
    if username is None:
        raise HTTPException(status_code=status.HTTP_303_SEE_OTHER, headers={"Location": "/ui/login"})
    return username


UiUser = Annotated[str, Depends(_require_session)]


def _same_origin(request: Request) -> None:
    """
    Protezione CSRF (in aggiunta al cookie SameSite=Strict): i POST del pannello
    sono accettati solo se Origin (o Referer) è questo host.
    """
    source = request.headers.get("origin") or request.headers.get("referer")
    if not source or urlsplit(source).netloc != request.url.netloc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Richiesta da origine non consentita")


SameOrigin = Depends(_same_origin)


def _back(msg: Optional[str] = None, err: Optional[str] = None) -> RedirectResponse:
    """Redirect 303 alla lista bici con un messaggio da mostrare."""
    params = []
    if msg:
        params.append(f"msg={quote(msg)}")
    if err:
        params.append(f"err={quote(err)}")
    url = "/ui" + ("?" + "&".join(params) if params else "")
    return RedirectResponse(url, status_code=status.HTTP_303_SEE_OTHER)


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/ui", status_code=status.HTTP_303_SEE_OTHER)


@app.get("/ui/login", include_in_schema=False, response_class=HTMLResponse)
def ui_login_form(request: Request) -> Response:
    if _session_user(request):
        return RedirectResponse("/ui", status_code=status.HTTP_303_SEE_OTHER)
    return HTMLResponse(admin_ui.login_page())


@app.post("/ui/login", include_in_schema=False, dependencies=[SameOrigin])
def ui_login(request: Request, username: str = Form(""), password: str = Form("")) -> Response:
    username = username.strip()
    if not _check_password(request, username, password):
        return HTMLResponse(
            admin_ui.login_page(error="Nome utente o password non validi.", username=username),
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    response = RedirectResponse("/ui", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        _SESSION_COOKIE,
        _make_session(username),
        max_age=_SESSION_TTL,
        path="/ui",
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
    return response


@app.post("/ui/logout", include_in_schema=False, dependencies=[SameOrigin])
def ui_logout() -> RedirectResponse:
    response = RedirectResponse("/ui/login", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(_SESSION_COOKIE, path="/ui")
    return response


@app.get("/ui", include_in_schema=False, response_class=HTMLResponse)
def ui_bikes(_: UiUser, msg: Optional[str] = None, err: Optional[str] = None) -> HTMLResponse:
    return HTMLResponse(admin_ui.bikes_page(db.list_all_bikes(), msg=msg, error=err))


@app.get("/ui/bookings", include_in_schema=False, response_class=HTMLResponse)
def ui_bookings(_: UiUser) -> HTMLResponse:
    return HTMLResponse(admin_ui.bookings_page(db.get_last_n_bookings(50)))


@app.post("/ui/bikes", include_in_schema=False, dependencies=[SameOrigin])
async def ui_add_bike(
    _: UiUser,
    label: str = Form(""),
    unlock_code: str = Form(""),
    photo: Optional[UploadFile] = File(None),
) -> RedirectResponse:
    label, unlock_code = label.strip(), unlock_code.strip()
    if not label or not unlock_code:
        return _back(err="Nome e codice sono obbligatori.")
    try:
        photo_filename = _save_photo(photo)
    except HTTPException as exc:
        return _back(err=str(exc.detail))
    db.add_bike(label=label, unlock_code=unlock_code, photo_url=photo_filename)
    return _back(msg=f"Bici {label} aggiunta.")


@app.post("/ui/bikes/{bike_id}/status", include_in_schema=False, dependencies=[SameOrigin])
def ui_change_status(bike_id: int, _: UiUser, new_status: str = Form(..., alias="status")) -> RedirectResponse:
    if new_status not in ("available", "unavailable"):
        return _back(err="Stato non valido.")
    try:
        db.update_bike_status(bike_id=bike_id, status=new_status)
    except db.BikeNotFoundError:
        return _back(err=f"Bici {bike_id} non trovata.")
    label = "disponibile" if new_status == "available" else "non disponibile"
    return _back(msg=f"Bici {bike_id} ora {label}.")


@app.post("/ui/bikes/{bike_id}/code", include_in_schema=False, dependencies=[SameOrigin])
def ui_change_code(bike_id: int, _: UiUser, unlock_code: str = Form("")) -> RedirectResponse:
    unlock_code = unlock_code.strip()
    if not unlock_code:
        return _back(err="Il codice non può essere vuoto.")
    try:
        db.update_bike_unlock_code(bike_id=bike_id, code=unlock_code)
    except db.BikeNotFoundError:
        return _back(err=f"Bici {bike_id} non trovata.")
    return _back(msg=f"Codice della bici {bike_id} aggiornato.")


@app.post("/ui/bikes/{bike_id}/delete", include_in_schema=False, dependencies=[SameOrigin])
def ui_remove_bike(bike_id: int, _: UiUser) -> RedirectResponse:
    try:
        db.remove_bike(bike_id)
    except db.BikeNotFoundError:
        return _back(err=f"Bici {bike_id} non trovata.")
    except db.BikeUnavailableError:
        return _back(err=f"Bici {bike_id} non disponibile (potrebbe essere in uso): rendila disponibile prima di rimuoverla.")
    return _back(msg=f"Bici {bike_id} rimossa.")


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("ADMIN_PORT", "8001"))
    uvicorn.run("admin:app", host="0.0.0.0", port=port, reload=False)
