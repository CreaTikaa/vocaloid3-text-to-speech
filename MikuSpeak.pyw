"""
MikuSpeak : on écrit une phrase en français, en anglais ou dans les deux, Miku la dit dans Vocaloid 3.

Écrire -> regarder les notes sur le clavier -> « Écouter » -> « Créer dans Vocaloid » (Ctrl+Entrée).
La fenêtre est ici ; les sons et les fichiers sont dans engine.py, l'écoute dans preview.py,
les mises à jour dans update.py.

Logiciel libre, GNU GPL version 3 ou ultérieure : voir LICENCES.txt.
"""

from __future__ import annotations

import ctypes
import json
import math
import os
import queue
import shutil
import tempfile
import threading
import tkinter as tk
import winsound
from pathlib import Path
from tkinter import filedialog
from tkinter import font as tkfont

import customtkinter as ctk

import engine as miku
import update
from engine import tr
from preview import Preview

VERSION = "1.3"
HERE = Path(__file__).resolve().parent
SETTINGS = Path(os.environ.get("APPDATA") or Path.home()) / "MikuSpeak" / "settings.json"
ESPEAK_URL = "https://github.com/espeak-ng/espeak-ng"

# Couleurs : (thème clair, thème sombre). Windows choisit.
SHEET = ("#FFFFFF", "#1D2124")          # la feuille où l'on écrit
CONSOLE = ("#E8EDED", "#282D32")        # les réglages
WHITE_ROW, BLACK_ROW, LINE = ("#F6F9F9", "#3A4148"), ("#EAF0F0", "#333A40"), ("#D3DCDC", "#282D32")
WHITE_KEY, BLACK_KEY = ("#FFFFFF", "#BAC3C6"), ("#46525A", "#1D2124")
INK, QUIET = ("#1F2A2E", "#E7ECEC"), ("#56666D", "#A0ABB0")
TEAL, TEAL_HOVER, ON_TEAL = ("#27B5AA", "#39C5BB"), ("#3CC4BA", "#63D6CD"), "#0C2A28"
OTHER = ("#7B69D6", "#A796F2")          # les mots anglais
ALERT = ("#BE2459", "#F28BAC")          # les rubans de l'icône
WELL, CHOSEN, TRACK = ("#D5DDDE", "#1D2124"), ("#FFFFFF", "#48525A"), ("#B4C1C3", "#566169")


