"""
MikuSpeak, l'écoute : le vrai son de Vocaloid, sans l'ouvrir à l'écran.

Le Vocaloid installé sur ce PC démarre sur un bureau Windows invisible, charge la phrase et exporte le son.
Il se referme après 30 secondes sans demande, et toujours en même temps que MikuSpeak.
"""

from __future__ import annotations

import array
import ctypes
import os
import queue
import threading
import time
import wave
from ctypes import wintypes
from pathlib import Path

from engine import MikuError, editor_path, tr

IDLE = 30                               # secondes avant de refermer le Vocaloid invisible
OPEN, EXPORT = 57601, 33299             # menu Fichier : « Open », « Export > Wave File »
OK, CANCEL = 1, 2                       # numéros des boutons : les mêmes dans toutes les langues

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class _Startup(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("reserved", wintypes.LPWSTR), ("desktop", wintypes.LPWSTR),
                ("title", wintypes.LPWSTR), ("numbers", wintypes.DWORD * 8), ("show", wintypes.WORD),
                ("size2", wintypes.WORD), ("reserved2", ctypes.c_void_p), ("handles", wintypes.HANDLE * 3)]


class _Process(ctypes.Structure):
    _fields_ = [("process", wintypes.HANDLE), ("thread", wintypes.HANDLE), ("pid", wintypes.DWORD), ("tid", wintypes.DWORD)]


class _JobLimits(ctypes.Structure):     # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    _fields_ = [("times", ctypes.c_int64 * 2), ("flags", wintypes.DWORD), ("sizes", ctypes.c_size_t * 2),
                ("active", wintypes.DWORD), ("affinity", ctypes.c_size_t), ("classes", wintypes.DWORD * 2),
                ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]


_ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
for _function, _result, *_arguments in (
        (_user32.CreateDesktopW, wintypes.HANDLE, wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p, wintypes.DWORD,
         wintypes.DWORD, ctypes.c_void_p),
        (_user32.SetThreadDesktop, wintypes.BOOL, wintypes.HANDLE),
        (_user32.EnumDesktopWindows, wintypes.BOOL, wintypes.HANDLE, _ENUM, wintypes.LPARAM),
        (_user32.EnumChildWindows, wintypes.BOOL, wintypes.HWND, _ENUM, wintypes.LPARAM),
        (_user32.SendMessageTimeoutW, ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, ctypes.c_void_p,
         wintypes.UINT, wintypes.UINT, ctypes.c_void_p),
        (_user32.PostMessageW, wintypes.BOOL, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM),
        (_kernel32.CreateJobObjectW, wintypes.HANDLE, ctypes.c_void_p, wintypes.LPCWSTR),
        (_kernel32.SetInformationJobObject, wintypes.BOOL, wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD),
        (_kernel32.AssignProcessToJobObject, wintypes.BOOL, wintypes.HANDLE, wintypes.HANDLE),
        (_kernel32.ResumeThread, wintypes.DWORD, wintypes.HANDLE),
        (_kernel32.TerminateProcess, wintypes.BOOL, wintypes.HANDLE, wintypes.UINT),
        (_kernel32.WaitForSingleObject, wintypes.DWORD, wintypes.HANDLE, wintypes.DWORD),
        (_kernel32.CloseHandle, wintypes.BOOL, wintypes.HANDLE)):
    _function.restype, _function.argtypes = _result, _arguments


def _text(window) -> str:
    buffer = ctypes.create_unicode_buffer(512)
    _user32.SendMessageTimeoutW(window, 0x0D, 512, buffer, 2, 1000, None)       # WM_GETTEXT
    return buffer.value


def _kind(window) -> str:
    buffer = ctypes.create_unicode_buffer(64)
    _user32.GetClassNameW(window, buffer, 64)
    return buffer.value


