"""Carga la política del agente (politica/politica_agente.yaml) y verifica la parte bloqueada.

La sección `bloqueado` se compara contra su huella SHA-256 guardada en politica/bloqueado.sha256.
Si no coincide, APRA no arranca: un cambio a la lista de destinos o al tope tiene que pasar
por un commit revisado que actualice también la huella (python -m apra.politica --sellar).
"""
from __future__ import annotations

import hashlib
import json
import sys
from functools import lru_cache
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[2]
RUTA_POLITICA = RAIZ / "politica" / "politica_agente.yaml"
RUTA_HUELLA = RAIZ / "politica" / "bloqueado.sha256"


class PoliticaAlterada(RuntimeError):
    """La sección bloqueada no coincide con su huella."""


def huella(bloqueado: dict) -> str:
    canon = json.dumps(bloqueado, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def leer(ruta: Path = RUTA_POLITICA) -> dict:
    return yaml.safe_load(ruta.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def cargar() -> dict:
    pol = leer()
    esperada = RUTA_HUELLA.read_text(encoding="utf-8").strip() if RUTA_HUELLA.exists() else ""
    actual = huella(pol["bloqueado"])
    if actual != esperada:
        raise PoliticaAlterada(
            f"La sección 'bloqueado' de {RUTA_POLITICA.name} cambió sin actualizar su huella "
            f"(esperada {esperada[:12] or '—'}…, actual {actual[:12]}…). APRA no arranca.")
    return {**pol, "huella_bloqueado": actual}


if __name__ == "__main__":
    if "--sellar" in sys.argv:   # solo en un commit revisado
        RUTA_HUELLA.write_text(huella(leer()["bloqueado"]) + "\n", encoding="utf-8")
        print("Huella actualizada:", RUTA_HUELLA.read_text().strip())
    else:
        p = cargar()
        print("Política OK · huella", p["huella_bloqueado"][:12], "· destinos:", p["bloqueado"]["destinos_permitidos"])