class Roll(ctk.CTkBaseClass):
    """La phrase sur un clavier de piano, comme dans l'éditeur de Vocaloid."""

    ROW, KEYS, MARGIN, PER_SECOND = 9, 30, 14, 112          # en pixels, pour un écran à 100 %

    def __init__(self, master, face: str, picked, **kwargs):
        self.canvas, self.picked, self.areas = None, picked, []         # picked : appelé quand on clique sur un mot
        super().__init__(master, **kwargs)
        self.face, self.fonts = face, {}
        self.notes, self.message, self.beat, self.offset = [], "", 1000, 0
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0)
        self.canvas.place(relwidth=1, relheight=1)
        self.canvas.bind("<MouseWheel>", lambda e: self.scroll(-e.delta / 120 * 70))
        self.canvas.bind("<Button-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.drag)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.canvas.bind("<Motion>", lambda e: self.canvas.configure(cursor="hand2" if self.word_at(e) else ""))

    # ------------------------------------------------------------------ contenu

    def show(self, notes, bpm: int, spoken: bool, follow: bool):
        """Les notes de la phrase. « follow » : garder la fin en vue, pendant qu'on écrit."""
        ms = 60000 / bpm / 480
        first = notes[0].tick
        self.notes = [((n.tick - first) * ms, (n.tick - first + n.length) * ms, n.pitch, n.lyric, n.lang) for n in notes]
        self.message, self.beat = "", 1000 if spoken else 60000 / bpm
        self.offset = float("inf") if follow else self.offset
        self._draw()

    def say(self, message: str):
        self.notes, self.message, self.offset = [], message, 0
        self._draw()

    @property
    def seconds(self) -> float:
        return self.notes[-1][1] / 1000 if self.notes else 0

    # ------------------------------------------------------------------ défilement (phrases longues)

    def scroll(self, pixels: float):
        self.offset += self._apply_widget_scaling(pixels)
        self._draw()

    def press(self, event):
        self.grab = self.pressed = event.x

    def release(self, event):
        word = self.word_at(event)
        if word and abs(event.x - self.pressed) < self._apply_widget_scaling(5):       # un clic, pas un défilement
            self.picked(*word)

    def word_at(self, event):
        return next((word for x0, y0, x1, y1, word in self.areas if x0 <= event.x < x1 and y0 <= event.y < y1), None)

    def drag(self, event):
        self.offset, self.grab = self.offset + self.grab - event.x, event.x
        self._draw()

    # ------------------------------------------------------------------ dessin

    def font(self, size: int) -> tkfont.Font:
        size = -max(8, round(self._apply_widget_scaling(size)))
        if size not in self.fonts:
            self.fonts[size] = tkfont.Font(family=self.face, size=size)
        return self.fonts[size]

    def _draw(self, no_color_updates=False):
        super()._draw(no_color_updates)
        if self.canvas is None:
            return
        c, px, color = self.canvas, self._apply_widget_scaling, self._apply_appearance_mode
        width, height = self.winfo_width(), self.winfo_height()
        row, keys = max(4, round(px(self.ROW))), round(px(self.KEYS))
        if width < 2 * keys:
            return                                                  # la fenêtre n'a pas encore sa taille
        c.delete("all")
        c.configure(bg=color(WHITE_ROW))

        # hauteurs visibles : autour de la voix de Miku, ou plus haut / plus bas si les notes y sont
        rows = height // row + 1
        top = miku.BASE_PITCH + rows // 2
        if self.notes:
            pitches = [n[2] for n in self.notes]
            top = max(top, max(pitches) + 3)
            top = min(top, max(min(pitches) + rows - 3, max(pitches) + 3))
        for i in range(rows):
            if (top - i) % 12 in (1, 3, 6, 8, 10):
                c.create_rectangle(keys, i * row, width, (i + 1) * row, fill=color(BLACK_ROW), width=0)
            elif (top - i) % 12 in (4, 11):                         # mi-fa et si-do : deux touches blanches
                c.create_line(keys, i * row, width, i * row, fill=color(BLACK_ROW))

        # défilement
        scale = px(self.PER_SECOND) / 1000
        room = width - keys
        content = self.notes[-1][1] * scale + 2 * px(self.MARGIN) if self.notes else 0
        self.offset = max(0, min(self.offset, content - room))
        left = keys + px(self.MARGIN) - self.offset

        # une ligne par seconde (parlé) ou par temps (à plat)
        step = self.beat * scale
        for i in range(int((width - left) / step) + 1):
            if left + i * step >= keys:
                c.create_line(left + i * step, 0, left + i * step, height, fill=color(LINE))

        # notes, puis mots au-dessus, décalés d'un cran s'ils se gênent
        words, self.areas = [], []                                  # mot : gauche, haut, texte, droite, bas, langue
        for start, end, pitch, lyric, lang in self.notes:
            x0, x1, y = left + start * scale, left + end * scale, (top - pitch) * row
            if x1 > keys and x0 < width:
                c.create_rectangle(x0, y, max(x0 + 2, x1 - max(1, px(1))), y + row, fill=color(OTHER if lang == "en" else TEAL), width=0)
            if lyric != "-" or not words:
                words.append([x0, y, lyric.strip("-") or "", x1, y + row, lang])
            else:
                words[-1][1], words[-1][3], words[-1][4] = min(words[-1][1], y), x1, max(words[-1][4], y + row)
        font = self.font(12)
        line, placed = font.metrics("linespace"), []
        for x, y, word, right, bottom, lang in words:
            size = font.measure(word)
            if word and x + size > keys and x < width:
                y -= px(3)
                for _ in range(4):
                    if any(x < b and a < x + size and y - line < d and e < y for a, e, b, d in placed) and y > 2 * line:
                        y -= line
                y = max(y, line)
                placed.append((x, y - line, x + size + px(3), y))
                c.create_text(x, y, text=word, anchor="sw", font=font, fill=color(INK))
                self.areas.append((max(keys, x), y - line, max(right, x + size), bottom, (word, lang)))

        if self.message:
            c.create_text(keys + room / 2, height / 2, text=self.message, width=room - px(60), justify="center",
                          font=self.font(14), fill=color(QUIET))
        elif self.notes:
            text = f"{self.seconds:.1f} s"
            c.create_text(width - px(12), px(8), text=text.replace(".", tr(",", ".")), anchor="ne", font=self.font(12),
                          fill=color(QUIET))
        if content > room:                                          # où l'on est dans la phrase
            x = keys + room * self.offset / content
            c.create_rectangle(x, height - px(4), x + room * room / content, height, fill=color(QUIET), width=0)

        # le clavier
        c.create_rectangle(0, 0, keys, height, fill=color(WHITE_KEY), width=0)
        for i in range(rows):
            y, note = i * row, (top - i) % 12
            if note in (1, 3, 6, 8, 10):
                c.create_line(0, y + row // 2, keys, y + row // 2, fill=color(LINE))
                c.create_rectangle(0, y, round(keys * 0.6), y + row, fill=color(BLACK_KEY), width=0)
            elif note in (4, 11):
                c.create_line(0, y, keys, y, fill=color(LINE))


class Choice(ctk.CTkFrame):
    """Deux ou trois possibilités côte à côte, une seule choisie."""

    def __init__(self, app: App, master, options, start: str):
        super().__init__(master, fg_color=WELL, corner_radius=5)
        self.app, self.value, self.buttons = app, start, {}
        for i, (code, fr, en) in enumerate(options):
            button = ctk.CTkButton(self, width=104, height=26, corner_radius=4, font=app.small, hover=False,
                                   command=lambda c=code: self.set(c))
            app.say(button, fr, en)
            app.reachable(button)
            button.grid(row=0, column=i, padx=(2, 0 if i < len(options) - 1 else 2), pady=2)
            for key, step in (("<Left>", -1), ("<Right>", 1)):
                button.bind(key, lambda e, c=code, d=step: self.other(c, d))
            self.buttons[code] = button
        self.paint()

    def paint(self):
        for code, button in self.buttons.items():
            chosen = code == self.value
            button.configure(fg_color=CHOSEN if chosen else WELL, text_color=INK if chosen else QUIET)

    def set(self, code: str):
        if code != self.value:
            self.value = code
            self.paint()
            self.app.refresh()

    def other(self, code: str, step: int):
        codes = list(self.buttons)
        code = codes[(codes.index(code) + step) % len(codes)]
        self.set(code)
        self.buttons[code].focus_set()


class Slider(ctk.CTkSlider):
    """Curseur fin, comme ceux du mixeur de Vocaloid. « values » : les valeurs possibles, dans l'ordre."""

    def __init__(self, app: App, master, number: ctk.CTkLabel, values, start: int, text):
        last = len(values) - 1
        super().__init__(master, from_=0, to=last, number_of_steps=last, height=18, border_width=8, corner_radius=1,
                         button_corner_radius=3, button_length=0, fg_color=TRACK, progress_color=TRACK,
                         button_color=TEAL, button_hover_color=TEAL_HOVER, command=self.moved)
        self.app, self.number, self.values, self.start, self.text = app, number, list(values), start, text
        self.value = None
        self.bind("<Double-Button-1>", lambda e: self.after(10, self.put, start))       # retour au réglage normal
        for keys, step in (("<Left>", -1), ("<Down>", -1), ("<Right>", 1), ("<Up>", 1)):
            self.bind(keys, lambda e, d=step: self.moved(self.get() + d, show=True))
        self.bind("<Home>", lambda e: self.put(start))
        self.bind("<<TraverseIn>>", lambda e: self.configure(button_color=INK))
        self.bind("<FocusOut>", lambda e: self.configure(button_color=TEAL))

    def moved(self, position: float, show: bool = False):
        position = max(0, min(len(self.values) - 1, round(position)))
        if show:
            self.set(position)
        if self.values[position] != self.value:
            self.value = self.values[position]
            self.app.say(self.number, *self.text(self.value))
            self.app.refresh()

    def put(self, value):
        """La valeur possible la plus proche ; le réglage normal si ce n'est pas un nombre."""
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            value = self.start
        self.moved(min(range(len(self.values)), key=lambda i: abs(self.values[i] - value)), show=True)


class App(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=CONSOLE)
        self.title("MikuSpeak")
        self.iconbitmap(str(HERE / "icon.ico"))
        self.iconbitmap(default=str(HERE / "icon.ico"))
        self.geometry("660x640")
        self.minsize(620, 590)
        self.protocol("WM_DELETE_WINDOW", self.leave)

        faces = set(tkfont.families())
        face = "Bahnschrift" if "Bahnschrift" in faces else "Segoe UI"
        self.small, self.normal = ctk.CTkFont(face, 13), ctk.CTkFont(face, 14)
        self.strong, self.large = ctk.CTkFont(face, 15), ctk.CTkFont("Segoe UI", 19)

        saved = self.load()
        if saved.get("interface") in ("fr", "en"):
            miku.ui_lang = saved["interface"]
        self.words = {}                     # élément -> (texte français, texte anglais)
        self.job = None                     # création, écoute, ajout ou mise à jour en cours
        self.forced = {}                    # mots dont on a corrigé la langue en cliquant dessus
        self.voice = Preview()              # le Vocaloid invisible
        self.sound = self.playing = None    # (réglages, fichier, durée) du dernier son ; fin de lecture prévue
        self.release = None                 # nouvelle version trouvée sur GitHub
        self.leaving = self.over = False
        self.tip = ""                       # le conseil sur les couleurs, tant qu'il est affiché
        self.latest = self.timer = None     # aperçu : dernière demande, attente avant de la faire
        self.waiting = 0                    # réponses attendues des autres fils
        self.jobs, self.answers = queue.Queue(), queue.Queue()

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=3, minsize=70)
        self.grid_rowconfigure(1, weight=2, minsize=120)
        self.build_sheet()
        self.roll = Roll(self, face, self.flip, height=176, bg_color=WHITE_ROW)
        self.roll.grid(row=1, column=0, sticky="nsew")
        self.build_console(saved)

        self.bind("<Configure>", self.resized, add=True)
        for keys in ("<Control-Return>", "<Control-KP_Enter>"):
            self.bind(keys, self.submit)
            self.text.bind(keys, self.submit)       # ici aussi, pour ne pas ajouter de ligne au texte
        threading.Thread(target=self.work, daemon=True).start()
        self.translate()
        self.typed()
        update.clean()
        self.after(5000, update.clean)              # juste après une mise à jour, l'ancienne se ferme encore
        self.background("news", update.newer_than, VERSION)

    # ------------------------------------------------------------------ construction

    def build_sheet(self):
        sheet = ctk.CTkFrame(self, fg_color=SHEET, corner_radius=0)
        sheet.grid(row=0, column=0, sticky="nsew")
        self.text = ctk.CTkTextbox(sheet, height=96, fg_color=SHEET, text_color=INK, font=self.large, wrap="word",
                                   corner_radius=0, border_width=0, border_spacing=0, undo=True, insertwidth=2,
                                   scrollbar_button_color=TRACK, scrollbar_button_hover_color=QUIET)
        self.text.pack(fill="both", expand=True, padx=(24, 8), pady=(18, 10))
        self.hint = self.say(ctk.CTkLabel(self.text, text_color=QUIET, font=self.large, height=24, fg_color=SHEET),
                             "Écris une phrase…", "Write a sentence…")
        self.hint.bind("<Button-1>", lambda e: self.after(1, self.text.focus_set))
        box = self.text._textbox
        box.bind("<Map>", lambda e: box.focus_set())        # on peut écrire dès l'ouverture
        box.bind("<<Modified>>", self.typed)
        box.bind("<Tab>", lambda e: self.move(box.tk_focusNext()))
        box.bind("<Shift-Tab>", lambda e: self.move(box.tk_focusPrev()))

    def build_console(self, saved: dict):
        console = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        console.grid(row=2, column=0, sticky="ew", padx=24, pady=(16, 14))
        console.grid_columnconfigure(1, weight=1)

        def label(row, fr, en):
            self.say(ctk.CTkLabel(console, font=self.normal, text_color=INK), fr, en).grid(
                row=row, column=0, sticky="w", padx=(0, 22), pady=3)

        def choice(row, key, fr, en, options, start):
            label(row, fr, en)
            start = saved.get(key) if saved.get(key) in [o[0] for o in options] else start
            widget = Choice(self, console, options, start)
            widget.grid(row=row, column=1, columnspan=2, sticky="w", pady=3)
            return widget

        self.lang = choice(0, "lang", "Langue de la phrase", "Sentence language",
                           [("auto", "Auto", "Auto"), ("fr", "Français", "French"), ("en", "Anglais", "English")], "auto")
        self.melody = choice(1, "melody", "Mélodie", "Melody",
                             [("spoken", "Parlée", "Spoken"), ("flat", "Notes à plat", "Flat notes")], "spoken")

        def slider(row, key, fr, en, values, start, text):
            label(row, fr, en)
            number = ctk.CTkLabel(console, font=self.normal, text_color=INK, width=58, anchor="e")
            number.grid(row=row, column=2, sticky="e")
            widget = Slider(self, console, number, values, start, text)
            widget.grid(row=row, column=1, sticky="ew", pady=3)
            widget.put(saved.get(key))
            return widget

        self.speed = slider(2, "speed", "Vitesse", "Speed", range(50, 151, 5), 100, lambda x: (f"{x} %", f"{x} %"))
        self.pitch = slider(3, "pitch", "Hauteur", "Pitch", range(-12, 13), 0,
                            lambda x: 2 * (f"{x:+d}".replace("-", "−") if x else "0",))
        self.gap = slider(4, "gap", "Espace entre les mots", "Space between words",
                          [0, *range(miku.SMALLEST_GAP_MS, 401, 10)], miku.WORD_GAP_MS,
                          lambda x: (f"{x} ms", f"{x} ms") if x else ("liés", "linked"))

        actions = ctk.CTkFrame(console, fg_color="transparent")
        actions.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(14, 0))
        self.button = ctk.CTkButton(actions, height=40, width=210, corner_radius=5, font=self.strong, fg_color=TEAL,
                                    hover_color=TEAL_HOVER, text_color=ON_TEAL, text_color_disabled=QUIET,
                                    command=self.submit)
        self.button.pack(side="left")
        self.player = ctk.CTkButton(actions, height=40, width=120, corner_radius=5, font=self.strong, fg_color=WELL,
                                    hover_color=CHOSEN, text_color=INK, text_color_disabled=QUIET, command=self.play)
        self.say(self.player, "Écouter", "Listen").pack(side="left", padx=(8, 0))
        self.reachable(self.player)
        self.say(ctk.CTkLabel(actions, font=self.small, text_color=QUIET), "Ctrl+Entrée pour créer",
                 "Ctrl+Enter to create").pack(side="right")

        files = ctk.CTkFrame(console, fg_color="transparent")
        files.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        for command, fr, en in ((self.open_project, "Ouvrir…", "Open…"), (self.save_project, "Enregistrer sous…", "Save as…"),
                                (self.export_wav, "Exporter en WAV…", "Export as WAV…"),
                                (self.add_to_project, "Ajouter à un projet…", "Add to a project…"),
                                (self.open_folder, "Dossier des phrases", "Sentences folder")):
            self.link(files, command, fr, en).pack(side="left", padx=(0, 6))

        bottom = ctk.CTkFrame(console, fg_color="transparent")
        bottom.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        bottom.grid_columnconfigure(0, weight=1)
        self.status = ctk.CTkLabel(bottom, text="", font=self.small, justify="left", anchor="nw", height=40)
        self.status.grid(row=0, column=0, sticky="new")
        self.updater = self.link(bottom, self.update_app, "Mettre à jour", "Update")
        self.updater.configure(text_color=TEAL)     # affiché seulement s'il y a une nouvelle version
        self.link(bottom, self.switch_language, "English", "Français").grid(row=0, column=2, sticky="n", padx=(4, 4))
        self.link(bottom, self.about, "À propos", "About").grid(row=0, column=3, sticky="n")

    def resized(self, event):
        """Le message du bas va à la ligne avant les boutons de droite."""
        room = round(self._reverse_window_scaling(self.winfo_width())) - (330 if self.release else 200)
        if event.widget is self and room != self.status.cget("wraplength"):
            self.status.configure(wraplength=room)

    def focus(self):
        """À l'ouverture, customtkinter donne le clavier à la fenêtre : il doit aller au texte."""
        self.text.focus_set()

    def link(self, master, command, fr, en) -> ctk.CTkButton:
        """Bouton discret, sans fond."""
        button = ctk.CTkButton(master, width=0, height=26, corner_radius=4, font=self.small, fg_color="transparent",
                               text_color=QUIET, hover_color=WELL, command=command)
        self.say(button, fr, en)
        self.reachable(button)
        return button

    def reachable(self, button: ctk.CTkButton):
        """Au clavier : Tab pour y aller, Espace ou Entrée pour appuyer."""
        button._text_label.configure(takefocus=1)
        button._canvas.configure(takefocus=0)               # sinon Tab s'arrête deux fois sur le même bouton
        for keys in ("<space>", "<Return>"):
            button.bind(keys, lambda e: button.invoke())
        button.bind("<<TraverseIn>>", lambda e: button.configure(border_width=2, border_color=INK))
        button.bind("<FocusOut>", lambda e: button.configure(border_width=0))

    def move(self, widget) -> str:
        widget.focus_set()
        widget.event_generate("<<TraverseIn>>")
        return "break"

    # ------------------------------------------------------------------ langue de l'interface

    def say(self, widget, fr: str, en: str):
        self.words[widget] = fr, en
        widget.configure(text=tr(fr, en))
        return widget

    def switch_language(self):
        miku.ui_lang = "en" if miku.ui_lang == "fr" else "fr"
        self.translate()

    def translate(self):
        for widget, (fr, en) in self.words.items():
            widget.configure(text=tr(fr, en))
        self.check_install()
        self.refresh()

    def check_install(self) -> str:
        """Sans Vocaloid ou sans Miku, on peut encore enregistrer la phrase, et on le dit."""
        problem = miku.missing()
        if problem:
            self.say(self.button, "Enregistrer la phrase", "Save the sentence")
        else:
            self.say(self.button, "Créer dans Vocaloid", "Create in Vocaloid")
        self.reachable(self.button)
        self.show(problem, ALERT)
        return problem

    # ------------------------------------------------------------------ aperçu

    def typed(self, event=None):
        self.text._textbox.edit_modified(False)
        empty = self.text._textbox.compare("end-1c", "==", "1.0")
        if empty:
            self.hint.place(x=0, y=0)
        else:
            self.hint.place_forget()
        self.refresh(120)

    def settings(self) -> tuple:
        """Dans l'ordre de miku.make_notes."""
        text = self.text.get("1.0", "end-1c")
        words = {miku.bare(w) for w in miku.clean_text(text).split()}
        return (text, self.lang.value, self.melody.value == "spoken", self.speed.value / 100, self.pitch.value,
                self.gap.value, tuple(sorted((w, x) for w, x in self.forced.items() if w in words)))

    def flip(self, words: str, lang: str):
        """Clic sur un mot du clavier : il passe dans l'autre langue, et y reste."""
        for word in words.split():
            self.forced[miku.bare(word)] = "fr" if lang == "en" else "en"
        self.refresh()

    def refresh(self, delay: int = 1):
        """Redessine bientôt les notes. Plusieurs changements rapprochés ne comptent qu'une fois."""
        if hasattr(self, "gap") and not self.timer:         # sans « gap », la fenêtre se construit encore
            self.timer = self.after(delay, self.preview)

    def preview(self):
        self.timer = None
        settings = self.settings()
        if not settings[0].strip():
            self.latest = None
            self.roll.say(tr("Les notes de la phrase s'affichent ici.", "The notes of the sentence show up here."))
            return
        self.latest = "preview", settings
        self.ask(self.latest)

    # ------------------------------------------------------------------ travail en arrière-plan

    def ask(self, job):
        """Un calcul pour le fil d'eSpeak : (sorte, réglages) ou (sorte, réglages, fichier)."""
        self.jobs.put(job)
        self.expect()

    def background(self, kind: str, function, *arguments):
        """Un travail qui peut attendre longtemps (Vocaloid, GitHub), dans son propre fil."""
        def run():
            try:
                result = function(*arguments)
            except Exception as e:                  # pour ne jamais laisser les boutons bloqués
                result = e
            self.answers.put(((kind,), result))

        threading.Thread(target=run, daemon=True).start()
        self.expect()

    def expect(self):
        self.waiting += 1
        if self.waiting == 1:
            self.after(15, self.listen)

    def work(self):
        """Le seul fil qui utilise eSpeak : un calcul à la fois, et les aperçus dépassés sont sautés."""
        while True:
            job = self.jobs.get()
            kind, settings = job[:2]
            result = None
            try:
                if kind == "create":
                    result = miku.create(*settings)[0]
                elif kind in ("save", "render", "export"):
                    miku.write_project(job[2], *settings)
                elif kind == "add":
                    result = miku.make_notes(*settings)
                    miku.add_notes(job[2], *result, settings[2])        # un refus se dit avant de fermer Vocaloid
                elif job is self.latest:
                    result = miku.make_notes(*settings)
            except OSError as e:
                result = miku.MikuError(tr(f"Impossible d'enregistrer la phrase ({e.strerror}).",
                                           f"Cannot save the sentence ({e.strerror})."))
            except Exception as e:
                result = e
            self.answers.put((job, result))

    def tell(self, message: str):
        """Message d'un autre fil, pendant son travail."""
        self.answers.put((("tell",), message))

    def listen(self):
        """Récupère les réponses des autres fils. Ne tourne que s'il y en a à attendre."""
        while not self.over and not self.answers.empty():
            job, result = self.answers.get()
            if job[0] == "tell":
                self.show(result)
                continue
            self.waiting -= 1
            if job[0] == "preview":
                self.show_preview(job, result)
            elif job[0] == "news":                  # sans internet ou sans nouveauté : rien à dire
                if isinstance(result, dict):
                    self.offer(result)
            else:
                getattr(self, "after_" + job[0])(job, result)
        if self.waiting and not self.over:
            self.after(25, self.listen)

    def show_preview(self, job, result):
        if job is not self.latest or result is None:
            return
        if isinstance(result, Exception):
            self.roll.say(self.explain(result))
            return
        at_end = self.text._textbox.compare("insert", ">=", "end-2c")
        self.roll.show(*result, spoken=job[1][2], follow=at_end and self.focus_get() is self.text._textbox)
        if self.status.cget("text") in ("", self.tip):
            self.tip = tr("Violet : anglais. Un mot dans la mauvaise langue ? Clique dessus dans les notes.",
                          "Purple: English. A word in the wrong language? Click it in the notes."
                          ) if len({n.lang for n in result[0]}) > 1 else ""
            self.show(self.tip)

    # ------------------------------------------------------------------ une action à la fois

    def begin(self, kind: str, message: str, file: Path | None = None) -> bool:
        """Lance le calcul d'une action, sauf si une autre est en cours ou s'il n'y a pas de phrase."""
        if self.job:
            return False
        self.quiet()
        self.lock(kind)
        self.show(message)
        self.ask((kind, self.settings(), file))
        return True

    def lock(self, kind: str):
        self.job = kind
        self.button.configure(state="disabled", fg_color=WELL)
        self.player.configure(state="disabled")

    def finish(self, message: str = "", error: Exception | None = None):
        self.job = None
        self.button.configure(state="normal", fg_color=TEAL)
        self.player.configure(state="normal")
        self.show(self.explain(error) if error else message, ALERT if error else QUIET)
        if self.leaving:
            if error:                               # il y a quelque chose à lire : on revient
                self.leaving = False
                self.deiconify()
            else:
                self.end()

    def submit(self, event=None):
        self.begin("create", tr("Création de la phrase…", "Creating the sentence…"))
        return "break"      # pas de retour à la ligne dans le texte

    def after_create(self, job, path):
        if isinstance(path, Exception):
            self.finish(error=path)
            return
        problem = self.check_install()
        if problem:
            self.finish(error=miku.MikuError(tr(f"« {path.stem} » est dans le dossier, sans être ouverte. ",
                                                f"“{path.stem}” is in the folder, but not opened. ") + problem))
            return
        self.show(tr("Ouverture de Vocaloid…", "Opening Vocaloid…"))
        self.path, self.done = path, tr(f"« {path.stem} » s'ouvre dans Vocaloid.", f"“{path.stem}” is opening in Vocaloid.")
        self.background("open", self.open_vocaloid, path)

    def open_vocaloid(self, path: Path):
        self.voice.close()
        miku.open_in_editor(path, self.tell)

    def after_open(self, job, error):
        if error:
            error = miku.MikuError(self.explain(error) + tr(f"\nLa phrase est quand même dans « {self.path.name} ».",
                                                            f"\nThe sentence is in “{self.path.name}” anyway."))
        self.finish(self.done, error)

    # ------------------------------------------------------------------ écoute

    def play(self):
        if self.playing:
            self.quiet()
            return
        if self.sound and self.sound[0] == self.settings():
            self.start_sound()
            return
        self.make_sound("render")

    def make_sound(self, kind: str):
        problem = miku.missing()
        if problem:
            self.show(problem, ALERT)
            return
        folder = Path(tempfile.gettempdir(), "MikuSpeak")
        folder.mkdir(exist_ok=True)
        self.asked = self.settings()
        self.begin(kind, tr("Vocaloid prépare le son…", "Vocaloid is making the sound…"), folder / f"{os.getpid()}.vsqx")

    def after_render(self, job, result):
        if isinstance(result, Exception):
            self.finish(error=result)
        else:
            self.background("play", self.render, job[2])

    def render(self, project: Path):
        process, _ = miku.running_editor()
        if process:
            raise miku.MikuError(tr("Vocaloid est ouvert, et Windows n'en accepte qu'un à la fois. Ferme-le, puis réessaie.",
                                    "Vocaloid is open, and Windows only allows one at a time. Close it, then try again."))
        sound = project.with_suffix(".wav")
        return sound, self.voice.render(project, sound)

    def after_play(self, job, result):
        if isinstance(result, Exception):
            self.finish(error=result)
            return
        self.finish()
        self.sound = self.asked, *result
        if not self.leaving:
            self.start_sound()

    def export_wav(self):
        """Le même son que « Écouter », dans un fichier choisi."""
        text = "" if self.job else self.written()
        self.target = text and self.ask_file(
            filedialog.asksaveasfilename, tr("Exporter le son", "Export the sound"), defaultextension=".wav",
            filetypes=[(tr("Son WAV", "WAV sound"), "*.wav")], initialfile=miku.file_stem(text) + ".wav")
        if not self.target:
            return
        if self.sound and self.sound[0] == self.settings():
            self.keep_sound()                       # déjà calculé pour l'écoute
        else:
            self.make_sound("export")

    def after_export(self, job, result):
        if isinstance(result, Exception):
            self.finish(error=result)
        else:
            self.background("exported", self.render, job[2])

    def after_exported(self, job, result):
        if isinstance(result, Exception):
            self.finish(error=result)
            return
        self.sound = self.asked, *result
        self.keep_sound()

    def keep_sound(self):
        error = None
        try:
            shutil.copyfile(self.sound[1], self.target)
        except OSError as e:
            error = miku.MikuError(tr(f"Impossible d'écrire « {self.target.name} » ({e.strerror}).",
                                      f"Cannot write “{self.target.name}” ({e.strerror})."))
        self.finish(tr(f"Exporté : « {self.target.name} ».", f"Exported: “{self.target.name}”."), error)

    def start_sound(self):
        winsound.PlaySound(str(self.sound[1]), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        self.say(self.player, "Arrêter", "Stop")
        self.reachable(self.player)
        self.playing = self.after(round(self.sound[2] * 1000) + 100, self.quiet)

    def quiet(self):
        if self.playing:
            self.after_cancel(self.playing)
            winsound.PlaySound(None, 0)
            self.playing = None
            self.say(self.player, "Écouter", "Listen")
            self.reachable(self.player)

    # ------------------------------------------------------------------ projets

    def ask_file(self, dialog, title: str, **options) -> Path | None:
        folder = miku.output_dir()
        options = dict(defaultextension=".vsqx", filetypes=[(tr("Projet Vocaloid 3", "Vocaloid 3 project"), "*.vsqx")]) | options
        name = dialog(parent=self, title=title, initialdir=folder if folder.is_dir() else None, **options)
        return Path(name) if name else None

    def written(self) -> str:
        """La phrase écrite ; sinon, on le dit."""
        text = self.text.get("1.0", "end-1c").strip()
        if not text:
            self.show(tr("Écris d'abord une phrase.", "Write a sentence first."), ALERT)
        return text

    def open_project(self):
        path = None if self.job else self.ask_file(filedialog.askopenfilename, tr("Ouvrir une phrase", "Open a sentence"))
        if path:
            self.load_project(path)

    def load_project(self, path: Path):
        try:
            data, intact = miku.read_project(path)
        except miku.MikuError as e:
            self.show(str(e), ALERT)
            return
        self.text.delete("1.0", "end")
        self.text.insert("1.0", data["text"])
        forced = data.get("forced")
        self.forced = {str(w): x for w, x in forced if x in ("fr", "en")} if isinstance(forced, list) else {}
        if data.get("lang") in self.lang.buttons:
            self.lang.set(data["lang"])
        if "spoken" in data:
            self.melody.set("spoken" if data["spoken"] else "flat")
        for slider, name, factor in ((self.speed, "speed", 100), (self.pitch, "pitch", 1), (self.gap, "gap", 1)):
            if isinstance(data.get(name), (int, float)):
                slider.put(data[name] * factor)
        self.show(tr(f"« {path.stem} » est ouverte.", f"“{path.stem}” is open.") if intact else tr(
            "Le texte est repris, mais les notes de ce fichier ont changé depuis. Enregistre sous un autre nom pour les garder.",
            "The text is back, but the notes in this file have changed since. Save under another name to keep them."))
        self.refresh()

    def save_project(self):
        text = "" if self.job else self.written()
        path = text and self.ask_file(filedialog.asksaveasfilename, tr("Enregistrer la phrase", "Save the sentence"),
                                      initialfile=miku.file_stem(text, miku.output_dir()) + ".vsqx")
        if path:
            self.begin("save", "", path)

    def after_save(self, job, error):
        self.finish(tr(f"Enregistré : « {job[2].name} ».", f"Saved: “{job[2].name}”."), error)

    def add_to_project(self):
        path = not self.job and self.written() and self.ask_file(
            filedialog.askopenfilename, tr("Ajouter la phrase à ce projet", "Add the sentence to this project"))
        if path:
            self.begin("add", tr("Ajout de la phrase…", "Adding the sentence…"), path)

    def after_add(self, job, result):
        if isinstance(result, Exception):
            self.finish(error=result)
            return
        self.path = job[2]
        self.background("added", self.add_and_open, job[2], *result, job[1][2])

    def add_and_open(self, path: Path, notes, bpm: int, spoken: bool) -> str:
        self.voice.close()
        ready = not miku.missing()
        if ready:
            miku.close_running(self.tell)           # d'abord : Vocaloid peut encore enregistrer ce projet
        miku.add_to_project(path, notes, bpm, spoken)
        if ready:
            miku.open_in_editor(path, self.tell)
        return path.name

    def after_added(self, job, result):
        if isinstance(result, Exception):
            self.finish(error=result)
        else:
            self.finish(tr(f"Phrase ajoutée à « {result} ». L'ancienne version est à côté, en .bak.",
                           f"Sentence added to “{result}”. The previous version is next to it, as .bak."))

    # ------------------------------------------------------------------ mise à jour

    def offer(self, release: dict):
        self.release = release
        self.say(self.updater, f"Mettre à jour ({release['version']})", f"Update to {release['version']}")
        self.reachable(self.updater)
        self.updater.grid(row=0, column=1, sticky="n", padx=(12, 0))

    def update_app(self):
        if not update.FROZEN:
            os.startfile(update.PAGE)               # lancé depuis le code : à chacun de le mettre à jour
        elif not self.job:
            self.quiet()
            self.lock("update")
            self.show(tr("Téléchargement de la mise à jour…", "Downloading the update…"))
            self.background("update", update.download, self.release)

    def after_update(self, job, error):
        if error:
            self.finish(error=error)
            return
        self.remember()
        self.tidy()
        try:
            update.replace_and_restart()            # n'en revient que si l'échange a échoué
        except miku.MikuError as e:
            self.finish(error=e)

    @staticmethod
    def explain(error: Exception) -> str:
        if isinstance(error, miku.MikuError):
            return str(error)
        return tr("Erreur inattendue", "Unexpected error") + f" : {type(error).__name__}, {error}"

    # ------------------------------------------------------------------ le reste

    def show(self, message: str, color=QUIET):
        self.status.configure(text=message, text_color=color)

    def open_folder(self):
        folder = miku.output_dir()
        folder.mkdir(parents=True, exist_ok=True)
        os.startfile(folder)

    def about(self):
        for window in self.winfo_children():
            if isinstance(window, About):
                window.destroy()
        About(self)

    def report_callback_exception(self, kind, error, trace):
        self.show(self.explain(error), ALERT)

    def load(self) -> dict:
        try:
            saved = json.loads(SETTINGS.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        return saved if isinstance(saved, dict) else {}

    def remember(self):
        values = dict(interface=miku.ui_lang, lang=self.lang.value, melody=self.melody.value,
                      speed=self.speed.value, pitch=self.pitch.value, gap=self.gap.value)
        try:
            SETTINGS.parent.mkdir(parents=True, exist_ok=True)
            SETTINGS.write_text(json.dumps(values), encoding="utf-8")
        except OSError:
            pass                                    # tant pis pour les réglages

    def leave(self):
        """Fermeture. Si Vocaloid est en train de s'ouvrir, la fenêtre disparaît mais finit son travail."""
        self.remember()
        if self.job in ("create", "save", "export", "add", "update"):
            self.leaving = True
            self.withdraw()
        else:
            self.end()

    def tidy(self):
        self.quiet()
        for kind in ("vsqx", "wav", "raw.wav"):
            try:
                Path(tempfile.gettempdir(), "MikuSpeak", f"{os.getpid()}.{kind}").unlink(missing_ok=True)
            except OSError:
                pass

    def end(self):
        self.tidy()
        self.over = True
        self.destroy()                              # le Vocaloid invisible se ferme avec le programme


class About(ctk.CTkToplevel):
    def __init__(self, app: App):
        super().__init__(app, fg_color=CONSOLE)
        self.title(tr("À propos", "About"))
        self.resizable(False, False)
        self.transient(app)
        self.after(250, lambda: self.iconbitmap(str(HERE / "icon.ico")))        # customtkinter remet la sienne à 200 ms
        self.picture = tk.PhotoImage(file=str(HERE / "about.png"))
        tk.Label(self, image=self.picture, borderwidth=0, bg=self._apply_appearance_mode(CONSOLE)).grid(
            row=0, column=0, rowspan=2, padx=(28, 20), pady=(26, 0), sticky="n")

        def text(row, fr, en, font=app.small, color=INK, **grid):
            ctk.CTkLabel(self, text=tr(fr, en), font=font, text_color=color, justify="left", wraplength=360).grid(
                row=row, column=1, sticky="w", padx=(0, 28), **grid)

        text(0, f"MikuSpeak {VERSION}", f"MikuSpeak {VERSION}", ctk.CTkFont(app.strong.cget("family"), 20), pady=(24, 0))
        text(1, "Outil de fan, gratuit et non officiel. Il n'est lié ni à Crypton Future Media, qui édite Hatsune Miku, "
                "ni à Yamaha, qui édite VOCALOID.",
             "Free, unofficial fan-made tool. It is not affiliated with Crypton Future Media, publisher of Hatsune Miku, "
             "or Yamaha, publisher of VOCALOID.", pady=(4, 0))
        text(2, "La lecture des phrases vient d'eSpeak NG (licence GPLv3), l'habillage de la fenêtre de CustomTkinter "
                "(licence MIT). MikuSpeak est partagé avec son code, sous licence GPLv3.",
             "Sentences are read by eSpeak NG (GPLv3 licence); the window uses CustomTkinter (MIT licence). "
             "MikuSpeak is shared with its source code, under the GPLv3 licence.", color=QUIET, pady=(12, 0))
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.grid(row=3, column=1, sticky="ew", padx=(0, 28), pady=(16, 22))
        for i, (fr, en, target) in enumerate([("Code d'eSpeak NG", "eSpeak NG source", ESPEAK_URL),
                                              ("Licences", "Licences", HERE / "LICENCES.txt")]):
            ctk.CTkButton(row, text=tr(fr, en), width=0, height=28, corner_radius=4, font=app.small, fg_color=WELL,
                          text_color=INK, hover_color=CHOSEN, command=lambda t=target: os.startfile(t)).pack(
                side="left", padx=(0, 8))
        self.bind("<Escape>", lambda e: self.destroy())
        self.after(50, self.focus_set)


if __name__ == "__main__":
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MikuSpeak.App")    # icône dans la barre des tâches
    App().mainloop()
