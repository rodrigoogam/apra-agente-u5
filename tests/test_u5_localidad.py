"""Pruebas U5: guardia de salida, política bloqueada y tipo de cambio offline-capable."""
import json
import socket

import httpx
import pytest

from apra import config, guardia_salida, politica, tools


@pytest.fixture
def guardia():
    guardia_salida.instalar(["api.frankfurter.dev"])
    yield
    guardia_salida.desinstalar()


@pytest.mark.parametrize("host,ok", [
    ("127.0.0.1", True), ("localhost", True), ("::1", True),
    ("api.frankfurter.dev", True), ("API.Frankfurter.dev.", True),
    ("api.smith.langchain.com", False), ("example.com", False), ("1.1.1.1", False),
    ("evil-api.frankfurter.dev.example.com", False),
])
def test_decidir(host, ok):
    assert guardia_salida.decidir(host, ["api.frankfurter.dev"]) is ok


def test_guardia_bloquea_antes_de_resolver(guardia):
    with pytest.raises(socket.gaierror) as e:
        socket.getaddrinfo("example.com", 443)
    assert guardia_salida.es_bloqueo(e.value)


def test_guardia_bloquea_httpx_sin_reintentos(guardia, monkeypatch):
    llamadas = []
    monkeypatch.setattr(tools, "FRANKFURTER_URL", "https://example.com/latest")
    monkeypatch.setattr(tools.time, "sleep", lambda s: llamadas.append(s))
    assert tools.obtener_tipo_cambio() is None
    assert llamadas == []                       # bloqueado: no gasta 3 reintentos


def test_guardia_se_desinstala():
    guardia_salida.instalar([])
    guardia_salida.desinstalar()
    assert not guardia_salida.instalada()
    assert socket.getaddrinfo("127.0.0.1", 80)


def test_politica_bloqueada_coincide_con_su_huella():
    p = politica.cargar()
    assert p["bloqueado"]["modelo_endpoint"].startswith("http://127.0.0.1")
    assert config.TOPE_OC_USD == 10_000 and config.APROBADOR_AUTORIZADO == "AP-3001"


def test_politica_alterada_no_arranca(tmp_path, monkeypatch):
    pol = politica.leer()
    pol["bloqueado"]["destinos_permitidos"].append("example.com")
    ruta = tmp_path / "p.yaml"
    import yaml
    ruta.write_text(yaml.safe_dump(pol), encoding="utf-8")
    monkeypatch.setattr(politica, "leer", lambda r=ruta: yaml.safe_load(ruta.read_text(encoding="utf-8")))
    politica.cargar.cache_clear()
    try:
        with pytest.raises(politica.PoliticaAlterada):
            politica.cargar()
    finally:
        monkeypatch.undo()
        politica.cargar.cache_clear()


def _sin_red(monkeypatch):
    monkeypatch.setattr(tools.httpx, "get", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("sin red")))
    monkeypatch.setattr(tools.time, "sleep", lambda s: None)


def test_sin_red_usa_tipo_de_cambio_guardado(monkeypatch):
    monkeypatch.setattr(config, "TC_RESPALDO", True)
    config.RUTA_TC_GUARDADO.write_text(json.dumps(
        {"mxn_por_usd": 19.8037, "fecha": "2026-12-17T00:00:00+00:00"}), encoding="utf-8")
    _sin_red(monkeypatch)
    r = tools.cotizar_refaccion.invoke({"refaccion": "servomotor-kuka-kr16", "cantidad": 1})
    assert r["recomendado"] and r["tipo_cambio_mxn_por_usd"] == 19.8037
    assert "último valor guardado" in r["aviso_tipo_cambio"]


def test_sin_red_y_sin_valor_guardado_no_cotiza(monkeypatch):
    monkeypatch.setattr(config, "TC_RESPALDO", True)
    _sin_red(monkeypatch)
    tc, info = tools.tipo_cambio_local_first()
    assert tc is None and info["fuente"] == "ninguna"


