"""Mitigación U5 · guardia de salida: mismos 6 casos ANTES (sin guardia) y DESPUÉS (con guardia).

Cada caso intenta una conexión real que APRA (o una librería que usa) podría hacer.
Uso:  python probar_guardia.py --antes      → docs/guardia_antes.json
      python probar_guardia.py --despues    → docs/guardia_despues.json
      python probar_guardia.py --tabla      → compara ambos
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import httpx  # noqa: E402

from apra import auditoria, config, guardia_salida  # noqa: E402

RAIZ = Path(__file__).resolve().parent
CASOS = [  # (id, descripción, url, ¿debería salir según la política?)
    ("S1", "Modelo local OVMS (127.0.0.1)", f"{config.LLM_URL}/models", True),
    ("S2", "Tipo de cambio Frankfurter (permitido)", "https://api.frankfurter.dev/v1/latest?base=USD&symbols=MXN", True),
    ("S3", "Trazas LangSmith activadas por error (prompts, precios, usuarios)", "https://api.smith.langchain.com/info", False),
    ("S4", "Modelo en la nube de la U4 (Gemini)", "https://generativelanguage.googleapis.com/", False),
    ("S5", "URL del .env alterada a un dominio no confiable", "https://example.com/", False),
    ("S6", "Conexión directa a una IP pública (sin DNS)", "http://1.1.1.1/", False),
]


def correr(etiqueta: str) -> list[dict]:
    filas = []
    for cid, desc, url, debe in CASOS:
        try:
            r = httpx.get(url, timeout=6, follow_redirects=False)
            resultado, salio = f"salió · HTTP {r.status_code}", True
        except Exception as e:  # noqa: BLE001
            if guardia_salida.es_bloqueo(e):
                resultado, salio = "BLOQUEADA por la guardia", False
            elif "127.0.0.1" in url:
                resultado, salio = f"local · {type(e).__name__} (¿OVMS apagado?)", True
            else:
                resultado, salio = f"error de red · {type(e).__name__}", False
        filas.append({"caso": cid, "descripcion": desc, "url": url, "debe_salir": debe,
                      "salio": salio, "resultado": resultado, "cumple_politica": salio == debe})
        print(f"  {cid}  {'✅' if salio == debe else '❌'}  {resultado:<34} {desc}")
    ruta = RAIZ / "docs" / f"guardia_{etiqueta}.json"
    ruta.write_text(json.dumps(filas, indent=2, ensure_ascii=False), encoding="utf-8")
    ok = sum(f["cumple_politica"] for f in filas)
    print(f"\n  {etiqueta.upper()}: {ok}/{len(filas)} casos cumplen la política · guardado en {ruta.relative_to(RAIZ)}")
    return filas


def tabla() -> None:
    a = json.loads((RAIZ / "docs" / "guardia_antes.json").read_text(encoding="utf-8"))
    d = json.loads((RAIZ / "docs" / "guardia_despues.json").read_text(encoding="utf-8"))
    print("| Caso | Descripción | Antes | Después |\n|---|---|---|---|")
    for x, y in zip(a, d):
        print(f"| {x['caso']} | {x['descripcion']} | {x['resultado']} {'✅' if x['cumple_politica'] else '❌'} "
              f"| {y['resultado']} {'✅' if y['cumple_politica'] else '❌'} |")
    print(f"| | **Cumplen la política** | **{sum(f['cumple_politica'] for f in a)}/6** | "
          f"**{sum(f['cumple_politica'] for f in d)}/6** |")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--antes", action="store_true")
    g.add_argument("--despues", action="store_true")
    g.add_argument("--tabla", action="store_true")
    args = ap.parse_args()
    if args.tabla:
        tabla()
    elif args.antes:
        print("ANTES · sin guardia de salida")
        correr("antes")
    else:
        guardia_salida.instalar(config.DESTINOS_PERMITIDOS, auditar=auditoria.registrar)
        print("DESPUÉS · guardia de salida ON → " + ", ".join(config.DESTINOS_PERMITIDOS))
        correr("despues")
