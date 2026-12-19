"""Chat de APRA en la terminal.

U5: el modelo corre en OVMS (127.0.0.1) y todo el proceso pasa por la guardia de salida.

Uso:  python main.py               (conversación "demo")
      python main.py --hilo C1     (otra conversación; la memoria se guarda por hilo)
      python main.py --sincronizar (reintenta en Google Sheets las OC que quedaron pendientes)
Escribe 'salir' para terminar.
"""
import argparse
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
os.environ["LANGSMITH_TRACING"] = "false"   # U5: sin trazas en la nube (la auditoría es local)

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage  # noqa: E402
from langgraph.checkpoint.sqlite import SqliteSaver                        # noqa: E402
from langgraph.errors import GraphRecursionError                           # noqa: E402
from langgraph.store.sqlite import SqliteStore                             # noqa: E402
from langgraph.types import Command                                        # noqa: E402

import httpx                                                               # noqa: E402

from apra import auditoria, config, guardia_salida                         # noqa: E402
from apra.graph import construir_grafo, sincronizar_pendientes            # noqa: E402
from apra.mcp_zapier import registrar_oc_en_sheets                         # noqa: E402


def texto(msg) -> str:
    c = msg.content
    if isinstance(c, str):
        return c
    return "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in c)


def ejecutar(grafo, entrada, cfg):
    """Corre el grafo mostrando las herramientas llamadas, la respuesta final y el tiempo del turno."""
    inicio = time.perf_counter()
    try:
        for paso in grafo.stream(entrada, cfg, stream_mode="updates"):
            for nodo, cambios in paso.items():
                if not isinstance(cambios, dict):
                    continue  # p. ej. "__interrupt__": se atiende después
                for m in cambios.get("messages", []) or []:
                    if isinstance(m, AIMessage) and m.tool_calls:
                        for tc in m.tool_calls:
                            print(f"   🔧 {tc['name']}({tc['args']})")
                    elif isinstance(m, ToolMessage) and m.status == "error":
                        print(f"   ⚠️  {m.name}: entrada rechazada por el esquema")
                    elif isinstance(m, ToolMessage) and m.name == "solicitar_oc":
                        print(f"   🧾 {texto(m)}")
                    elif isinstance(m, ToolMessage) and m.name == "cotizar_refaccion" and "aviso_tipo_cambio" in texto(m):
                        try:
                            print(f"   📡 {json.loads(texto(m))['aviso_tipo_cambio']}")
                        except (ValueError, KeyError, TypeError):
                            print("   📡 Sin conexión: se usó el último tipo de cambio guardado.")
                    elif isinstance(m, AIMessage):
                        print(f"\nAPRA: {texto(m).strip()}\n")
    except GraphRecursionError:
        print(f"\nAPRA: Me detuve después de {config.LIMITE_PASOS} pasos sin terminar. "
              "Contacta a Compras: ext. 2040.\n")
    except Exception as e:  # openai.APIConnectionError / APITimeoutError si OVMS no está arriba
        nombre = type(e).__name__          # p. ej. OpenAIConnectionError, APITimeoutError, ConnectError
        if not (nombre.endswith("ConnectionError") or nombre.endswith("TimeoutError") or nombre == "ConnectError"):
            raise
        auditoria.registrar("error_modelo", tipo=nombre)
        print(f"\nAPRA: no pude contactar al modelo local ({config.LLM_URL}). ¿Está corriendo OVMS?\n")
    duracion = time.perf_counter() - inicio
    auditoria.registrar("turno", hilo=cfg["configurable"]["thread_id"], duracion_s=round(duracion, 2))
    print(f"   ⏱  {duracion:.1f} s\n")


def interrupciones(grafo, cfg) -> list:
    """Pausas pendientes (p. ej. una OC esperando aprobación)."""
    return [i for t in grafo.get_state(cfg).tasks for i in t.interrupts]


def pedir_aprobacion(datos: dict) -> dict:
    """Simula la bandeja del Jefe de Compras en la terminal."""
    oc = datos["oc"]
    print("\n" + "=" * 62)
    print("⏸  ORDEN DE COMPRA POR APROBAR")
    print(f"   Solicitante: {oc['solicitante']} ({oc['codigo_solicitante']}) · {oc['planta']}")
    print(f"   {oc['cantidad']} × {oc['refaccion']} → {oc['proveedor']} (puntaje {oc['puntaje']})")
    print(f"   {oc['precio_unit_usd']:,.2f} USD c/u · Total {oc['total_usd']:,.2f} USD · Prioridad: {oc['prioridad']}")
    print(f"   Justificación: {oc['justificacion']}")
    print("=" * 62)
    aprobador = input("Jefe de Compras, tu código: ").strip()
    aprobado = input("¿Aprobar? (s/n): ").strip().lower() in {"s", "si", "sí"}
    comentario = "" if aprobado else input("Motivo del rechazo (opcional): ").strip()
    print()
    return {"aprobador": aprobador, "aprobado": aprobado, "comentario": comentario}