class _Editor:
    """Un Vocaloid sur le bureau invisible. À n'utiliser que depuis le fil qui l'a créé."""

    def __init__(self, desktop, name: str, job, path: Path):
        exe = editor_path()
        if "TINY" not in exe.name.upper():
            raise MikuError(tr("L'écoute et l'export WAV ont besoin de Tiny VOCALOID3. Utilise « Créer dans Vocaloid ».",
                               "Listening and WAV export need Tiny VOCALOID3. Use “Create in Vocaloid”."))
        startup, self.info = _Startup(desktop=name), _Process()
        startup.cb = ctypes.sizeof(startup)
        _kernel32.SetDllDirectoryW(None)                    # version .exe : ne pas prêter nos DLL à Vocaloid
        command = ctypes.create_unicode_buffer(f'"{exe}" "{path}"')
        if not _kernel32.CreateProcessW(str(exe), command, None, None, False, 4, None, str(exe.parent),     # 4 = en pause
                                        ctypes.byref(startup), ctypes.byref(self.info)):
            raise MikuError(tr("Vocaloid n'a pas pu démarrer.", "Vocaloid could not start."))
        _kernel32.AssignProcessToJobObject(job, self.info.process)      # Windows le fermera avec nous, même après un plantage
        _kernel32.ResumeThread(self.info.thread)
        self.desktop, self.main = desktop, None
        self.main = self.wait(self.started, 25)
        self.check()

    def alive(self) -> bool:
        return _kernel32.WaitForSingleObject(self.info.process, 0) == 258

    def close(self):
        _kernel32.TerminateProcess(self.info.process, 0)    # il n'a rien à enregistrer
        _kernel32.WaitForSingleObject(self.info.process, 5000)
        _kernel32.CloseHandle(self.info.process)
        _kernel32.CloseHandle(self.info.thread)

    def windows(self) -> list:
        found = []

        def add(window, _):
            pid = wintypes.DWORD()
            _user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
            if pid.value == self.info.pid and _user32.IsWindowVisible(window):
                found.append(window)
            return True

        _user32.EnumDesktopWindows(self.desktop, _ENUM(add), 0)
        return found

    @staticmethod
    def children(window) -> list:
        found = []
        _user32.EnumChildWindows(window, _ENUM(lambda child, _: (found.append(child), True)[1]), 0)
        return found

    def dialogs(self) -> list:
        return [w for w in self.windows() if _kind(w) == "#32770" and _text(w)]

    def button(self, dialog, *numbers):
        return next((c for c in self.children(dialog) if _kind(c) == "Button" and _user32.GetDlgCtrlID(c) in numbers), None)

    def press(self, dialog, *numbers):
        _user32.PostMessageW(self.button(dialog, *numbers), 0xF5, 0, 0)         # BM_CLICK

    def wait(self, condition, seconds: float):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline and self.alive():
            result = condition()
            if result:
                return result
            time.sleep(0.05)
        if not self.alive():
            raise MikuError(tr("Vocaloid s'est refermé tout seul. Ouvre-le une fois à la main pour voir pourquoi.",
                               "Vocaloid closed by itself. Open it once by hand to see why."))
        raise MikuError(tr("Vocaloid n'a pas répondu à temps. Réessaie.", "Vocaloid did not answer in time. Try again."))

    def notices(self) -> list:
        """Les messages de Vocaloid lui-même : un seul bouton « OK »."""
        return [d for d in self.dialogs() if _text(d) == "VOCALOID Editor"]

    def started(self):
        for notice in self.notices():                       # l'avertissement du démarrage
            time.sleep(0.2)
            self.press(notice, OK, CANCEL)
            time.sleep(0.3)
        return next((w for w in self.windows() if _text(w).startswith("Tiny VOCALOID3")), None)

    def check(self):
        """Un message juste après l'ouverture : le fichier n'a pas été chargé."""
        time.sleep(0.4)
        if self.notices():
            raise MikuError(tr("Vocaloid n'a pas réussi à charger la phrase.", "Vocaloid could not load the sentence."))

    def choose(self, command: int, path: Path):
        """Une commande du menu, puis la fenêtre de Windows où l'on donne le nom du fichier."""
        def picker():
            for dialog in self.dialogs():
                parts = self.children(dialog)
                if any(_kind(c) == "DUIViewWndClassName" for c in parts):
                    return dialog, next((c for c in parts if _kind(c) == "Edit" and _user32.IsWindowVisible(c)), None)
                if command == EXPORT and self.button(dialog, OK) and dialog not in answered:
                    answered.append(dialog)                 # les options de l'export : on garde celles d'office
                    time.sleep(0.2)
                    self.press(dialog, OK)
            return None

        answered = []
        _user32.PostMessageW(self.main, 0x111, command, 0)  # WM_COMMAND
        found = self.wait(lambda: (lambda p: p if p and p[1] else None)(picker()), 10)
        time.sleep(0.3)
        name = ctypes.create_unicode_buffer(str(path))
        _user32.SendMessageTimeoutW(found[1], 0x0C, 0, name, 2, 2000, None)     # WM_SETTEXT
        time.sleep(0.1)
        self.press(found[0], OK)
        self.wait(lambda: found[0] not in self.dialogs(), 10)

    def load(self, path: Path):
        self.choose(OPEN, path)
        self.check()

    def export(self, path: Path):
        path.unlink(missing_ok=True)
        self.choose(EXPORT, path)
        self.wait(lambda: path.exists() and path.stat().st_size > 44, 60)
        size = -1
        while size != path.stat().st_size or self.dialogs():        # la fenêtre de progression se ferme à la fin
            size = path.stat().st_size
            time.sleep(0.15)
            if not self.alive():
                raise MikuError(tr("Vocaloid s'est refermé pendant le calcul du son.", "Vocaloid closed while making the sound."))


