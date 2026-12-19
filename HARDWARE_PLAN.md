# HARDWARE_PLAN · APRA en local (U5)

> Borrador del paso 1. Los valores marcados **(estimado)** se reemplazan por mediciones en los pasos 2 y 3.
> Perfil completo de la máquina: `python perfil_maquina.py` → `docs/perfil_maquina.json`.

## 1. Afirmación de localidad

**APRA es local-first y offline-capable.** La inferencia del modelo, la matriz de proveedores, los controles
(tope, duplicados, separación de funciones), la aprobación humana, el registro de la OC y el log de auditoría
corren en esta laptop. Dos servicios son opcionales y solo se usan si hay red y el guardia de salida los
permite: el tipo de cambio en línea (Frankfurter) y la copia de la OC en Google Sheets (Zapier MCP).
Sin red, APRA usa el último tipo de cambio guardado (con fecha y aviso) y deja la OC como `sheets: pendiente`.

## 2. Máquina

| Componente | Valor | ¿Lo usa OpenVINO? |
|---|---|---|
| CPU | Intel Core i7-11800H (11.ª gen, Tiger Lake-H) · 8 núcleos / 16 hilos · 2.30 GHz base · capacidades FP32, INT8 | `CPU` → **dispositivo principal** |
| GPU 0 | Intel UHD Graphics (iGPU) · 6.3 GB compartidos con la RAM · FP16, INT8 | `GPU.0` → experimento de comparación |
| GPU 1 | NVIDIA GeForce RTX 3050 Laptop (dGPU) · 4 GB · FP32, INT8 (sin FP16) | `GPU.1` **detectada vía OpenCL, pero no soportada** (el plugin GPU solo está soportado en GPU Intel) → descartada; prueba opcional como caso fallido |
| NPU | No tiene (no es Core Ultra) | — |
| RAM | 15.6 GB · 1.4 GB libres al perfilar (91 % en uso) | **Límite principal del diseño** |

Perfil medido con OpenVINO 2026.5.1 (`docs/perfil_maquina.json`).

## 3. Sistema actual (U4) y propuesto (U5)

| Pieza | U4 | U5 | Local |
|---|---|---|---|
| Modelo | Gemini (nube) | Qwen3-4B INT4 en OVMS, `127.0.0.1` | ✅ |
| Trazas | LangSmith (nube) | Log de auditoría JSONL local | ✅ |
| Tipo de cambio | Frankfurter | Frankfurter si hay red; si no, último valor guardado | híbrido |
| Registro OC | SQLite + Sheets | SQLite; Sheets opcional y diferido (`--sincronizar`) | ✅ / ❌ |
| Datos, matriz, guardrails, aprobación | locales | sin cambios | ✅ |

```mermaid
flowchart LR
    U[Supervisor en la terminal] --> FE[filtro_entrada G3]
    FE --> AG[agente LangGraph]
    AG -->|HTTP 127.0.0.1:8000| OVMS[OVMS · Qwen3-4B INT4 · CPU]
    AG --> HL[herramientas locales: usuarios, política, cotizaciones, matriz]
    AG --> TC[tipo de cambio]
    TC -->|guardia de salida| FR[(Frankfurter · opcional)]
    TC -.sin red.-> CACHE[(último TC guardado)]
    AG --> RO[revisar_oc] --> AP[aprobación humana AP-3001] --> REG[registrar_oc · SQLite]
    REG -->|guardia de salida| SH[(Google Sheets · opcional)]
    AG --> LOG[(log de auditoría JSONL)]
```

## 4. Modelo, precisión y runtime

