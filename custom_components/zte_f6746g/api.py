"""Client per l'interfaccia web del router ZTE F6746G."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import secrets
from typing import Any

import aiohttp
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.serialization import load_der_public_key

# Chiave pubblica contenuta nella pagina web del router: non e' un segreto.
RSA_KEY = "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAodPTerkUVCYmv28SOfRV7UKHVujx/HjCUTAWy9l0L5H0JV0LfDudTdMNPEKloZsNam3YrtEnq6jqMLJV4ASb1d6axmIgJ636wyTUS99gj4BKs6bQSTUSE8h/QkUYv4gEIt3saMS0pZpd90y6+B/9hZxZE/RKU8e+zgRqp1/762TB7vcjtjOwXRDEL0w71Jk9i8VUQ59MR1Uj5E8X3WIcfYSK5RWBkMhfaTRM6ozS9Bqhi40xlSOb3GBxCmliCifOJNLoO9kFoWgAIw5hkSIbGH+4Csop9Uy8VvmmB+B3ubFLN35qIa5OG5+SDXn4L7FeAA5lRiGxRi8tsWrtew8wnwIDAQAB"
TIMEOUT = aiohttp.ClientTimeout(total=15)
READ_TAGS = (
    "sysinfo",
    "ethstatus",
    "home_internet",
    "networkmap_wirelessclients",
    "networkmap_wiredclients",
    "networkmap_router",
    "usb_status",
    "voipmodal",
)
# Se mancano (altro firmware, altri permessi) il resto della lettura vale comunque.
OPTIONAL_TAGS = ("networkmap_router", "usb_status", "voipmodal", "startenv")
# Dopo un comando la radio puo' riavviarsi: si rilegge lo stato piu' volte.
CONFIRM_TRIES = 5
CONFIRM_DELAY = 3


class RouterError(Exception):
    """Errore generico (rete o risposta inattesa)."""


class RouterAuthError(RouterError):
    """Utente o password rifiutati."""


class RouterBusyError(RouterError):
    """Un altro utente e' collegato all'interfaccia web."""


class RouterLockedError(RouterError):
    """Login bloccato per troppi tentativi errati."""

    def __init__(self, seconds: int) -> None:
        """Memorizza la durata del blocco."""
        super().__init__(f"login bloccato per {seconds} secondi")
        self.seconds = seconds


def _cipher(key: str, iv: str) -> Cipher:
    return Cipher(
        algorithms.AES(hashlib.sha256(key.encode()).digest()),
        modes.CBC(hashlib.sha256(iv.encode()).digest()[:16]),
    )


def encode_para(value: str, key: str, iv: str) -> str:
    """Cifra un campo come fa la pagina web (AES-CBC, ZeroPadding)."""
    data = value.encode()
    data += b"\0" * (-len(data) % 16)
    enc = _cipher(key, iv).encryptor()
    return base64.b64encode(enc.update(data) + enc.finalize()).decode()


def decode_para(value: str, token: str) -> str:
    """Decifra una risposta usando il token contenuto nella risposta stessa."""
    dec = _cipher(token, token[::-1]).decryptor()
    raw = dec.update(base64.b64decode(value)) + dec.finalize()
    return raw.rstrip(b"\0").decode("utf-8")


def _digits() -> str:
    return "".join(str(secrets.randbelow(10)) for _ in range(16))


class RouterClient:
    """Ogni lettura e' una sessione breve: login, dati, logout."""

    def __init__(
        self, session: aiohttp.ClientSession, host: str, username: str, password: str
    ) -> None:
        """La sessione deve essere dedicata: i cookie vengono azzerati."""
        self._session = session
        self._base = f"https://{host}"
        self._username = username
        self._password = password
        self._token = ""

    async def _request(self, url: str, form: dict[str, str] | None = None) -> str:
        try:
            async with self._session.request(
                "GET" if form is None else "POST",
                url,
                data=form,
                headers={"Referer": f"{self._base}/"},
                timeout=TIMEOUT,
                allow_redirects=False,
            ) as resp:
                if resp.status != 200:
                    raise RouterError(f"HTTP {resp.status}")
                return await resp.text(encoding="utf-8", errors="replace")
        except (aiohttp.ClientError, TimeoutError, OSError) as err:
            raise RouterError(f"connessione non riuscita ({type(err).__name__})") from err

    async def _call(
        self, kind: str, tag: str, form: dict[str, str] | None = None
    ) -> dict[str, Any]:
        body = None
        if form is not None:
            key, iv = _digits(), _digits()
            body = {
                name: encode_para(value, key, iv)
                for name, value in {**form, "_sessionTOKEN": self._token}.items()
            }
            body["encode"] = base64.b64encode(
                load_der_public_key(base64.b64decode(RSA_KEY)).encrypt(
                    f"{key}+{iv}".encode(), padding.PKCS1v15()
                )
            ).decode()
        raw = await self._request(f"{self._base}/?_type={kind}&_tag={tag}", body)
        try:
            reply = json.loads(raw)
            token = reply.get("_sessionToken") or ""
            if token:
                self._token = token
            if isinstance(reply.get("data"), str) and reply["data"]:
                reply["data"] = json.loads(decode_para(reply["data"], token))
        except (ValueError, AttributeError) as err:
            raise RouterError(f"risposta inattesa da {tag}") from err
        return reply

    async def _login(self) -> None:
        self._session.cookie_jar.clear()
        self._token = ""
        await self._request(f"{self._base}/")
        reply = await self._call("vpLoginData", "login_token_v2")
        data = reply.get("data")
        nonce = reply.get("token") or (
            data.get("token") if isinstance(data, dict) else None
        )
        if not nonce:
            raise RouterError("token di login assente")
        digest = hashlib.sha256(f"{self._password}{nonce}".encode()).hexdigest()
        reply = await self._call(
            "vpLoginData",
            "login",
            {"Username": self._username, "Password": digest, "action": "login"},
        )
        if reply.get("code") == 0:
            return
        data = reply.get("data") if isinstance(reply.get("data"), dict) else {}
        kind = str(data.get("loginErrType"))
        if kind == "e_invalid_user_pwd":
            raise RouterAuthError("utente o password non corretti")
        if kind.startswith("e_exceed_max"):
            raise RouterBusyError("un altro utente e' collegato")
        if kind == "e_login_locked_tips":
            try:
                seconds = int(data.get("lockingTime"))
            except (TypeError, ValueError):
                seconds = 0
            raise RouterLockedError(seconds if seconds > 0 else 300)
        raise RouterError(f"login rifiutato ({reply.get('code')}, {kind})")

    async def _logout(self) -> None:
        try:
            await self._call("vpLoginData", "logout", {"IF_LogOff": "1"})
        except RouterError:
            pass  # la sessione scade comunque da sola

    async def fetch(self, tags: tuple[str, ...] = READ_TAGS) -> dict[str, Any]:
        """Legge le pagine richieste. Fa un solo tentativo di login."""
        await self._login()
        try:
            result: dict[str, Any] = {}
            for tag in tags:
                kind = "vpHiddenData" if tag == "startenv" else "vpData"
                try:
                    reply = await self._call(kind, tag)
                    if reply.get("code") != 0:
                        raise RouterError(f"{tag}: codice {reply.get('code')}")
                except RouterError:
                    if tag not in OPTIONAL_TAGS:
                        raise
                    result[tag] = None
                    continue
                result[tag] = reply.get("data")
            return result
        finally:
            await self._logout()

    async def _guest_rows(self) -> list[dict[str, Any]]:
        """Reti ospiti da comandare. Le righe hanno anche le password: non registrarle."""
        reply = await self._call("vpData", "homeguestwifi")
        data = reply.get("data")
        if reply.get("code") != 0 or not isinstance(data, dict):
            raise RouterError(f"homeguestwifi: codice {reply.get('code')}")
        # Con impostazioni comuni la pagina comanda solo la riga a 2,4 GHz.
        same = str(data.get("SameSetting")) == "1"
        bands = ("2.4GHz",) if same else ("2.4GHz", "5GHz")
        rows = data.get("wlanap")
        rows = [
            row
            for row in (rows if isinstance(rows, list) else [])
            if isinstance(row, dict) and row.get("Band") in bands
        ]
        if not rows:
            raise RouterError("rete ospiti non trovata")
        return rows

    async def _write_guest(self, row: dict[str, Any], enable: str) -> None:
        """Invia il comando una volta sola, poi si fida solo dello stato riletto."""
        ids = {key: row.get(key) for key in ("_InstID", "_InstID_PSK")}
        if not all(ids.values()):
            raise RouterError("identificativi della rete ospiti assenti")
        try:
            reply = await self._call(
                "vpData",
                "homeguestwifi",
                {"IF_ACTION": "Apply", "Enable": enable, **ids},
            )
            code = reply.get("code")
        except RouterError:
            code = None  # la radio puo' far cadere la connessione
        # -1452 puo' arrivare anche se la modifica e' stata applicata.
        if code not in (0, -1452, None):
            raise RouterError(f"comando rifiutato ({code})")
        for _ in range(CONFIRM_TRIES):
            await asyncio.sleep(CONFIRM_DELAY)
            try:
                rows = await self._guest_rows()
            except RouterError:
                continue
            if any(
                new.get("_InstID") == ids["_InstID"] and str(new.get("Enable")) == enable
                for new in rows
            ):
                return
        raise RouterError("modifica non confermata dal router")

    async def set_guest(self, on: bool) -> None:
        """Accende o spegne la rete ospiti, su tutte le bande."""
        enable = "1" if on else "0"
        await self._login()
        try:
            rows = await self._guest_rows()
            if on:
                rows = [row for row in rows if str(row.get("RadioStatus")) != "0"]
                if not rows:
                    raise RouterError("il Wi-Fi e' spento")
            for row in rows:
                if str(row.get("Enable")) != enable:
                    await self._write_guest(row, enable)
        finally:
            await self._logout()

    async def reboot(self) -> bool:
        """Riavvia il router. Falso se il comando e' partito senza risposta."""
        await self._login()
        try:
            # Una lettura fornisce il token valido per scrivere.
            await self._call("vpData", "ethstatus")
            try:
                reply = await self._call("vpData", "reboot", {"IF_ACTION": "Restart"})
            except RouterError:
                return False  # il router puo' spegnersi prima di rispondere
            if reply.get("code") != 0:
                raise RouterError(f"comando rifiutato ({reply.get('code')})")
            return True
        finally:
            await self._logout()