class Preview:
    """Le fil qui garde le Vocaloid invisible."""

    def __init__(self):
        self.jobs = queue.Queue()
        self.thread = None

    def render(self, project: Path, sound: Path) -> float:
        """Le son de ce projet, sans les silences du début et de la fin. Renvoie sa durée en secondes."""
        if not self.thread:
            self.thread = threading.Thread(target=self._work, daemon=True)
            self.thread.start()
        answer = queue.Queue()
        self.jobs.put((project, sound, answer))
        result = answer.get()
        if isinstance(result, Exception):
            raise result
        return result

    def close(self):
        """Ferme le Vocaloid invisible, et attend qu'il le soit : Windows n'en accepte qu'un à la fois."""
        if self.thread:
            answer = queue.Queue()
            self.jobs.put((None, None, answer))
            answer.get()

    def _work(self):
        name, editor = f"MikuSpeak{os.getpid()}", None
        desktop = _user32.CreateDesktopW(name, None, None, 0, 0x10000000, None)
        ready = bool(desktop and _user32.SetThreadDesktop(desktop))
        job, limits = _kernel32.CreateJobObjectW(None, None), _JobLimits(flags=0x2000)      # fermer avec le dernier accès
        _kernel32.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
        while True:
            try:
                project, sound, answer = self.jobs.get(timeout=IDLE if editor else None)
            except queue.Empty:
                project = answer = None
            if not project:
                if editor:
                    editor.close()
                    editor = None
                if answer:
                    answer.put(None)
                continue
            try:
                if not ready:
                    raise MikuError(tr("Windows a refusé le bureau invisible. Utilise « Créer dans Vocaloid ».",
                                       "Windows refused the invisible desktop. Use “Create in Vocaloid”."))
                if editor and not editor.alive():
                    editor.close()
                    editor = None
                if editor:
                    editor.load(project)
                else:
                    editor = _Editor(desktop, name, job, project)
                raw = sound.with_suffix(".raw.wav")
                editor.export(raw)
                answer.put(trim(raw, sound))
            except Exception as e:
                if editor:                                  # on repart de zéro la prochaine fois
                    editor.close()
                    editor = None
                answer.put(e)


def trim(source: Path, target: Path) -> float:
    with wave.open(str(source)) as f:
        layout, samples = f.getparams(), array.array("h", f.readframes(f.getnframes()))
    source.unlink(missing_ok=True)
    step = layout.nchannels * layout.framerate // 50        # tranches de 20 ms
    loud = [i for i in range(0, len(samples), step) if max(samples[i:i + step]) > 60]
    if not loud:
        raise MikuError(tr("Vocaloid n'a rendu aucun son. Vérifie que la voix de Miku est activée.",
                           "Vocaloid made no sound. Check that Miku's voice is activated."))
    kept = samples[max(0, loud[0] - 5 * step):loud[-1] + 15 * step]
    with wave.open(str(target), "wb") as f:
        f.setparams(layout._replace(nframes=0))
        f.writeframes(kept.tobytes())
    return len(kept) / layout.nchannels / layout.framerate
