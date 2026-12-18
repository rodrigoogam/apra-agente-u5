"""Perfil de la máquina para la U5 (sección 1 y 2 de la rúbrica).

Muestra dos vistas del mismo equipo y las guarda en docs/perfil_maquina.json:
  1. Lo que ve Windows: CPU, RAM total/libre y todas las tarjetas de video.
  2. Lo que ve OpenVINO: los dispositivos donde de verdad puede correr el modelo.
Ojo: que OpenVINO *detecte* un dispositivo no significa que Intel lo *soporte*
(la RTX 3050 aparece vía OpenCL, pero el plugin GPU solo está soportado en GPU Intel).

No guarda nombre del equipo, usuario ni números de serie.

Uso:  python perfil_maquina.py
"""
from __future__ import annotations

import json
import platform
import subprocess
from datetime import datetime
from pathlib import Path

SALIDA = Path(__file__).parent / "docs" / "perfil_maquina.json"
GB = 1024 ** 3


def _powershell(consulta: str):
    """Ejecuta una consulta CIM en PowerShell y devuelve el JSON como objeto Python."""
    cmd = ["powershell", "-NoProfile", "-Command", f"{consulta} | ConvertTo-Json -Depth 3"]
    salida = subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout
    datos = json.loads(salida) if salida.strip() else []
    return datos if isinstance(datos, list) else [datos]


def vista_windows() -> dict:
    cpu = _powershell("Get-CimInstance Win32_Processor | "
                      "Select-Object Name, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed")[0]
    so = _powershell("Get-CimInstance Win32_OperatingSystem | "
                     "Select-Object TotalVisibleMemorySize, FreePhysicalMemory")[0]
    gpus = _powershell("Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion")
    total_gb = so["TotalVisibleMemorySize"] * 1024 / GB   # Windows lo reporta en KB
    libre_gb = so["FreePhysicalMemory"] * 1024 / GB
    return {
        "sistema": f"{platform.system()} {platform.release()} ({platform.version()})",
        "cpu": cpu["Name"].strip(),
        "nucleos": cpu["NumberOfCores"],
        "hilos": cpu["NumberOfLogicalProcessors"],
        "ram_total_gb": round(total_gb, 1),
        "ram_libre_gb": round(libre_gb, 1),
        "ram_uso_pct": round(100 * (1 - libre_gb / total_gb)),
        "gpus_windows": [{"nombre": g["Name"], "driver": g["DriverVersion"]} for g in gpus],
    }


def vista_openvino() -> dict:
    try:
        import openvino as ov
    except ImportError:
        return {"error": "openvino no está instalado (pip install openvino)"}
    core = ov.Core()
    dispositivos = {}
    for dev in core.available_devices:
        info = {"nombre": core.get_property(dev, "FULL_DEVICE_NAME")}
        try:
            info["capacidades"] = list(core.get_property(dev, "OPTIMIZATION_CAPABILITIES"))
        except Exception:  # no todos los dispositivos exponen la propiedad
            pass
        if dev.startswith("GPU"):
            try:
                info["memoria_gb"] = round(core.get_property(dev, "GPU_DEVICE_TOTAL_MEM_SIZE") / GB, 1)
            except Exception:
                pass
        dispositivos[dev] = info
    return {"version": ov.get_version(), "dispositivos": dispositivos}


def main() -> None:
    perfil = {
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "windows": vista_windows(),
        "openvino": vista_openvino(),
    }
    w, o = perfil["windows"], perfil["openvino"]

    print("\n=== Perfil de la máquina (APRA · U5) ===")
    print(f"Sistema : {w['sistema']}")
    print(f"CPU     : {w['cpu']}  ({w['nucleos']} núcleos / {w['hilos']} hilos)")
    print(f"RAM     : {w['ram_total_gb']} GB total · {w['ram_libre_gb']} GB libres ({w['ram_uso_pct']} % en uso)")
    print("GPU que ve Windows:")
    for g in w["gpus_windows"]:
        print(f"  - {g['nombre']}")
    print("\nDispositivos que ve OpenVINO:")
    if "error" in o:
        print(f"  {o['error']}")
    else:
        print(f"  (OpenVINO {o['version']})")
        for dev, info in o["dispositivos"].items():
            extra = f" · {info['memoria_gb']} GB" if "memoria_gb" in info else ""
            caps = f"\n      capacidades: {', '.join(info['capacidades'])}" if "capacidades" in info else ""
            print(f"  - {dev:6} {info['nombre']}{extra}{caps}")
        print("\nDetectado no es lo mismo que soportado: el plugin GPU de OpenVINO solo está soportado en GPU Intel.")

    SALIDA.parent.mkdir(exist_ok=True)
    SALIDA.write_text(json.dumps(perfil, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nGuardado en {SALIDA.relative_to(Path(__file__).parent)}")


if __name__ == "__main__":
    main()
