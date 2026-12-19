"""Cliente del modelo local (OVMS) sobre la API compatible con OpenAI.

Problema medido en la U5: con /no_think, el reasoning_parser de OVMS (qwen3) a veces clasifica la
respuesta COMPLETA como razonamiento: llega en `reasoning_content` y `content` queda vacío
(41 tokens generados, 0 visibles; logs/respuesta_vacia.json). LangChain descarta ese campo.
Ajuste: si `content` viene vacío y no hay tool_calls, se rescata `reasoning_content`; si trae una
llamada en formato Hermes (<tool_call>{...}</tool_call>), se convierte en tool_call real.
"""
from __future__ import annotations

import json
import re
import uuid

from langchain_openai import ChatOpenAI

PATRON_TOOL = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.DOTALL)
PATRON_THINK = re.compile(r"</?think>")


def _razonamiento(response) -> str:
    try:
        if isinstance(response, dict):
            return response["choices"][0]["message"].get("reasoning_content") or ""
        msg = response.choices[0].message
        return getattr(msg, "reasoning_content", None) or (getattr(msg, "model_extra", None) or {}).get(
            "reasoning_content") or ""
    except (AttributeError, IndexError, KeyError, TypeError):
        return ""


def rescatar(mensaje, razon: str) -> None:
    """Modifica el AIMessage en sitio cuando content llegó vacío."""
    if mensaje.tool_calls or str(mensaje.content).strip() or not razon.strip():
        return
    llamadas = []
    for bloque in PATRON_TOOL.findall(razon):
        try:
            dato = json.loads(bloque)
            args = dato.get("arguments", {})
            llamadas.append({"name": dato["name"], "args": json.loads(args) if isinstance(args, str) else args,
                             "id": f"call_{uuid.uuid4().hex[:12]}", "type": "tool_call"})
        except (ValueError, KeyError, TypeError):
            continue
    if llamadas:
        mensaje.tool_calls = llamadas
        mensaje.content = ""
    else:
        mensaje.content = PATRON_THINK.sub("", PATRON_TOOL.sub("", razon)).strip()
    mensaje.additional_kwargs["rescatado_de_reasoning"] = True


class ChatOVMS(ChatOpenAI):
    def _create_chat_result(self, response, generation_info=None):
        resultado = super()._create_chat_result(response, generation_info)
        razon = _razonamiento(response)
        if razon and resultado.generations:
            rescatar(resultado.generations[0].message, razon)
        return resultado
