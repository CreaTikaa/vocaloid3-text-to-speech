"""
MikuSpeak, les mises à jour : la dernière version publiée sur GitHub remplace l'application.

Rien n'est envoyé à part la demande elle-même. curl est celui de Windows : l'exe n'a pas besoin d'OpenSSL.
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from engine import MikuError, tr

REPOSITORY = "CreaTikaa/vocaloid3-text-to-speech"
PAGE = f"https://github.com/{REPOSITORY}/releases/latest"
FILE = "MikuSpeak.exe"
FROZEN = getattr(sys, "frozen", False)      # lancé depuis l'exe, pas depuis le code


def _curl(*arguments, seconds: int) -> bytes:
    curl = Path(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "curl.exe")
    try:
        done = subprocess.run([str(curl), "-sSfL", "--proto", "=https", "--max-time", str(seconds), *arguments],
                              capture_output=True, creationflags=0x08000000)        # sans fenêtre noire
    except OSError as e:
        raise MikuError(tr("Impossible de joindre GitHub.", "Cannot reach GitHub.")) from e
    if done.returncode:
        raise MikuError(tr("Impossible de joindre GitHub.", "Cannot reach GitHub."))
    return done.stdout


def numbers(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version))


def newer_than(version: str) -> dict | None:
    """La version publiée, si elle est plus récente : son numéro, son adresse, son empreinte."""
    release = json.loads(_curl(f"https://api.github.com/repos/{REPOSITORY}/releases/latest", seconds=10))
    if numbers(release["tag_name"]) <= numbers(version):
        return None
    for file in release["assets"]:
        if file["name"] == FILE and str(file.get("digest")).startswith("sha256:"):
            return dict(version=release["tag_name"].lstrip("v"), url=file["browser_download_url"],
                        sha256=file["digest"].removeprefix("sha256:"))
    return None


def _beside(ending: str) -> Path:
    exe = Path(sys.executable)
    return exe.with_name(exe.name + ending)


def _refused(e: OSError) -> MikuError:
    return MikuError(tr(f"Impossible d'écrire dans le dossier de MikuSpeak ({e.strerror}). Télécharge la mise à jour sur GitHub.",
                        f"Cannot write to the MikuSpeak folder ({e.strerror}). Download the update from GitHub."))


def download(release: dict) -> None:
    """Télécharge le nouvel exe à côté de l'actuel, et le vérifie."""
    new = _beside(".new")
    try:
        new.write_bytes(b"")                # dossier protégé : autant le savoir avant de télécharger
        _curl("-o", str(new), release["url"], seconds=300)
        if hashlib.sha256(new.read_bytes()).hexdigest() != release["sha256"]:
            raise MikuError(tr("Le fichier téléchargé est abîmé. La version actuelle reste en place.",
                               "The downloaded file is damaged. The current version stays in place."))
    except OSError as e:
        new.unlink(missing_ok=True)
        raise _refused(e) from e
    except MikuError:
        new.unlink(missing_ok=True)
        raise


def replace_and_restart() -> None:
    """Échange les deux exe, lance le nouveau et s'arrête net. En cas d'échec, la version actuelle reste en place.

    Le programme lit ses propres modules dans son exe, au moment où il en a besoin : après l'échange, il lirait
    ceux de la nouvelle version. Il ne doit donc plus rien faire d'autre que partir."""
    exe, new, old = Path(sys.executable), _beside(".new"), _beside(".old")
    environment = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}      # sinon il réutiliserait nos fichiers dépliés
    ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        old.unlink(missing_ok=True)
        exe.rename(old)                     # Windows permet de renommer un programme ouvert, pas de l'effacer
        try:
            new.rename(exe)
            subprocess.Popen([str(exe)], cwd=exe.parent, env=environment)
        except OSError:
            exe.unlink(missing_ok=True)
            old.rename(exe)
            raise
    except OSError as e:
        raise _refused(e) from e
    os._exit(0)


def clean() -> None:
    """Efface l'ancienne version, une fois qu'elle s'est refermée."""
    if FROZEN:
        try:
            _beside(".old").unlink(missing_ok=True)
        except OSError:
            pass                            # encore ouverte : ce sera pour la prochaine fois
