# Recette de « MikuSpeak.exe », suivie par build.py
import re
from pathlib import Path
from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo,
                                                 VarStruct, VSVersionInfo)

version = re.search(r'^VERSION = "(.+)"', Path(SPECPATH, "MikuSpeak.pyw").read_text("utf-8"), re.M).group(1)
numbers = tuple(int(n) for n in (version + ".0.0.0").split(".")[:4])
details = {
    "FileDescription": "MikuSpeak",
    "ProductName": "MikuSpeak",
    "FileVersion": version,
    "ProductVersion": version,
    "InternalName": "MikuSpeak",
    "OriginalFilename": "MikuSpeak.exe",
    "LegalCopyright": "GNU GPL version 3",
    "Comments": "Outil de fan, non officiel / Unofficial fan-made tool",
}

a = Analysis(
    ["MikuSpeak.pyw"],
    # la DLL est à part pour que PyInstaller ajoute celles dont elle a besoin (MSVCP140.dll…)
    binaries=[("lib/espeakng_loader/espeak-ng.dll", "lib/espeakng_loader")],
    datas=[("lib/words", "lib/words"), ("lib/espeakng_loader/espeak-ng-data", "lib/espeakng_loader/espeak-ng-data"),
           ("icon.ico", "."), ("about.png", "."), ("LICENCES.txt", ".")],
    # jamais utilisés ici ; _hashlib et _ssl amèneraient OpenSSL (5 Mo)
    excludes=["PIL", "numpy", "_hashlib", "_ssl", "_decimal", "_bz2", "_lzma"],
)
# L'exe déplie ses fichiers à chaque lancement : autant laisser les fuseaux horaires, les traductions et les logos
# de Tcl, et une police qui ne sert pas.
a.datas = [d for d in a.datas if not re.search(r"^_tcl_data.(tzdata|msgs)|^_tk_data.(msgs|images)|Roboto", d[0])]

exe = EXE(
    PYZ(a.pure), a.scripts, a.binaries, a.datas,
    name="MikuSpeak", icon="icon.ico", console=False, upx=False,
    version=VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[StringFileInfo([StringTable("040904B0", [StringStruct(*d) for d in details.items()])]),
              VarFileInfo([VarStruct("Translation", [0x409, 1200])])]),
)
