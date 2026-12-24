"""Genera paquete portable + instalador Windows Setup (.exe) con Inno Setup 6 para Benchline Monitor."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def find_iscc() -> str | None:
    for cand in [
        shutil.which("ISCC"),
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe"),
        r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        r"C:\Program Files\Inno Setup 6\ISCC.exe",
    ]:
        if cand and Path(cand).exists():
            return str(cand)
    return None


def main() -> int:
    if "--skip-bundle" not in sys.argv:
        subprocess.check_call([sys.executable, str(ROOT / "build_portable.py")], cwd=str(ROOT))
    iscc = find_iscc()
    if not iscc:
        print("Inno Setup 6 no encontrado; solo se generó el paquete Portable.")
        return 0
    subprocess.check_call([iscc, str(ROOT / "installer" / "setup.iss")], cwd=str(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
