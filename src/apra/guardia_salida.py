"""Guardia de salida (mitigación de la U5): lista de destinos permitidos para TODO el proceso.

Se instala reemplazando socket.getaddrinfo, que es el paso por el que pasa cualquier conexión
de Python (httpx, requests, LangSmith, SDKs de nube...). Antes de abrir una conexión:
  - 127.0.0.1 / localhost / ::1  → permitido (OVMS local)
  - host en la lista de la política → permitido
  - cualquier otro host o IP        → bloqueado, con evento en el log de auditoría
Así, aunque una librería active trazas en la nube o alguien cambie una URL en el .env,
los datos de APRA no salen a un destino que no está en la política.
"""
from __future__ import annotations

import ipaddress
import socket
from typing import Callable, Iterable, Optional

MARCA = "APRA guardia de salida"
_original = socket.getaddrinfo
_instalada = False


class DestinoBloqueado(socket.gaierror):
    pass


def _es_local(host: str) -> bool:
    if host in {"localhost", ""}:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def decidir(host: str, permitidos: Iterable[str]) -> bool:
    h = host.lower().rstrip(".")
    return _es_local(h) or h in {p.lower() for p in permitidos}


def instalar(permitidos: Iterable[str], auditar: Optional[Callable[..., None]] = None) -> None:
    global _instalada
    lista = sorted({p.lower() for p in permitidos})
    vistos: set[tuple[str, bool]] = set()

    def getaddrinfo(host, *args, **kwargs):
        h = (host.decode() if isinstance(host, bytes) else str(host or "")).lower().rstrip(".")
        ok = decidir(h, lista)
        if auditar and not _es_local(h) and (h, ok) not in vistos:   # un evento por host y decisión
            vistos.add((h, ok))
            auditar("salida_red", host=h, decision="permitida" if ok else "bloqueada")
        if not ok:
            raise DestinoBloqueado(socket.EAI_NONAME, f"{MARCA}: '{h}' no está en destinos_permitidos")
        return _original(host, *args, **kwargs)

    socket.getaddrinfo = getaddrinfo
    _instalada = True


def desinstalar() -> None:
    global _instalada
    socket.getaddrinfo = _original
    _instalada = False


def instalada() -> bool:
    return _instalada


def es_bloqueo(error: BaseException) -> bool:
    """True si el error (o su causa) viene de la guardia: no tiene caso reintentar."""
    while error is not None:
        if isinstance(error, DestinoBloqueado) or MARCA in str(error):
            return True
        error = error.__cause__ or error.__context__
    return False
