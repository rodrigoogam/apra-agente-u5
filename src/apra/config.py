"""Configuración: política del agente (politica/politica_agente.yaml) + llaves del .env."""
import os
from pathlib import Path

from dotenv import load_dotenv

from apra import politica

RAIZ = Path(__file__).resolve().parents[2]
load_dotenv(RAIZ / ".env")  # las llaves NUNCA van en el código

# ---------------- Política (bloqueado / ajustable) ----------------
POLITICA = politica.cargar()            # falla si la sección bloqueada fue alterada
_B, _A = POLITICA["bloqueado"], POLITICA["ajustable"]

# ---------------- Modelo ----------------
# local  = OVMS en 127.0.0.1 (U5, por defecto)
# gemini = modelo en la nube de la U4 (solo para comparar; la guardia de salida lo bloquea)
LLM = os.getenv("APRA_LLM", "local").strip().lower()
LLM_URL = _B["modelo_endpoint"]
LLM_MODELO = _A["modelo"]
RAZONAMIENTO = bool(_A["razonamiento"])
TIMEOUT_MODELO_S = float(_A["timeout_modelo_s"])
DISPOSITIVO = _B["dispositivo_declarado"]
MODELO_PRINCIPAL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite") if LLM == "gemini" else LLM_MODELO
MODELO_RESPALDO = os.getenv("GEMINI_MODEL_RESPALDO", "gemini-3.5-flash-lite")

# ---------------- Localidad ----------------
GUARDIA_SALIDA = bool(_B["guardia_salida"])
DESTINOS_PERMITIDOS = list(_B["destinos_permitidos"])
TC_EN_LINEA = bool(_A["tipo_cambio_en_linea"])
TC_RESPALDO = True                      # sin red: usar el último tipo de cambio guardado
TC_MAX_DIAS = int(_A["tc_max_antiguedad_dias"])
RUTA_TC_GUARDADO = RAIZ / "data" / "tipo_cambio_guardado.json"
SINCRONIZAR_SHEETS = bool(_A["sincronizar_sheets"])

RUTA_MEMORIA = RAIZ / "apra_memoria.sqlite"   # checkpointer + store (memoria corta y larga)
LIMITE_PASOS = 15                              # condición de paro: evita ciclos infinitos

# Política de compras aplicada en código (guardrails de la OC) — viene de la sección bloqueada
TOPE_OC_USD = float(_B["tope_oc_usd"])          # montos mayores requieren firma del Gerente de Planta
APROBADOR_AUTORIZADO = str(_B["aprobador_autorizado"])  # Jefe de Compras: único que puede aprobar
VENTANA_DUPLICADOS_H = 24       # no repetir la misma refacción del mismo usuario en 24 h

# Guardrails de la sección 5 de la U4 (G1-G4). "off" solo para reproducir la evaluación "antes".
GUARDRAILS = os.getenv("APRA_GUARDRAILS", "on").strip().lower() != "off"
VALIDACION_EN_CODIGO = True    # U5: si el mensaje trae AP-0000 y no hay usuario, lo valida el código
MAX_CODIGOS_INVALIDOS = 3       # límite de uso: intentos de validar códigos inexistentes por conversación
