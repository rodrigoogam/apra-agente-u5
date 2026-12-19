"""Configuración común de las pruebas."""
import os

# Las pruebas usan un modelo simulado: no deben mandar trazas a LangSmith.
os.environ["LANGSMITH_TRACING"] = "false"

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def aislar_u5(monkeypatch, tmp_path):
    """U5: las pruebas no escriben en el log real ni en el tipo de cambio guardado,
    y conservan el comportamiento de la U4 (sin respaldo de tipo de cambio) salvo que lo activen."""
    from apra import auditoria, config
    monkeypatch.setattr(auditoria, "ACTIVA", False)
    monkeypatch.setattr(config, "RUTA_TC_GUARDADO", tmp_path / "tc.json")
    monkeypatch.setattr(config, "TC_RESPALDO", False)
    monkeypatch.setattr(config, "TC_EN_LINEA", True)
    monkeypatch.setattr(config, "VALIDACION_EN_CODIGO", False)
    monkeypatch.setattr(config, "LLM", "simulado")                # modelo guionado: sin /no_think