- **Modelo:** Qwen3-4B, usado en la versión ya convertida por Intel `OpenVINO/Qwen3-4B-int4-ov` (model card en
  Hugging Face). Convertirlo localmente no cabía: 10.4 GB libres en disco contra ~13 GB necesarios, más la RAM justa.
  La conversión con `optimum-cli` se demuestra en local con Qwen3-1.7B (modelo de respaldo). Es el más pequeño de la lista que la documentación de OVMS
  marca como compatible con llamadas a herramientas (`--tool_parser hermes3`). APRA no le pide cálculos al
  modelo (el código calcula), así que un modelo pequeño debería bastar. *Hipótesis a comprobar en el paso 5.*
- **Precisión:** pesos INT4 (compresión NNCF vía `optimum-cli`). INT8 se descarta por memoria (≈ el doble).
- **Runtime:** **OVMS** (servido) en lugar de OpenVINO GenAI incrustado: expone una API compatible con OpenAI,
  así LangGraph solo cambia el cliente del modelo, y el puerto se puede auditar con `netstat`.
  Escucha solo en `127.0.0.1`.
- **Dispositivo:** CPU. La UHD Graphics se prueba como comparación de latencia.
- **Modo de razonamiento de Qwen3:** **desactivado** (`/no_think`). Medido con la misma pregunta: 28.7 s y 360 tokens
  con razonamiento, contra ~2–3 s y ~30 tokens sin él, con una respuesta equivalente. El razonamiento además sale en
  inglés en `reasoning_content`; OVMS lo separa de la respuesta (`reasoning_parser: qwen3`).