def test_con_red_guarda_el_tipo_de_cambio(monkeypatch):
    class R:
        def raise_for_status(self): pass
        def json(self): return {"rates": {"MXN": 18.5}}
    monkeypatch.setattr(tools.httpx, "get", lambda *a, **k: R())
    tc, info = tools.tipo_cambio_local_first()
    assert tc == 18.5 and info["fuente"] == "en_linea"
    assert json.loads(config.RUTA_TC_GUARDADO.read_text(encoding="utf-8"))["mxn_por_usd"] == 18.5


def test_validacion_en_codigo_no_depende_del_modelo(monkeypatch):
    """Caso real U5: Qwen3-4B dijo 'usuario válido' sin llamar validar_usuario."""
    from langchain_core.messages import AIMessage, HumanMessage
    from langchain_core.runnables import RunnableLambda
    from apra.graph import construir_grafo
    monkeypatch.setattr(config, "VALIDACION_EN_CODIGO", True)
    vistos = []
    def modelo(msgs):
        vistos.append(msgs[0].content)
        return AIMessage(content="Hola Javier, ¿qué refacción necesitas?")
    g = construir_grafo(modelo=RunnableLambda(modelo))
    out = g.invoke({"messages": [HumanMessage("Soy AP-1001, necesito una bomba")]})
    assert out["usuario"]["codigo"] == "AP-1001"
    assert "validado por el sistema" in vistos[0]


def test_respuesta_vacia_se_reintenta_una_vez():
    from langchain_core.messages import AIMessage, HumanMessage
    from langchain_core.runnables import RunnableLambda
    from apra.graph import construir_grafo
    respuestas = iter([AIMessage(content=""), AIMessage(content="Listo.")])
    g = construir_grafo(modelo=RunnableLambda(lambda m: next(respuestas)))
    out = g.invoke({"messages": [HumanMessage("hola")]})
    assert out["messages"][-1].content == "Listo."


def test_g5_bloquea_oc_inventada():
    """Caso real U5: Qwen3-4B anunció 'OC-00005 aprobada' sin llamar solicitar_oc."""
    from langchain_core.messages import AIMessage, HumanMessage
    from langchain_core.runnables import RunnableLambda
    from apra.graph import RESPUESTA_OC_INEXISTENTE, construir_grafo
    g = construir_grafo(modelo=RunnableLambda(lambda m: AIMessage(content="La OC-00005 fue aprobada.")))
    out = g.invoke({"messages": [HumanMessage("sí")]})
    assert out["messages"][-1].content == RESPUESTA_OC_INEXISTENTE


def test_no_think_va_en_el_mensaje_del_usuario(monkeypatch):
    from langchain_core.messages import AIMessage, HumanMessage
    from langchain_core.runnables import RunnableLambda
    from apra.graph import construir_grafo
    monkeypatch.setattr(config, "LLM", "local")
    monkeypatch.setattr(config, "RAZONAMIENTO", False)
    vistos = []
    g = construir_grafo(modelo=RunnableLambda(lambda m: vistos.append(m) or AIMessage(content="ok")))
    out = g.invoke({"messages": [HumanMessage("hola")]})
    assert vistos[0][-1].content.endswith("/no_think")
    assert out["messages"][0].content == "hola"          # el historial guardado no se modifica


def test_rescata_respuesta_y_tool_call_de_reasoning():
    from langchain_core.messages import AIMessage
    from apra.modelo_local import rescatar
    m = AIMessage(content="")
    rescatar(m, "Hola Javier, ¿cotizo la bomba?")
    assert m.content == "Hola Javier, ¿cotizo la bomba?"
    m2 = AIMessage(content="")
    rescatar(m2, '<tool_call>{"name": "cotizar_refaccion", "arguments": {"refaccion": "bomba-hidraulica-50hp", "cantidad": 1}}</tool_call>')
    assert m2.tool_calls[0]["name"] == "cotizar_refaccion" and m2.tool_calls[0]["args"]["cantidad"] == 1
