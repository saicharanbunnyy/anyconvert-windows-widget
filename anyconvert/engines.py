"""Find external engines, including Windows installs that are not on PATH."""
import os
import shutil
import sys
from pathlib import Path

WINDOWS_PLACES = {
    "soffice": [r"{ProgramFiles}\LibreOffice\program",
                r"{ProgramFiles(x86)}\LibreOffice\program"],
    "pandoc": [r"{ProgramFiles}\Pandoc", r"{LOCALAPPDATA}\Pandoc"],
    "ffmpeg": [r"{LOCALAPPDATA}\Microsoft\WinGet\Links", r"{ProgramFiles}\ffmpeg\bin"],
    "pdftotext": [r"{LOCALAPPDATA}\Microsoft\WinGet\Links", r"{ProgramFiles}\poppler\Library\bin"],
    "pdftoppm": [r"{LOCALAPPDATA}\Microsoft\WinGet\Links", r"{ProgramFiles}\poppler\Library\bin"],
}


def find(tool: str) -> str | None:
    exe = f"{tool}.exe" if os.name == "nt" else tool
    # 1. an "engines" folder next to the app (for portable or bundled copies)
    base = Path(sys.executable if getattr(sys, "frozen", False) else __file__).parent
    for hit in (base / "engines").rglob(exe):
        return str(hit)
    # 2. PATH, then 3. the usual Windows install folders
    if found := shutil.which(tool):
        return found
    if os.name == "nt":
        for pattern in WINDOWS_PLACES.get(tool, []):
            folder = pattern
            for var in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
                folder = folder.replace("{" + var + "}", os.environ.get(var, ""))
            if (path := Path(folder, exe)).is_file():
                return str(path)
    return None
