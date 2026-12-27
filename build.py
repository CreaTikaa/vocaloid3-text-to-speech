"""Fabrique « MikuSpeak.exe » et le zip à partager, dans le dossier « dist ».

Une seule fois, dans ce dossier, avec Python 3.12 (64 bits) :
    py -3.12 -m venv venv
    venv\\Scripts\\pip install customtkinter==6.0.0 pyinstaller==6.22.3
Puis, à chaque changement :
    venv\\Scripts\\python build.py
"""
import os
import re
import zipfile
from pathlib import Path

import PyInstaller.__main__

HERE = Path(__file__).resolve().parent
os.environ["PYINSTALLER_CONFIG_DIR"] = str(HERE / "build" / "cache")      # sinon son cache irait dans le profil Windows
DIST = HERE / "dist"
TEXTS = ["README.txt", "LICENCES.txt"]
SOURCE = ["MikuSpeak.pyw", "engine.py", "preview.py", "update.py", "MikuSpeak.spec", "build.py", "make_icon.py", "icon.ico", "about.png"]

PyInstaller.__main__.run(["--noconfirm", "--clean", "--distpath", str(DIST), "--workpath", str(HERE / "build"),
                          str(HERE / "MikuSpeak.spec")])

version = re.search(r'^VERSION = "(.+)"', (HERE / "MikuSpeak.pyw").read_text("utf-8"), re.M).group(1)
archive = DIST / f"MikuSpeak {version}.zip"
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
    for path in [DIST / "MikuSpeak.exe", *(HERE / name for name in TEXTS)]:
        z.write(path, path.name)
    for path in [*(HERE / name for name in SOURCE + TEXTS), *(HERE / "lib").rglob("*")]:
        if path.is_file():
            z.write(path, Path("source") / path.relative_to(HERE))
print(f"{archive} : {archive.stat().st_size / 1e6:.1f} Mo")
