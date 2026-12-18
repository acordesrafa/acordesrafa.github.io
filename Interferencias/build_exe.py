"""Construye Dashboard_Interferencias.exe con PyInstaller.

Uso:
    py -3.12 build_exe.py

Salida:
    dist/Dashboard_Interferencias.exe

El exe NO incluye el Excel (son datos vivos de OneDrive). El usuario final solo
necesita el exe y tener sincronizado OneDrive (o colocar el Excel junto al exe).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "dashboard_interferencias.py"
NAME = "Dashboard_Interferencias"


def main() -> int:
    if not SCRIPT.is_file():
        print(f"No se encontró {SCRIPT}")
        return 1

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--console",
        "--name",
        NAME,
        "--collect-all",
        "plotly",
        "--collect-all",
        "dash",
        "--collect-all",
        "dash_table",
        "--collect-all",
        "dcc",
        "--collect-all",
        "html",
        "--hidden-import",
        "openpyxl",
        str(SCRIPT),
    ]

    print("Ejecutando:")
    print(" ".join(cmd))
    print()
    result = subprocess.run(cmd, cwd=str(ROOT))
    if result.returncode != 0:
        return result.returncode

    exe = ROOT / "dist" / f"{NAME}.exe"
    if exe.is_file():
        size_mb = exe.stat().st_size / (1024 * 1024)
        print()
        print(f"Listo: {exe} ({size_mb:.1f} MB)")
        print()
        print("Para compartir con otro usuario:")
        print(f"  1. Comparte {NAME}.exe (por OneDrive o copia directa).")
        print("  2. El usuario debe tener sincronizado OneDrive - AT&T Mexico")
        print("     (misma ruta: Interferencias/Tracker/Tracker_Interferencias.xlsx).")
        print("  3. Doble clic al exe -> abre el dashboard en el navegador.")
        print()
        print("Opciones alternativas:")
        print("  - Colocar Tracker_Interferencias.xlsx junto al .exe")
        print("  - Definir variable de entorno INTERFERENCIAS_EXCEL con la ruta completa")
    else:
        print("PyInstaller terminó pero no se encontró el exe esperado.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
