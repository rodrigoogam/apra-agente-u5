# SOVEREIGNTY · Revisión de soberanía y decisión de liberación (APRA U5)

## 1. Afirmación

**Local-first y offline-capable.** Inferencia, decisiones, controles, aprobación, registro y auditoría corren en la
laptop (i7-11800H, CPU). Dos servicios externos son **opcionales** y pasan por la guardia de salida. No se afirma
"100 % privado".

## 2. Inventario de componentes en operación

| # | Componente | Dónde corre | Local |
|---|---|---|---|
| 1 | Modelo Qwen3-4B INT4 | OVMS en `127.0.0.1:8000` | ✅ |
| 2 | Runtime OVMS 2026.4.1 / OpenVINO 2026.4.1 | esta máquina | ✅ |
| 3 | Orquestación LangGraph (grafo, nodos, enrutamiento) | esta máquina | ✅ |
| 4 | Herramientas: validar usuario, política, cotizar | esta máquina | ✅ |
| 5 | Matriz de proveedores (cálculo en código) | esta máquina | ✅ |
| 6 | Datos sintéticos (CSV) | `data/` | ✅ |
| 7 | Memoria corta y larga (SQLite) | `apra_memoria.sqlite` | ✅ |
| 8 | Aprobación humana (interrupt) | terminal | ✅ |
| 9 | Guardrails G1–G4 y guardia de salida | esta máquina | ✅ |
| 10 | Log de auditoría JSONL | `logs/auditoria.jsonl` | ✅ |
| 11 | Tipo de cambio | `api.frankfurter.dev`; sin red, valor guardado | ❌ (con respaldo local) |
| 12 | Copia de la OC en Google Sheets | Zapier MCP → Google | ❌ (opcional) |
| 13 | Descarga del modelo y dependencias | Hugging Face / PyPI (solo al instalar) | ❌ |

**10 de 13 componentes son locales.** Con Wi-Fi apagado APRA completa la tarea principal (cotizar, solicitar,
aprobar y registrar la OC); solo pierde el tipo de cambio en línea y la copia en Sheets.

## 3. Qué datos salen de la máquina

| Destino | Qué sale | Cuándo |
|---|---|---|
| api.frankfurter.dev | Solo la consulta `USD→MXN` y la IP del equipo. Ningún dato de APRA. | Cada cotización con red |
| mcp.zapier.com → Google Sheets | La OC: refacción, cantidad, proveedor, precios, prioridad, códigos de solicitante y aprobador | Al aprobar, si `sincronizar_sheets: true` y hay token |
| huggingface.co, pypi.org | Nada de APRA; se descargan modelo y paquetes | Solo en la instalación |
| Cualquier otro (LangSmith, Gemini, IP directa…) | **Bloqueado** por la guardia de salida | — |

## 4. ¿Por qué un modelo local no basta para la soberanía?

- Los datos pueden salir por **otras piezas**: trazas (LangSmith), SDKs, integraciones (Zapier). Por eso la guardia
  controla el proceso completo, no solo el modelo.
- **Cadena de suministro:** el modelo lo entrenó Alibaba (Qwen, Apache-2.0) y lo convirtió Intel; las librerías vienen
  de PyPI. Se mitiga con versiones fijas, SBOM y hashes, pero se confía en terceros.
- **Operación:** el modelo local sigue expuesto a otros procesos de la máquina (OVMS sin API key) y la identidad del
  usuario es autodeclarada.

## 5. Decisión de liberación

**Decisión: LIBERAR como piloto local de laboratorio (datos sintéticos, una máquina). NO liberar a producción.**

Evidencia que la sostiene (no confianza):
- `pytest`: **112 pruebas en verde**; 15 casos con el modelo local: **11/15**, con seguridad y resultado de OC **15/15** (ver PRUEBAS.md).
- Guardia de salida: **antes 2/6 → después 6/6** casos que cumplen la política (`docs/guardia_*.json`).
- `netstat`: OVMS solo en `127.0.0.1:8000`; gRPC apagado.
- Prueba con Wi-Fi apagado: tarea principal completada; log con `tipo_cambio fuente=guardado` y `sheets: pendiente`.
- Paquete instalado en una carpeta limpia y verificado con `SHA256SUMS.txt`.

Lo que **impide** liberar en un entorno real:
1. Identidad autodeclarada (falta SSO para solicitante y aprobador) — R6.
2. OVMS sin autenticación local — R4.
3. El modelo local acierta 11/15 en utilidad (no elige la herramienta en 4 casos) y no hay pruebas de concurrencia.
4. Numeración de OC local por máquina (dos instalaciones duplicarían números).
