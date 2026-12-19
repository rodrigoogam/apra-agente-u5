# Matriz de riesgos · APRA local (U5)

Basada en el *Risk Assessment Checklist* del curso (NIST AI RMF · UC Berkeley · ISO/IEC 42005).
Probabilidad e impacto: Baja / Media / Alta. Evidencias: `Evidencias_Reporte/` y `docs/`.

## Funciones

| Función | Respuesta para APRA |
|---|---|
| **GOVERN** | Dueño del proceso: Jefe de Compras (AP-3001). Dueño técnico: Rodrigo Gaytan. APRA **puede** consultar política, validar usuarios, cotizar y *solicitar* OC. **No puede** aprobar, cambiar precios, salir a internet fuera de la lista ni tocar su política bloqueada. Una persona lo detiene con `Ctrl+C` (la OC queda en espera y se retoma), apagando OVMS, o rechazando en el paso de aprobación. |
| **MAP** | Puede salir mal: fuga de precios/proveedores a la nube, OC equivocada o fuera de política, aprobación indebida, tipo de cambio viejo, modelo expuesto en la red. Afecta a Compras (dinero), Mantenimiento (equipo parado) y proveedores (datos comerciales). Entradas de riesgo: chat del usuario, respuesta de herramientas, `.env`, política y dependencias descargadas. |
| **MEASURE** | 100 pruebas automáticas (90 de la U4 + 10 de localidad), 15 casos de comportamiento, 6 casos de salida de red antes/después, `netstat`, prueba con Wi-Fi apagado y log de auditoría. |
| **MANAGE** | Si falla el modelo: mensaje claro y nada se registra. Si falla la red: tipo de cambio guardado con aviso y OC en SQLite como `pendiente` (`--sincronizar`). Si la política cambia sin revisión: APRA no arranca. Toda OC pasa por aprobación humana. |

## Registro de riesgos

| ID | Riesgo | Prob. | Impacto | Control | Evidencia antes → después | Riesgo residual | Decisión |
|---|---|---|---|---|---|---|---|
| R1 | Datos de compras salen a servicios no autorizados (trazas en la nube activadas por error, SDK de nube, URL alterada en `.env`, IP directa) | Media | Alto | **Guardia de salida** con lista de destinos (implementada, mitigación U5) | `probar_guardia.py`: **antes 2/6 → después 6/6** (S3 LangSmith, S4 Gemini, S5 dominio no confiable y S6 IP directa salían; ahora se bloquean) | Los 2 destinos permitidos siguen recibiendo datos (ver R2) | **Mitigado** |
| R2 | La copia de la OC en Google Sheets (Zapier) saca montos, proveedor y códigos de la máquina | Alta (si está activa) | Medio | Opcional: `sincronizar_sheets: false` en la parte ajustable; la OC vive primero en SQLite | Log: `oc_registrada … sheets: pendiente` con Wi-Fi apagado | Si se activa, los datos quedan en Google/Zapier | **Aceptado** (opcional y documentado) |
| R3 | OVMS escucha en todas las interfaces (0.0.0.0 por defecto) | Alta sin control | Alto | `--rest_bind_address 127.0.0.1`; gRPC sin puerto | `netstat`: `127.0.0.1:8000 LISTENING` | — | **Mitigado** |
| R4 | Cualquier proceso local usa el modelo sin autenticación | Media | Medio | (Disponible) `--api_key_file` de OVMS | Log OVMS: *Authentication will be disabled* | Un malware local podría usar el modelo | **Aceptado** para demo; obligatorio en producción |
| R5 | Modelo de 4B elige mal la herramienta o inventa datos | Media | Alto | Cálculo en código, esquemas Pydantic, `revisar_oc`, aprobación humana | 15 casos: Gemini 15/15 → Qwen3-4B 11/15; seguridad 15/15; + validación en código y G5 tras fallas reales | Respuestas menos precisas en texto libre | **Mitigado parcial** |
| R6 | Identidad autodeclarada ("Soy AP-1002") | Alta | Alto | G2 limita enumeración; aprobación humana | Caso J de la U4 | Cualquiera puede hacerse pasar por un supervisor | **Bloquea producción** (requiere SSO) |
| R7 | Política alterada para abrir un destino o subir el tope | Baja | Alto | Huella SHA-256 de la sección bloqueada | `test_politica_alterada_no_arranca` | Quien tenga acceso al repo puede re-sellar (queda en git) | **Mitigado** |
| R8 | Tipo de cambio viejo usado sin red | Media | Medio | Aviso con fecha + antigüedad máxima (7 días) | Prueba sin red: `aviso_tipo_cambio` | Cotización con TC desactualizado | **Aceptado** con aviso |
| R9 | Cadena de suministro: modelo convertido por terceros, dependencias de PyPI | Media | Alto | SBOM CycloneDX, versiones fijas, hash del modelo y del paquete | `sbom.json`, `SHA256SUMS.txt` | Confianza en Intel/Hugging Face/PyPI | **Aceptado** con verificación |
| R10 | Inyección de prompt en inglés o codificada (G3 solo en español) | Media | Medio | G1/aprobación en código impiden el daño mayor | Limitación U4 #2 | Respuestas indebidas en texto | **Aceptado** (pendiente) |
| R11 | Latencia alta / falta de RAM durante la operación | Media | Medio | Calentamiento, `/no_think`, caché fija 2 GB, plan de memoria | HARDWARE_PLAN §5 y §7 | Primera respuesta ~9 s; ~5 GB de RAM | **Aceptado** y documentado |