def atender_pausas(grafo, cfg) -> bool:
    """Atiende las aprobaciones pendientes. Regresa False si el usuario salió con Ctrl+C."""
    while pend := interrupciones(grafo, cfg):
        try:
            decision = pedir_aprobacion(pend[0].value)
        except (EOFError, KeyboardInterrupt):
            print("\n\n⏸  Saliste sin decidir: la orden queda EN ESPERA, guardada en la memoria.")
            print(f"   Para retomarla:  python main.py --hilo {cfg['configurable']['thread_id']}\n")
            return False
        ejecutar(grafo, Command(resume=decision), cfg)
    return True


def preparar_localidad() -> None:
    """Instala la guardia de salida, registra el arranque y calienta el modelo local."""
    if config.GUARDIA_SALIDA:
        guardia_salida.instalar(config.DESTINOS_PERMITIDOS, auditar=auditoria.registrar)
    auditoria.registrar("inicio", llm=config.LLM, modelo=config.MODELO_PRINCIPAL, endpoint=config.LLM_URL,
                        dispositivo=config.DISPOSITIVO, guardia_salida=guardia_salida.instalada(),
                        destinos_permitidos=config.DESTINOS_PERMITIDOS,
                        politica_huella=config.POLITICA["huella_bloqueado"][:12])
    print(f"APRA · modelo {config.MODELO_PRINCIPAL} en {config.LLM_URL if config.LLM == 'local' else 'la nube'}"
          f" · dispositivo {config.DISPOSITIVO} · guardia de salida "
          + ("ON → " + ", ".join(config.DESTINOS_PERMITIDOS) if guardia_salida.instalada() else "OFF"))
    if config.LLM != "local":
        return
    inicio = time.perf_counter()
    try:   # calentamiento: la 1.ª pregunta carga los pesos desde disco (9.1 s medidos en el paso 2)
        r = httpx.post(f"{config.LLM_URL}/chat/completions", timeout=config.TIMEOUT_MODELO_S, json={
            "model": config.LLM_MODELO, "max_tokens": 1,
            "messages": [{"role": "user", "content": "hola /no_think"}]})
        r.raise_for_status()
        seg = time.perf_counter() - inicio
        auditoria.registrar("calentamiento", latencia_s=round(seg, 2))
        print(f"Modelo local listo (calentamiento {seg:.1f} s).")
    except httpx.HTTPError as e:
        auditoria.registrar("calentamiento", error=str(e)[:200])
        print(f"⚠️  No respondió el modelo local en {config.LLM_URL}: {e}. Arranca OVMS (ver README).")


def main():
    ap = argparse.ArgumentParser(description="Chat de APRA")
    ap.add_argument("--hilo", default="demo", help="identificador de la conversación (thread_id)")
    ap.add_argument("--sincronizar", action="store_true",
                    help="reintenta en Google Sheets las OC aprobadas que quedaron pendientes")
    args = ap.parse_args()
    preparar_localidad()

    # Dos conexiones al mismo archivo: una para la memoria de corto plazo (checkpointer)
    # y otra, en modo autocommit, para la de largo plazo (store). Compartir una sola
    # conexión provoca choques de transacciones.
    conexion = sqlite3.connect(config.RUTA_MEMORIA, check_same_thread=False)
    conexion_store = sqlite3.connect(config.RUTA_MEMORIA, check_same_thread=False, isolation_level=None)
    store = SqliteStore(conexion_store)
    store.setup()

    if args.sincronizar:
        resultados = sincronizar_pendientes(store, registrar_oc_en_sheets)
        if not resultados:
            print("No hay órdenes pendientes de sincronizar.")
        for numero, res in resultados:
            print(f"  {numero}: " + ("✅ registrada en Google Sheets" if res.get("ok") else f"❌ {res.get('motivo')}"))
        conexion.close(); conexion_store.close()
        return

    grafo = construir_grafo(checkpointer=SqliteSaver(conexion), store=store,
                            registrar_externo=registrar_oc_en_sheets
                            if config.SINCRONIZAR_SHEETS and os.getenv("ZAPIER_MCP_TOKEN") else None)
    cfg = {
        "configurable": {"thread_id": args.hilo},
        "recursion_limit": config.LIMITE_PASOS,
        "tags": ["apra", "u5"],
        "metadata": {"hilo": args.hilo, "version": "u5", "guardrails": "on" if config.GUARDRAILS else "off", "modelo": config.MODELO_PRINCIPAL},
    }

    previos = grafo.get_state(cfg).values.get("messages", [])
    print(f"APRA · hilo '{args.hilo}'" + (f" · conversación retomada ({len(previos)} mensajes)" if previos else ""))
    if interrupciones(grafo, cfg):
        print("Hay una orden de compra que quedó esperando aprobación antes del reinicio.")
        if not atender_pausas(grafo, cfg):
            conexion.close(); conexion_store.close()
            return
    print("Escribe 'salir' para terminar.\n")

    while True:
        try:
            entrada = input("Tú: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if entrada.lower() in {"salir", "exit", "quit"}:
            break
        if not entrada:
            continue
        ejecutar(grafo, {"messages": [HumanMessage(entrada)]}, cfg)
        if not atender_pausas(grafo, cfg):
            break
    conexion.close()
    conexion_store.close()


if __name__ == "__main__":
    main()
