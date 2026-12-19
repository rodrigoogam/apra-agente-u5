"""Log de auditoría estructurado (JSON Lines) en logs/auditoria.jsonl.

Una línea JSON por evento: inicio, turno del usuario, respuesta del modelo (latencia y tokens),
tipo de cambio (en línea o guardado), decisiones de la guardia de salida, aprobación y registro de OC.
No guarda el texto de los mensajes (solo su longitud) para no copiar datos de negocio al log.
"""
from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
RUTA_LOG = Path(os.getenv("APRA_AUDITORIA", RAIZ / "logs" / "auditoria.jsonl"))
SESION = uuid.uuid4().hex[:8]          # agrupa los eventos de una ejecución
_candado = threading.Lock()
ACTIVA = True                          # las pruebas la apagan para no ensuciar el log real


def registrar(evento: str, **datos) -> None:
    if not ACTIVA:
        return
    linea = {"ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
             "sesion": SESION, "evento": evento, **datos}
    with _candado:
        RUTA_LOG.parent.mkdir(parents=True, exist_ok=True)
        with RUTA_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(linea, ensure_ascii=False, default=str) + "\n")