- **Instalación sin privilegios:** OVMS en `%USERPROFILE%\ovms` y modelos en `%USERPROFILE%\models`, fuera del repo
  (escribir en `C:\` pedía administrador; el agente no necesita esos derechos).

## 5. Estimación de memoria

Arquitectura de Qwen3-4B: 36 capas · 8 cabezas KV · 128 dimensiones por cabeza · pesos originales en BF16.

| Concepto | Cálculo | GB |
|---|---|---|
| Pesos originales BF16 | 4.0 B parámetros × 2 bytes | ≈ 8.0 |
| Pesos INT4 | ≈ 4.0 B × 0.5 bytes + capas que quedan en INT8 | ≈ 2.5 (estimado) |
| Caché KV por token (FP16, peor caso) | 2 × 36 × 8 × 128 × 2 bytes = 144 KB | — |
| Caché KV para 8,192 tokens | 144 KB × 8,192 | ≈ 1.2 → se reserva `cache_size` = 2 |
| Runtime OVMS / OpenVINO | | ≈ 1.0 (estimado) |
| Agente Python (LangGraph) | | ≈ 0.5 (estimado) |
| **Total para correr** | | **≈ 6** |

- **Disponible hoy:** 1.4 GB libres (91 % en uso, medido). **No cabe sin cerrar programas.** Antes de la demo hay que
  liberar ≥ 7 GB y fijar el tamaño de la caché en OVMS (no dejar el valor por defecto).
- **Conversión:** `optimum-cli` carga primero los pesos BF16 (~8 GB) más memoria de trabajo; es probable que
  supere la RAM libre. Se intentará con todo cerrado.

## 6. Plan si no cabe

1. **Conversión en la nube, inferencia en local:** convertir en un entorno en la nube (p. ej. Colab) y bajar
   solo el modelo INT4. No viaja ningún dato de APRA, solo pesos públicos, así que la afirmación local-first se mantiene.
2. **Modelo ya convertido:** `OpenVINO/Qwen3-4B-int4-ov` y mostrar la conversión con Qwen3-1.7B.
3. **Modelo más pequeño:** Qwen3-1.7B INT4 si la RAM libre no alcanza ni cerrando programas
   (riesgo: peores llamadas a herramientas; se mide con los 15 casos).
4. **Opción en la nube para inferencia:** el mismo OVMS en una VM con CPU Intel Xeon. APRA pasaría a **híbrido**
   y los precios y proveedores saldrían de la máquina; solo se aceptaría con un contrato de tratamiento de datos.

## 7. Mediciones (paso 2, 18 dic 2026)

OVMS 2026.4.1 (OpenVINO 2026.4.1) · `OpenVINO/Qwen3-4B-int4-ov` · CPU · `--cache_size 2` · `127.0.0.1:8000`.

| Medición | Resultado | Contra lo estimado |
|---|---|---|
| Tamaño del modelo INT4 en disco | 2.13 GiB (archivo principal 2.26 GB) | ≈ 2.5 estimado ✔ |
| Tamaño original (BF16, Hugging Face) | *captura S2-03* | ≈ 8 estimado |
| Red | REST en `127.0.0.1:8000`; gRPC no se inicia (sin `--port`) | ✔ |
| RAM de OVMS antes de la primera pregunta | 0.46 GB (los pesos se leen del disco al usarse: mmap) | — |
| RAM de OVMS después de usarlo / pico / privada | 3.42 / 4.35 / 4.62 GB | ≈ 5.5 estimado (pesos + caché + runtime) ✔ |
| Uso de la caché KV en una pregunta corta | 0.3 % de 2.0 GB (estática) | — |
| Latencia en frío (1.ª pregunta, `/no_think`) | 9.12 s · 27 tokens | — |
| Latencia en caliente (3 repeticiones, `/no_think`) | 2.18 / 2.90 / 3.14 s · 27–33 tokens → **≈ 11 tokens/s** | — |
| Latencia con razonamiento (misma pregunta) | 28.71 s · 360 tokens | — |

**Hipótesis 1 (arranque en frío):** "la primera pregunta es lenta por la carga de pesos desde disco; las siguientes
tardarán 1–3 s". **Se cumplió:** 9.1 s → 2.2–3.1 s. El log de OVMS muestra solo ~1.3 s de generación en la primera
pregunta; el resto fue la carga. Consecuencia: antes de la demo se lanza una pregunta de calentamiento, y se dice.

**Hipótesis 2 (modo de razonamiento):** "desactivarlo baja la latencia sin perder calidad en preguntas simples".
**Se cumplió:** ~10× menos tiempo con una respuesta equivalente. Queda por comprobar en las llamadas a herramientas (paso 5).

**Memoria total esperada para la demo:** OVMS ~4.6 GB + agente ~0.5 GB ≈ 5.1 GB, dentro de los ~11 GB liberables.

**Riesgo detectado:** OVMS arranca sin API key ("Authentication will be disabled"). 127.0.0.1 bloquea otras
máquinas, pero cualquier proceso local puede llamar al modelo. Candidato a control (`--api_key_file`) en la matriz de riesgos.

### Caso fallido: conversión local (y su ajuste)

```
optimum-cli export openvino --model Qwen3-1.7B --task text-generation-with-past --weight-format int4 Qwen3-1.7B-int4-ov
```
Entorno aparte (`conversion/.venv`): optimum-intel 2.4.1 · nncf 3.5.0 · openvino 2026.4.1 · torch 2.15.0 (CPU).
Original Qwen3-1.7B: **4.06 GB** (safetensors BF16). Resultado: **falló** al escribir el IR intermedio
(`RuntimeError: ios_base::badbit set: iostream stream error`, código de salida 1). Causa más probable: disco
(≈ 2 GB libres después de instalar el entorno y descargar el original). **Ajuste:** se usa el modelo convertido por
Intel con NNCF (`OpenVINO/Qwen3-4B-int4-ov`, model card) y se documenta el antes/después con sus tamaños publicados.
Para repetirlo: ≥ 10 GB libres en disco, o convertir en la nube y descargar solo el IR INT4.

### Pendientes

| Medición | Paso |
|---|---|
| Latencia con las herramientas de APRA (prompts de ~3–4k tokens) | 3 |
| CPU contra UHD Graphics (GPU.0) e intento en RTX (GPU.1, no soportada) | 3 |
| Acierto en los 15 casos: Gemini contra Qwen3-4B INT4 | 5 |
