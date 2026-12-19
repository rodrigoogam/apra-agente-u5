# Política del agente

- `politica_agente.yaml` → **bloqueado** (localidad y seguridad) y **ajustable** (operación).
- `bloqueado.sha256` → huella de la sección bloqueada. Si no coincide, APRA no arranca.
- Cambiar algo bloqueado = editar el YAML **y** re-sellar en un commit revisado:
  `$env:PYTHONPATH="src"; python -m apra.politica --sellar`
- Verificar: `$env:PYTHONPATH="src"; python -m apra.politica`
