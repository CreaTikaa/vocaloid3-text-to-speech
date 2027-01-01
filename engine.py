"""
MikuSpeak, le moteur : phrase en français, en anglais ou mélangée -> notes -> fichier .vsqx
pour Tiny VOCALOID3 avec Hatsune Miku V3 English.

eSpeak NG (dossier lib) lit la phrase en silence et donne chaque son, sa durée et sa
hauteur. Les tables ci-dessous traduisent ces sons vers ceux que Miku sait chanter.

Essai sans la fenêtre :  python engine.py auto "Bonjour, je m'appelle Miku. Nice to meet you!"
"""

from __future__ import annotations

import array
import ctypes
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import winreg
import xml.etree.ElementTree as ET
from ctypes import wintypes
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
ESPEAK = HERE / "lib" / "espeakng_loader"
WORDS = HERE / "lib" / "words"            # les mots les plus courants de chaque langue, avec leur fréquence

# --------------------------------------------------------------------------- réglages à la main

# Mots mal prononcés : écrire à droite comme on voudrait l'entendre.
RESPELL = {
    "en": {"miku": "meekoo", "hatsune": "hatsoonay"},
    "fr": {"miku": "mikou", "hatsune": "hatsouné"},
}

# Sons de Miku V3 English (manuel VOCALOID3, p. 114) :
#   voyelles   @ sun   V strut   e them   I kit   i: beef   { trap   O: taught   Q lot   U put
#              u: boot   @r maker   eI pay   aI buy   OI boy   @U oat   aU loud
#              I@ beer   e@ bear   U@ poor   O@ pour   Q@ star
#   consonnes  w j b d g dZ v D z Z m n N r l p t k tS f T s S h
#              bh dh gh ph th kh l0 = les mêmes en début de syllabe
# Une note = une seule voyelle, sinon Miku se tait. « | » sépare deux syllabes.
VOWELS_EN = {
    "ə": "@", "ɐ": "@", "ʌ": "V", "ɛ": "e", "ɪ": "I", "ᵻ": "I", "i": "i:", "iː": "i:",
    "æ": "{", "ɔː": "O:", "ɔ": "O:", "ɑː": "Q", "ʊ": "U", "uː": "u:", "u": "u:",
    "ɚ": "@r", "ɜː": "@r", "eɪ": "eI", "aɪ": "aI", "ɔɪ": "OI", "oʊ": "@U", "aʊ": "aU",
    "ɪɹ": "I@", "ɛɹ": "e@", "ʊɹ": "U@", "ɔːɹ": "O@", "oːɹ": "O@", "ɑːɹ": "Q@",
    "əl": "@ l", "n̩": "@ n", "iə": "i:|@", "aɪɚ": "aI|@r", "aɪə": "aI|@", "ɑ̃": "Q n",
}
VOWELS_FR = {
    # pas de eI ni de @U : ces sons glissent vers « i » et « ou », c'est l'accent anglais
    "a": "{", "e": "e", "ɛ": "e", "i": "i:", "o": "O:", "ɔ": "O:", "u": "u:", "y": "u:",
    "ø": "@", "œ": "@", "ə": "@", "ɑ̃": "V n", "ɛ̃": "{ n", "ɔ̃": "O: n", "œ̃": "V n",
    # mots anglais dans une phrase française (« coach », « Washington »)
    "əʊ": "@U", "ɒ": "Q", "eə": "e@", "ʊə": "U@", "iə": "I@",
}
CONSONANTS = {
    "b": "b", "d": "d", "ɡ": "g", "p": "p", "t": "t", "k": "k", "f": "f", "v": "v", "θ": "T",
    "ð": "D", "s": "s", "z": "z", "ʃ": "S", "ʒ": "Z", "h": "h", "x": "k", "m": "m", "n": "n",
    "ŋ": "N", "l": "l", "ɹ": "r", "r": "r", "ʁ": "r", "w": "w", "j": "j", "ɥ": "w",
    "tʃ": "tS", "dʒ": "dZ", "ɾ": "d", "ʔ": "t", "ɲ": "n j",
    "ɬ": "l", "ç": "S", "ɣ": "g",
}
# « mer », « jour » : voyelle + r en fin de syllabe -> une seule voyelle qui contient le r
R_VOWELS = {"{": "Q@", "e": "e@", "O:": "O@", "@U": "O@", "i:": "I@", "u:": "U@", "V": "@r", "@": "@r"}
# « trois », « pluie », « ils jouent » : ce son fait alors sa propre note (voir glide)
GLIDE_VOWELS = {"w": "u", "ɥ": "y", "j": "i"}
VOICES = {"en": b"en-us", "fr": b"fr"}
BASE_RATE = {"en": 140, "fr": 110}      # vitesse eSpeak (mots/minute) pour « 100 % »
SLOWEST_RATE = 80                       # eSpeak ne parle pas plus lentement : au-delà, on étire les notes
BASE_PITCH = 62                         # hauteur moyenne de Miku (62 = ré4) : plus haut, on comprend moins bien
MIN_NOTE_MS = 90                        # en dessous, la syllabe devient incompréhensible
LEAD_IN_MS = 500                        # Miku coupe la consonne si la phrase commence au tout début
WORD_GAP_MS = 130                       # espace entre les mots (réglable dans la fenêtre)
SMALLEST_GAP_MS = 20                    # sous 120 ms environ, Vocaloid relie les notes : mots serrés, sans vrai silence
QUESTION_RISE = 4                       # demi-tons : la dernière syllabe d'une question monte au-dessus de la précédente
STATEMENT_RISE = 1                      # demi-tons : pareil pour la fin d'une phrase affirmative
EXCLAIM_RANGE, EXCLAIM_LIFT = 1.6, 1    # « ! » : mélodie plus ample, et un peu plus haute
LIAISONS = {"t": "td", "n": "n"}        # « petit_ami » : ce son s'écrit à la fin du mot d'avant (pour le z : unlink)
REAL_Z = {"merguez"}                    # mots en -ez dont le z se prononce

# --------------------------------------------------------------------------- constantes VOCALOID3

SINGER_ID, SINGER_NAME, SINGER_BANK = "BMET9E56G4RPWMB3", "MIKU_V3_English", 1  # 1 = anglais
TICKS_PER_BEAT = 480
MAX_TICKS = 17 * 4 * TICKS_PER_BEAT     # Tiny VOCALOID3 : 17 mesures à 4 temps
MIN_BPM = 20
DATA_ID = "MIKUSPEAK"                   # notre bloc dans le fichier ; Vocaloid le garde quand il enregistre
REVERB_OFF = "AAAAAA=="                 # le bouton « Rev » du mixeur ; « AQAAAA== » = allumé, comme Vocaloid le fait d'office

MIKU_VOWELS = set("@ V e I i: { O: Q U u: @r eI aI OI @U aU I@ e@ U@ O@ Q@".split())
STRONG = {"p": "ph", "t": "th", "k": "kh", "b": "bh", "d": "dh", "g": "gh", "l": "l0"}
STRONG_FR = {"l", "g"}                  # en français, seules celles-ci aident à comprendre (mesuré)


_user32 = ctypes.WinDLL("user32")
_kernel32 = ctypes.WinDLL("kernel32")
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                 ctypes.POINTER(wintypes.DWORD)]
_user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]


# Langue des messages : celle de Windows. La fenêtre peut la changer (miku.ui_lang = "en").
ui_lang = "fr" if _kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x0C else "en"


def tr(fr: str, en: str) -> str:
    return fr if ui_lang == "fr" else en


class MikuError(Exception):
    """Problème à montrer tel quel à l'utilisateur."""


@dataclass
class Sound:
    symbols: str        # sons de Miku, ex. "Q N"
    vowel: bool
    start: float        # ms
    end: float
    word: int           # position dans la phrase
    lang: str = "fr"
    heard: float = 0    # ms : milieu du son dans la lecture d'eSpeak, pour y mesurer la hauteur


@dataclass
class Syllable:
    phonemes: str
    lyric: str
    start: float        # ms : début de la voyelle (Miku place la consonne juste avant)
    end: float
    pitch: float        # demi-tons par rapport à la moyenne
    last: bool = False  # suivie d'une pause
    spaced: bool = False    # commence un mot, après un autre
    mark: str = ""      # « ? », « ! » ou « . » si son groupe de mots finit une phrase
    lang: str = "fr"


@dataclass
class Note:
    tick: int
    length: int
    pitch: int
    lyric: str
    phonemes: str
    velocity: int = 64      # plus bas = consonne plus longue
    accent: int = 50        # force de l'attaque, de 0 à 100
    lang: str = "fr"


# --------------------------------------------------------------------------- eSpeak NG

class _EventId(ctypes.Union):
    _fields_ = [("number", ctypes.c_int), ("string", ctypes.c_char * 8)]


class _Event(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("uid", ctypes.c_uint), ("text_position", ctypes.c_int),
                ("length", ctypes.c_int), ("audio_position", ctypes.c_int),
                ("sample", ctypes.c_int), ("user_data", ctypes.c_void_p), ("id", _EventId)]


_CALLBACK = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_short), ctypes.c_int,
                             ctypes.POINTER(_Event))
_WORD, _PHONEME = 1, 7


class Reader:
    """Lit un texte sans rien jouer. Renvoie les événements (son ou mot) et le signal audio."""

    def __init__(self):
        try:
            self.lib = ctypes.CDLL(str(ESPEAK / "espeak-ng.dll"))
            os.chdir(ESPEAK)                        # chemin relatif : eSpeak se perd si le dossier a un accent
        except OSError as e:
            raise MikuError(tr(f"eSpeak NG est introuvable dans le dossier « lib » ({e}).",
                               f"eSpeak NG is missing from the “lib” folder ({e})."))
        # 2 = pas de son sur les haut-parleurs ; 3 = événements par son, en alphabet phonétique ;
        # 0x8000 = en cas de problème, renvoyer une erreur au lieu de fermer le programme
        self.sample_rate = self.lib.espeak_Initialize(2, 0, b"espeak-ng-data", 0x8003)
        if self.sample_rate <= 0:
            raise MikuError(tr("eSpeak NG n'a pas pu démarrer (dossier « lib » incomplet ?).",
                               "eSpeak NG could not start (is the “lib” folder complete?)."))
        self.events, self.audio = [], array.array("h")
        self._callback = _CALLBACK(self._receive)   # à garder en vie tant que eSpeak s'en sert
        self.lib.espeak_SetSynthCallback(self._callback)

    def _receive(self, wav, count, events):
        if wav and count > 0:
            self.audio.frombytes(ctypes.string_at(wav, count * 2))
        i = 0
        while events[i].type:
            e = events[i]
            if e.type == _PHONEME:
                self.events.append((e.audio_position, e.id.string.decode("utf-8", "replace")))
            elif e.type == _WORD:
                self.events.append((e.audio_position, e.text_position - 1))
            i += 1
        return 0

    def read(self, text: str, lang: str, rate: int):
        self.events, self.audio = [], array.array("h")
        os.chdir(ESPEAK)                            # il relit ses dictionnaires à chaque changement de langue
        self.lib.espeak_SetVoiceByName(VOICES[lang])
        self.lib.espeak_SetParameter(1, max(80, min(400, round(rate))), 0)
        data = text.encode("utf-8")
        self.lib.espeak_Synth(data, len(data) + 1, 0, 1, 0, 1, None, None)
        self.lib.espeak_Synchronize()
        return self.events, self.audio


_reader: Reader | None = None


def reader() -> Reader:
    global _reader
    if _reader is None:
        _reader = Reader()
    return _reader


# --------------------------------------------------------------------------- phrase -> syllabes

ENDINGS = "com|fr|net|org|io|tv|gg|be|ch|ca|eu|co|uk|app|dev|pdf|txt|exe|zip|mp3|mp4|png|jpg|html|js|py"
ABBREVIATIONS = {"mr", "mrs", "ms", "dr", "st", "vs", "etc", "ex", "cf", "env", "av", "bd", "jr", "sr", "no", "tel", "tél"}


def clean_text(text: str) -> str:
    """Sans emoji ni caractère invisible. Un retour à la ligne sans ponctuation compte comme une petite pause."""
    text = unicodedata.normalize("NFC", text)       # « é » en un seul caractère, même copié d'un PDF ou d'un Mac
    text = re.sub("[\x00-\x09\x0b-\x1f\x7f-\x9f\u200b-\u200f\u2600-\u27bf\u2b00-\u2bff\ud800-\udfff\ufe0f\ufffe\uffff"
                  "\U0001f000-\U0010ffff]", " ", text).strip()
    text = re.sub(r"([^\s.,;:!?…])\s*\n\s*", r"\1, ", text)
    text = re.sub(r"(?<=[^\W\d_])([,;!?…]+)(?=[^\W_])|(?<=\d)([;!?…]+)(?=[^\W_])", r"\1\2 ", text)     # « salut,ça va?oui »
    text = re.sub(rf"([^\W\d_]{{2}}\.)(?=[^\W\d_]{{2}})(?!(?:{ENDINGS})\b)", r"\1 ", text)           # « ok.on y va »
    return re.sub(r"\s+", " ", text)


PUNCTUATION = ".,;:!?…«»“”\"()[]"


def bare(word: str) -> str:
    """« Stream, » -> « stream » : la forme sous laquelle on reconnaît un mot."""
    return word.strip(PUNCTUATION).lower().replace("’", "'")


@lru_cache(maxsize=None)
def frequencies(lang: str) -> dict[str, float]:
    pairs = [line.rsplit(" ", 1) for line in (WORDS / f"{lang}.txt").read_text("utf-8").splitlines()]
    total = sum(int(n) for _, n in pairs)
    return {word: math.log(int(n) / total) for word, n in pairs}


def word_score(word: str, lang: str) -> float:
    """Plus c'est haut, plus ce mot est courant dans cette langue."""
    known, unknown = frequencies(lang), -17.0
    score = known.get(word)
    if score is None:                               # « c'est », « it's », « week-end » : morceau par morceau
        pieces = re.findall(r"[^\W\d_]+", word)
        score = sum(known.get(x, unknown) for x in pieces) / len(pieces) if pieces else 0
    return score + (3 if lang == "fr" and re.search("[àâçèéêëîïôùûœ]", word) else 0)


def languages(words: list[str], lang: str, forced: dict[str, str]) -> list[str]:
    """La langue de chaque mot. « auto » : la suite la plus probable, changer de langue ayant un coût ;
    « restaurant » ou « a » suivent donc leurs voisins. « forced » : les mots corrigés à la main."""
    if lang != "auto":
        return [forced.get(bare(w), lang) for w in words]
    best, cost = {x: (0.1 if x == ui_lang else 0, "") for x in "fr en".split()}, 0.0
    for word in words:
        key, new = bare(word), {}
        for x in best:
            score, path = max((best[y][0] - (cost if y != x else 0), best[y][1]) for y in best)
            bonus = 1000 if forced.get(key) == x else 0
            new[x] = score + word_score(key, x) + bonus, path + x[0]
        best, cost = new, 2.5 if word[-1] in PUNCTUATION else 4.0       # on change plus volontiers après une virgule
    return [{"f": "fr", "e": "en"}[x] for x in max(best.values())[1]]


def expand(text: str, lang: str) -> str:
    """Écrit en toutes lettres ce qu'eSpeak lit mal en français : « 15h30 », « M. Martin », « n° 3 », « 2e », « PME »."""
    if lang != "fr":
        return text

    def hour(m):
        n, minutes = int(m.group(1)), m.group(2) or ""
        name = {0: "zéro heure", 1: "une heure", 21: "vingt et une heures"}.get(n, f"{n} heures")
        return name if minutes in ("", "00") else f"{name} {minutes}"

    text = re.sub(r"\b(\d{1,2}) ?[hH](?: ?(\d\d))?\b", hour, text)
    text = re.sub(r"\bM(?:\. ?| )(?=[A-ZÀ-Ý][a-zà-ÿ])", "monsieur ", text)
    text = re.sub(r"\b[nN]° ?(?=\d)", "numéro ", text)
    text = re.sub(r"\b(\d+)e\b", r"\1ème", text)
    return re.sub(r"\b[B-DF-HJ-NP-TV-XZ]{2,4}E\b", lambda m: " ".join(m.group(0)), text)


def respell(text: str, lang: str) -> tuple[str, dict]:
    """Applique RESPELL ; renvoie aussi de quoi retrouver le mot d'origine."""
    original = {}

    def swap(m):
        new = RESPELL[lang].get(m.group(0).lower())
        if new:
            original[new] = m.group(0)
        return new or m.group(0)

    return re.sub(r"\w+", swap, text), original


def convert(token: str, lang: str) -> tuple[str, bool] | None:
    """Son eSpeak -> (sons de Miku, est-ce une voyelle ?). None si inconnu."""
    token = token.rstrip("-")
    if lang == "fr" and token in VOWELS_FR:
        return VOWELS_FR[token], True
    if token in VOWELS_EN:
        return VOWELS_EN[token], True
    if token in CONSONANTS:
        return CONSONANTS[token], False
    if token in VOWELS_FR:                          # « atelier » dans une phrase anglaise
        return VOWELS_FR[token], True
    return None


def glide(token: str, following: str, same_word: bool, short: bool, current: list[Sound], word: int) -> str:
    """En français, u/ou/i se colle à la voyelle suivante (« je suis ») ou fait sa propre note (« trois »)."""
    after, before = convert(following, "fr") if following else None, current[-1] if current else None
    vowel_next = bool(after and after[1])
    if token in ("y", "u", "i") and vowel_next and (short or (
            token == "y" and following == "i" and same_word and not (before and before.symbols == "r"))):
        token = {"y": "ɥ", "u": "w", "i": "j"}[token]
    if token in GLIDE_VOWELS:
        cluster = (token != "j" and len(current) > 1 and before.symbols in ("r", "l")       # « trois », « pluie »
                   and not current[-2].vowel and current[-2].word == word)
        alone = (not (before and before.vowel) and not (vowel_next and same_word)           # « ils jouent »
                 and not (token == "j" and before and before.symbols == "n"))
        if cluster or alone:
            return GLIDE_VOWELS[token]
    return token


def to_phrases(events, end_ms: float, lang: str, short_ms: float) -> list[list[Sound]]:
    """Événements eSpeak -> groupes de sons séparés par les pauses. Un son inconnu est ignoré."""
    tokens, word = [], 0
    for t, e in events:
        if isinstance(e, int):
            word = e
        elif not re.fullmatch(r"\(.*\)", e):        # « (en) », « (fr) » : changement de langue
            tokens.append((t, re.sub("[ˈˌ]", "", e), word))

    phrases, current = [], []
    for i, (t, token, word) in enumerate(tokens):
        end, following, next_word = tokens[i + 1] if i + 1 < len(tokens) else (end_ms, "", word)
        if not token:
            if current:
                phrases.append(current)
            current = []
            continue
        if lang == "fr":
            token = glide(token, following, next_word == word, end - t < short_ms, current, word)
        found = convert(token, lang)
        if not found:
            continue
        symbols, vowel = found
        parts = symbols.split("|")
        step = (end - t) / len(parts)
        for k, part in enumerate(parts):
            current.append(Sound(part, vowel, t + k * step, t + (k + 1) * step, word))
    if current:
        phrases.append(current)
    return phrases


def onset_size(consonants: list[str]) -> int:
    """Combien de consonnes, en partant de la fin, peuvent commencer la syllabe suivante."""
    if not consonants or consonants[-1] == "N":     # « ng » finit toujours une syllabe
        return 0
    n, last = 1, consonants[-1]
    if len(consonants) > 1:
        before = consonants[-2]
        if ((last == "l" and before in {"p", "b", "k", "g", "f", "v"})
                or (last == "r" and before in {"p", "b", "t", "d", "k", "g", "f", "v", "T", "S"})
                or (last in {"w", "j"} and before not in {"w", "j", "r", "N"})):
            n = 2
    if len(consonants) > n and consonants[-n - 1] == "s" and consonants[-n] in {"p", "t", "k", "m", "n", "l", "f"}:
        n += 1
    return n




def whole_word(text: str, position: int) -> tuple[int, str]:
    """Le mot écrit autour d'une position (« c'est », « vingt-trois »), et où il commence."""
    start = text.rfind(" ", 0, position + 1) + 1
    word = text[start:].split(" ", 1)[0]
    if not re.search(r"\w", word) and " " in text[start:]:      # « Paris - Lyon » : le tiret désigne le mot suivant
        start += len(word) + 1
        word = text[start:].split(" ", 1)[0]
    return start, word.strip(PUNCTUATION)


def next_word_size(between: list[Sound], word: int, text: str, lang: str) -> int:
    """Quand les mots sont séparés : combien de ces consonnes se disent avec le mot suivant."""
    start = whole_word(text, word)[0]
    own = sum(whole_word(text, s.word)[0] == start for s in between)
    if lang == "fr" and len(between) > own and all(s.symbols in ("j", "w") for s in between[len(between) - own:]):
        linking = between[-own - 1]                 # « petit | tami », mais « plage | en »
        letter = whole_word(text, linking.word)[1][-1:].lower()
        if letter and (letter in LIAISONS.get(linking.symbols, "") or linking.symbols in LIAISONS and letter.isdigit()):
            own += 1
    return min(own, 3)


def pitch_at(audio, sample_rate: int, ms: float) -> float | None:
    """Hauteur de la voix (Hz) autour d'un instant, par autocorrélation."""
    step, half = 4, sample_rate * 32 // 1000
    middle = int(ms / 1000 * sample_rate)
    piece = audio[max(0, middle - half):middle + half]
    x = [sum(piece[i:i + step]) / step for i in range(0, len(piece) - step, step)]
    if len(x) < 200 or max(map(abs, x)) < 200:
        return None
    rate = sample_rate / step
    low, high = int(rate / 160), int(rate / 60)     # la voix d'eSpeak reste entre 60 et 160 Hz
    score = [sum(a * b for a, b in zip(x, x[lag:])) for lag in range(high + 2)]
    best = max(range(low, high + 1), key=score.__getitem__)
    a, b, c = score[best - 1], score[best], score[best + 1]
    shift = 0.5 * (a - c) / (a - 2 * b + c) if a - 2 * b + c else 0
    return rate / (best + shift)


def full_stops(text: str) -> str:
    """« ok. on y va » : eSpeak ne s'arrête au point que devant une majuscule. Même longueur : les positions restent."""
    def capital(m):
        big = m[3].upper()
        return m[0] if m[1].lower() in ABBREVIATIONS or len(big) != 1 else m[1] + m[2] + big

    return re.sub(r"(?<![^\s\W])(?<![.'’-])\b([^\W\d_]{2,}|\d+)(\.[)\"»”]* [(\"«“]*)([^\W\d_])", capital, text)


def silent_z(word: str) -> bool:
    """« après », « deux », « chez », « 3 » : leur z n'existe qu'en liaison. Pas « gaz », ni « treize »."""
    word = word.lower()
    if number := re.search(r"\d+$", word):
        last = int(number[0][-2:])
        return last % 10 != 6 and last not in (10, 70, 90) and last not in {*range(11, 17), *range(71, 77), *range(91, 97)}
    if re.search(r"\b[ds]ix$", word):                # « diz | ans » : sans z, on entendrait « di ans »
        return False
    return word.endswith(("s", "x", "ez")) and word not in REAL_Z


def unlink(text: str, phrases: list[list[Sound]]) -> None:
    """Pas de liaison en z : « après | un », et non « après | zun »."""
    for sounds in phrases:
        for before, after in list(zip(sounds, sounds[1:])):
            if before.symbols == "z":
                start, word = whole_word(text, before.word)
                if start != whole_word(text, after.word)[0] and silent_z(word):
                    sounds.remove(before)


def ending(text: str, start: int, stop: int) -> str:
    """Ce qui finit la phrase entre le dernier mot d'un groupe et le groupe suivant. Vide après une virgule."""
    found = re.search(r"[?!]+", text[start:stop])
    if found:
        return "?" if "?" in found[0] else "!"
    return "." if stop == len(text) or re.search(r"(?<!\.)\.[)\"»” ]*[(\"«“ ]*$", text[start:stop]) else ""


def listen(spoken: str, lang: str, speed: float) -> tuple[list[list[Sound]], array.array]:
    """Toute la phrase lue par une des deux voix : groupes de sons, et signal audio."""
    wanted = BASE_RATE[lang] * speed
    pace = max(SLOWEST_RATE, wanted)
    written = full_stops(spoken)
    if lang == "fr":
        written = re.sub(r"(?<=\w\w-)y\b", "i", written)       # « vas-y » : eSpeak lit « vas i grec »
    events, audio = reader().read(written, lang, pace)
    phrases = to_phrases(events, len(audio) / reader().sample_rate * 1000, lang, 80 * BASE_RATE[lang] / pace)
    if lang == "fr":
        unlink(spoken, phrases)
    for sound in (s for sounds in phrases for s in sounds):
        sound.lang, sound.heard = lang, (sound.start + sound.end) / 2
        sound.start, sound.end = sound.start * pace / wanted, sound.end * pace / wanted
    return phrases, audio


def blend(spoken: str, runs: list[tuple[int, int, str]], readings: dict) -> list[list[Sound]]:
    """Phrase mélangée : chaque voix a lu la phrase entière, on garde de chacune les mots de sa langue.
    Aucun morceau ne sonne donc comme une fin de phrase."""
    phrases, current, now = [], [], None
    for begin, end, lang in runs:
        flat = [(i, s) for i, sounds in enumerate(readings[lang][0]) for s in sounds]
        group, shift = None, 0.0
        for n, (i, sound) in enumerate(flat):
            if not begin <= whole_word(spoken, sound.word)[0] < end:
                continue
            if group is None:                       # le début du morceau : la pause qui le précède compte aussi
                pause = sound.start - flat[n - 1][1].end if n else 0
                shift = now + max(0, pause) - sound.start if now is not None else 0
                group = flat[n - 1][0] if n else i
            if i != group and current:
                phrases.append(current)
                current = []
            group = i
            sound.start, sound.end = sound.start + shift, sound.end + shift
            now = sound.end
            current.append(sound)
    return phrases + [current] if current else phrases


def to_syllables(text: str, lang: str, speed: float = 1.0, apart: bool = True,
                 forced: dict[str, str] | None = None) -> list[Syllable]:
    """« apart » : les mots seront séparés, chacun garde donc ses consonnes (« plage | en », pas « pla-jen »)."""
    words = clean_text(text).split(" ")
    pieces, original = [], {}
    for word, x in zip(words, languages(words, lang, forced or {})):
        if pieces and pieces[-1][0] == x:
            pieces[-1][1].append(word)
        else:
            pieces.append((x, [word]))
    spoken, runs = "", []
    for x, group in pieces:
        piece, swapped = respell(expand(" ".join(group), x), x)
        original.update(swapped)
        start = len(spoken) + 1 if spoken else 0
        spoken = f"{spoken} {piece}" if spoken else piece
        runs.append((start, len(spoken), x))
    readings = {x: listen(spoken, x, speed) for x in {x for _, _, x in runs}}
    phrases = blend(spoken, runs, readings) if len(runs) > 1 else readings[runs[0][2]][0]
    rate = reader().sample_rate

    result, seen = [], set()
    starts = sorted({whole_word(spoken, s.word)[0] for sounds in phrases for s in sounds if s.vowel}
                    | {start for start, _, _ in runs})
    for i, sounds in enumerate(phrases):
        mark = ending(spoken, whole_word(spoken, sounds[-1].word)[0],
                      whole_word(spoken, phrases[i + 1][0].word)[0] if i + 1 < len(phrases) else len(spoken))
        sounds = [s for before, s in zip([None, *sounds], sounds) if not (      # « vingt-trois » : un seul t
            before and not s.vowel and before.symbols == s.symbols
            and not (apart and whole_word(spoken, before.word)[0] != whole_word(spoken, s.word)[0]))]
        vowels = [i for i, s in enumerate(sounds) if s.vowel]
        if not vowels:
            continue
        cuts = [max(0, vowels[0] - 3)]
        for a, b in zip(vowels, vowels[1:]):
            between, word = sounds[a + 1:b], sounds[b].word
            if apart and whole_word(spoken, sounds[a].word)[0] != whole_word(spoken, word)[0]:
                cuts.append(b - next_word_size(between, word, spoken, sounds[a].lang))
                continue
            own = sum(s.word == word for s in between) if sounds[a].word != word else 0     # le « r » de « le roi »
            cuts.append(b - max(min(own, 3), onset_size([s.symbols.split()[0] for s in between])))
        cuts.append(len(sounds))
        for n, v in enumerate(vowels):
            onset = [x for s in sounds[cuts[n]:v] for x in s.symbols.split()]
            coda = [x for s in sounds[v + 1:cuts[n + 1]] for x in s.symbols.split()]
            symbols, x = sounds[v].symbols, sounds[v].lang
            if onset and (x == "en" or onset[0] in STRONG_FR):
                onset[0] = STRONG.get(onset[0], onset[0])
            if coda and coda[0] == "r" and symbols in R_VOWELS.values():
                coda = coda[1:]                     # « her | uncle » : le r est déjà dans la voyelle
            elif coda and coda[0] == "r" and symbols in R_VOWELS:
                symbols, coda = R_VOWELS[symbols], coda[1:]
            start = whole_word(spoken, sounds[v].word)[0]
            until = next((s for s in starts if s > start), len(spoken))     # eSpeak lit « in the » comme un seul mot
            words = (w.strip(PUNCTUATION) for w in spoken[start:until].split())
            word = " ".join(w for w in words if w.strip("-–—"))
            for new, old in original.items():
                word = word.replace(new, old)
            lyric = "-" if start in seen or not word else word
            seen.add(start)
            last = n + 1 == len(vowels)
            spaced = bool(result) and (n == 0 or whole_word(spoken, sounds[vowels[n - 1]].word)[0] != start)
            result.append(Syllable(
                " ".join([*onset, symbols, *coda[:5]]), lyric[:32], sounds[v].start,
                sounds[-1].end if last else sounds[vowels[n + 1]].start,
                pitch_at(readings[x][1], rate, sounds[v].heard) or 0, last, spaced, mark, x))
    if not result:
        raise MikuError(tr("Je n'ai trouvé aucune syllabe à chanter dans ce texte.",
                           "There is no syllable to sing in this text."))

    known = sorted(s.pitch for s in result if s.pitch)
    middle = known[len(known) // 2] if known else 0
    for s in result:
        s.pitch = 12 * math.log2(s.pitch / middle) if s.pitch else 0
    return result


# --------------------------------------------------------------------------- syllabes -> notes

def too_long() -> MikuError:
    return MikuError(tr("Texte trop long : Tiny VOCALOID3 s'arrête à 17 mesures. Coupe-le en plusieurs phrases.",
                        "Text too long: Tiny VOCALOID3 stops at 17 measures. Split it into several sentences."))


def punctuate(syllables: list[Syllable]) -> list[float]:
    """La mélodie, avec la fin des phrases qui monte et l'élan des exclamations."""
    pitches = []
    for before, s in zip([None, *syllables], syllables):
        pitch = s.pitch
        if s.mark == "!":
            pitch = pitch * EXCLAIM_RANGE + EXCLAIM_LIFT
        elif s.mark == "?" and s.last:
            alone = before is None or before.last       # « Quoi ? » : rien avant lui dans son groupe
            pitch = max(0, 0 if alone else before.pitch) + QUESTION_RISE
        elif s.mark == "." and s.last and before and not (before.last and before.mark):     # « Oui. » : une seule syllabe
            pitch = round(pitches[-1]) + STATEMENT_RISE
        pitches.append(max(-12.0, min(12.0, pitch)))
    return pitches


def spoken_notes(syllables: list[Syllable], pitch: int, gap: float = 0) -> tuple[list[Note], int]:
    """Rythme et intonation d'une phrase parlée."""
    delay, spans = LEAD_IN_MS - syllables[0].start, []
    for before, s in zip([None, *syllables], syllables):
        if s.spaced:                                # une pause de la phrase compte déjà comme espace
            delay += max(0, gap - (s.start - before.end))
        length = max(s.end - s.start, MIN_NOTE_MS)
        spans.append((s.start + delay, length))
        delay += length - (s.end - s.start)
    total = (spans[-1][0] + spans[-1][1]) / 1000
    bpm = min(120, int(MAX_TICKS / TICKS_PER_BEAT * 60 / total))
    if bpm < MIN_BPM:
        raise too_long()
    per_ms = bpm * TICKS_PER_BEAT / 60000
    notes = []
    for s, height, (start, length) in zip(syllables, punctuate(syllables), spans):
        first, last = round(start * per_ms), round((start + length) * per_ms)
        notes.append(Note(first, last - first, pitch + round(height), s.lyric, s.phonemes,
                          accent=100 if s.mark == "!" else 50, lang=s.lang))
    return notes, bpm


def flat_notes(syllables: list[Syllable], pitch: int, speed: float = 1.0, gap: float = 0) -> tuple[list[Note], int]:
    """Une croche par syllabe, toutes à la même hauteur : la mélodie reste à dessiner."""
    unit, bpm = TICKS_PER_BEAT // 2, 30000 / (250 + gap / 2) * speed    # un peu plus lent si les mots sont espacés
    while True:
        notes, tick = [], 8 * unit                  # la première syllabe tombe sur une mesure
        for s in syllables:
            if s.spaced and notes[-1].tick + unit == tick:      # le mot d'avant finit plus tôt, la grille ne bouge pas
                notes[-1].length -= min(unit // 2, round(gap * bpm * TICKS_PER_BEAT / 60000))
            notes.append(Note(tick, unit, pitch, s.lyric, s.phonemes, accent=100 if s.mark == "!" else 50, lang=s.lang))
            tick += unit
            if s.last:                              # silence, puis reprise sur un temps
                tick = math.ceil((tick + unit) / (2 * unit)) * 2 * unit
        if notes[-1].tick + unit <= MAX_TICKS:
            return notes, max(MIN_BPM, round(bpm))
        unit, bpm = unit // 2, bpm / 2              # trop long : notes et tempo deux fois plus petits
        if bpm < MIN_BPM:
            raise too_long()


@lru_cache(maxsize=16)              # eSpeak varie un peu à chaque lecture : le fichier créé est celui de l'aperçu
def make_notes(text: str, lang: str, spoken: bool = True, speed: float = 1.0,
               pitch: int = 0, gap: float = WORD_GAP_MS,
               forced: tuple[tuple[str, str], ...] = ()) -> tuple[list[Note], int]:
    """La phrase -> (notes, tempo). lang : « fr », « en » ou « auto ». forced : (("stream", "en"), …)."""
    if not re.search(r"\w", text):
        raise MikuError(tr("Écris d'abord une phrase.", "Write a sentence first."))
    if len(text) > 6000:
        raise too_long()
    center = BASE_PITCH + pitch
    if spoken:
        return spoken_notes(to_syllables(text, lang, speed, gap > 0, dict(forced)), center, gap)
    return flat_notes(to_syllables(text, lang, apart=gap > 0, forced=dict(forced)), center, speed, gap)


# --------------------------------------------------------------------------- fichier .vsqx

def cdata(s: str) -> str:
    return "<![CDATA[" + s.replace("]]>", "]] ") + "]]>"


def attributes(**values) -> str:
    return "".join(f'<attr id="{k}">{v}</attr>' for k, v in values.items())


STYLE = dict(accent=50, bendDep=0, bendLen=0, decay=50, fallPort=0, opening=127, risePort=0)
UNIT = ("<inGain>0</inGain><sendLevel>-898</sendLevel><sendEnable>0</sendEnable><mute>0</mute>"
        "<solo>0</solo><pan>64</pan><vol>0</vol>")
NAMESPACE = "http://www.yamaha.co.jp/vocaloid/schema/vsq3/"


def notes_xml(notes: list[Note]) -> str:
    # lock="1" : l'éditeur garde nos sons au lieu de recalculer la prononciation
    return "".join(
        f"<note><posTick>{n.tick}</posTick><durTick>{n.length}</durTick><noteNum>{n.pitch}</noteNum>"
        f"<velocity>{n.velocity}</velocity><lyric>{cdata(n.lyric)}</lyric>"
        f'<phnms lock="1">{cdata(n.phonemes)}</phnms>'
        f"<noteStyle>{attributes(**{**STYLE, 'accent': n.accent}, vibLen=0, vibType=0)}</noteStyle></note>\n" for n in notes)


def part_xml(notes: list[Note], start: int, length: int, bank: int = SINGER_BANK, program: int = 0) -> str:
    return f"""<musicalPart><posTick>{start}</posTick><playTime>{length}</playTime>
<partName>{cdata("Phrase")}</partName><comment>{cdata("")}</comment>
<stylePlugin><stylePluginID>{cdata("ACA9C502-A04B-42b5-B2EB-5CEA36D16FCE")}</stylePluginID>
<stylePluginName>{cdata("VOCALOID2 Compatible Style")}</stylePluginName><version>{cdata("3.0.0.1")}</version></stylePlugin>
<partStyle>{attributes(**STYLE)}</partStyle>
<singer><posTick>0</posTick><vBS>{bank}</vBS><vPC>{program}</vPC></singer>
{notes_xml(notes)}</musicalPart>"""


def track_xml(number: int, part: str) -> str:
    return (f"<vsTrack><vsTrackNo>{number}</vsTrackNo><trackName>{cdata('Miku')}</trackName>"
            f"<comment>{cdata('')}</comment>\n{part}</vsTrack>")


def build_vsqx(notes: list[Note], bpm: int, title: str, data: str = "") -> str:
    """Le même format que celui enregistré par VOCALOID3 (vsq3.xsd). « data » : de quoi rouvrir la phrase ici."""
    ours = f"\n<aux><auxID>{cdata(DATA_ID)}</auxID><content>{cdata(data)}</content></aux>" if data else ""
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<vsq3 xmlns="{NAMESPACE}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:schemaLocation="{NAMESPACE} vsq3.xsd">
<vender>{cdata("Yamaha corporation")}</vender><version>{cdata("3.0.0.11")}</version>
<vVoiceTable><vVoice><vBS>{SINGER_BANK}</vBS><vPC>0</vPC><compID>{cdata(SINGER_ID)}</compID>
<vVoiceName>{cdata(SINGER_NAME)}</vVoiceName>
<vVoiceParam><bre>0</bre><bri>0</bri><cle>0</cle><gen>0</gen><ope>0</ope></vVoiceParam></vVoice></vVoiceTable>
<mixer><masterUnit><outDev>0</outDev><retLevel>0</retLevel><vol>0</vol></masterUnit>
<vsUnit><vsTrackNo>0</vsTrackNo>{UNIT}</vsUnit><seUnit>{UNIT}</seUnit>
<karaokeUnit><inGain>0</inGain><mute>0</mute><solo>0</solo><vol>0</vol></karaokeUnit></mixer>
<masterTrack><seqName>{cdata(title[:200])}</seqName><comment>{cdata("MikuSpeak")}</comment>
<resolution>{TICKS_PER_BEAT}</resolution><preMeasure>1</preMeasure>
<timeSig><posMes>0</posMes><nume>4</nume><denomi>4</denomi></timeSig>
<tempo><posTick>0</posTick><bpm>{bpm * 100}</bpm></tempo></masterTrack>
{track_xml(0, part_xml(notes, 4 * TICKS_PER_BEAT, MAX_TICKS))}<seTrack/><karaokeTrack/>
<aux><auxID>{cdata("AUX_TINY_SPECIAL_INFO")}</auxID><content>{cdata(REVERB_OFF)}</content></aux>{ours}</vsq3>
"""


def fingerprint(notes) -> str:
    """Pour savoir si les notes ont changé depuis. notes : (début, durée, hauteur, sons), …"""
    return hashlib.sha256(repr([(int(a), int(b), int(c), d) for a, b, c, d in notes]).encode()).hexdigest()[:16]


def file_stem(text: str, folder: Path | None = None) -> str:
    """« Bonjour, ça va ? » -> « Bonjour, ça va », puis « Bonjour, ça va (2) » s'il est déjà dans ce dossier."""
    stem = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", clean_text(text)).split())
    if len(stem) > 60:
        stem = stem[:60].rsplit(" ", 1)[0]
    stem = stem.strip(" .") or "phrase"
    if re.match(r"(?i)(con|prn|aux|nul|com\d|lpt\d)\s*(\.|$)", stem):     # noms interdits par Windows 10
        stem = "_" + stem
    candidate, n = stem, 2
    while folder and (folder / f"{candidate}.vsqx").exists():
        candidate, n = f"{stem} ({n})", n + 1
    return candidate


def output_dir() -> Path:
    """Le dossier « Phrases » à côté de l'application s'il existe, sinon Documents\\MikuSpeak."""
    beside = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent / "Phrases"
    if beside.is_dir():
        return beside
    documents = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, documents)     # suit « Documents » jusque dans OneDrive
    return Path(documents.value or Path.home()) / "MikuSpeak"


def write_project(path: Path, *settings) -> tuple[list[Note], int]:
    """Enregistre la phrase. Les réglages sont ceux de make_notes, dans le même ordre."""
    notes, bpm = make_notes(*settings)
    names = ("text", "lang", "spoken", "speed", "pitch", "gap", "forced")
    data = json.dumps(dict(zip(names, settings), notes=fingerprint((n.tick, n.length, n.pitch, n.phonemes) for n in notes)))
    data = data.replace("<", "\\u003c").replace(">", "\\u003e")
    path.write_text(build_vsqx(notes, bpm, clean_text(settings[0]), data), encoding="utf-8", newline="\n")
    return notes, bpm


def create(*settings) -> tuple[Path, list[Note], int]:
    """Crée le fichier .vsqx de la phrase, dans le dossier des phrases."""
    make_notes(*settings)                           # une erreur éventuelle, avant de créer le dossier
    folder = output_dir()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{file_stem(settings[0], folder)}.vsqx"
    return path, *write_project(path, *settings)


# --------------------------------------------------------------------------- projets existants

def read_vsqx(path: Path) -> tuple[str, ET.Element]:
    """Le fichier, tel quel et analysé."""
    try:
        raw = path.read_bytes()
        root = ET.fromstring(raw)
        if root.tag == f"{{{NAMESPACE}}}vsq3":
            return raw.decode("utf-8"), root
    except OSError as e:
        raise MikuError(tr(f"Impossible de lire « {path.name} » ({e.strerror}).",
                           f"Cannot read “{path.name}” ({e.strerror}).")) from e
    except (ValueError, ET.ParseError):
        pass
    raise MikuError(tr(f"« {path.name} » n'est pas un projet VOCALOID3 (.vsqx).",
                       f"“{path.name}” is not a VOCALOID3 project (.vsqx)."))


def number(element: ET.Element, name: str) -> int:
    return int(element.findtext(f"{{{NAMESPACE}}}{name}", "0"))


def children(element: ET.Element, path: str) -> list[ET.Element]:
    return element.findall("/".join(f"{{{NAMESPACE}}}{name}" for name in path.split("/")))


def read_project(path: Path) -> tuple[dict, bool]:
    """Les réglages d'une phrase enregistrée ici, et si ses notes sont restées les mêmes."""
    _, root = read_vsqx(path)
    for aux in children(root, "aux"):
        if aux.findtext(f"{{{NAMESPACE}}}auxID") == DATA_ID:
            try:
                data = json.loads(aux.findtext(f"{{{NAMESPACE}}}content", ""))
                if not isinstance(data["text"], str):
                    raise TypeError
            except (ValueError, KeyError, TypeError):
                break
            notes = [(number(n, "posTick"), number(n, "durTick"), number(n, "noteNum"),
                      n.findtext(f"{{{NAMESPACE}}}phnms", "")) for n in children(root, "vsTrack/musicalPart/note")]
            return data, data.get("notes") == fingerprint(notes)
    master = children(root, "masterTrack")
    if master and master[0].findtext(f"{{{NAMESPACE}}}comment") == "Miku Phrases":      # version 1.0 : le texte seul
        return {"text": master[0].findtext(f"{{{NAMESPACE}}}seqName", "")}, False
    raise MikuError(tr(f"« {path.name} » n'a pas été créé avec MikuSpeak. Pour y mettre une phrase, "
                       "utilise « Ajouter à un projet ».",
                       f"“{path.name}” was not made with MikuSpeak. To put a sentence in it, use “Add to a project”."))


def add_notes(path: Path, notes: list[Note], bpm: int, spoken: bool) -> str:
    """Le contenu du projet avec la phrase après sa dernière note. Le reste du fichier ne change pas d'une lettre."""
    text, root = read_vsqx(path)
    voices = {(number(v, "vBS"), number(v, "vPC")): v.findtext(f"{{{NAMESPACE}}}compID")
              for v in children(root, "vVoiceTable/vVoice")}
    tracks = children(root, "vsTrack")
    parts = [p for t in tracks for p in children(t, "musicalPart") + children(t, "prosodyPart")]
    alone = parts[0] if len(parts) == 1 and parts[0].tag.endswith("musicalPart") else None
    used = {voices.get((number(x, "vBS"), number(x, "vPC"))) for x in children(alone, "singer")} if alone is not None else (
        {SINGER_ID} & set(voices.values()))
    if used != {SINGER_ID}:
        raise MikuError(tr(f"« {path.name} » n'utilise pas la voix Hatsune Miku V3 English : la phrase y sonnerait faux.",
                           f"“{path.name}” does not use the Hatsune Miku V3 English voice: the sentence would sound wrong."))

    ends = [number(p, "posTick") + number(n, "posTick") + number(n, "durTick") for p in parts for n in children(p, "note")]
    start = (math.ceil((max(ends) + TICKS_PER_BEAT // 4) / TICKS_PER_BEAT) * TICKS_PER_BEAT if ends      # au temps suivant
             else (number(alone, "posTick") if alone is not None else 4 * TICKS_PER_BEAT) + TICKS_PER_BEAT)
    tempos = sorted((number(t, "posTick"), number(t, "bpm") / 100) for t in children(root, "masterTrack/tempo"))

    def at(ms: float) -> int:
        """Position, tant de millisecondes après le début de la phrase, au tempo du projet."""
        here = start
        for (_, speed), (until, _) in zip(tempos, [*tempos[1:], (math.inf, 0)]):
            if until <= here:
                continue
            per_ms = speed * TICKS_PER_BEAT / 60000
            if here + ms * per_ms <= until:
                return round(here + ms * per_ms)
            ms, here = ms - (until - here) / per_ms, until
        return round(here)

    first, placed = notes[0].tick, []
    for n in notes:
        a, b = n.tick - first, n.tick - first + n.length
        if spoken:                                  # même durée ; à plat, on garde plutôt la grille du projet
            ms = 60000 / bpm / TICKS_PER_BEAT
            a, b = at(a * ms), at(b * ms)
        else:
            a, b = start + a, start + b
        placed.append(Note(a, max(1, b - a), n.pitch, n.lyric, n.phonemes, n.velocity, n.accent))
    end = placed[-1].tick + placed[-1].length
    measure = children(root, "masterTrack/timeSig")[0]
    intro = number(children(root, "masterTrack")[0], "preMeasure") * number(measure, "nume") * 1920 // number(measure, "denomi")
    try:
        tiny = "TINY" in editor_path().name.upper()
    except MikuError:
        tiny = True
    if tiny and end > intro + MAX_TICKS:
        raise MikuError(tr(f"Pas assez de place dans « {path.name} » : Tiny VOCALOID3 s'arrête à 17 mesures.",
                           f"Not enough room in “{path.name}”: Tiny VOCALOID3 stops at 17 measures."))

    def shifted(origin: int) -> list[Note]:
        for n in placed:
            n.tick -= origin
        return placed

    if alone is not None:
        origin, length = number(alone, "posTick"), number(alone, "playTime")
        here = text.index("<musicalPart>")
        if end - origin > length:                   # au-delà de la durée de la partie, Vocaloid ne joue pas les notes
            text = text[:here] + re.sub(r"(<playTime>)\d+", rf"\g<1>{math.ceil((end - origin) / 1920) * 1920}", text[here:], count=1)
        stop = text.index("</musicalPart>", here)
        last = text.rfind("</note>", here, stop)
        where = last + len("</note>") if last >= 0 else stop
        return text[:where] + "\n" + notes_xml(shifted(origin)) + text[where:]

    # projet de l'éditeur complet, avec plusieurs pistes ou parties : la phrase a sa propre piste
    numbers = [number(t, "vsTrackNo") for t in tracks]
    if len(tracks) >= 16:
        raise MikuError(tr(f"« {path.name} » a déjà 16 pistes, le maximum.", f"“{path.name}” already has 16 tracks, the maximum."))
    bank, program = next(k for k, v in voices.items() if v == SINGER_ID)
    new, origin = max(numbers, default=-1) + 1, start - TICKS_PER_BEAT
    part = part_xml(shifted(origin), origin, math.ceil((end - origin) / 1920) * 1920, bank, program)
    for tag, xml in (("</vsUnit>", f"<vsUnit><vsTrackNo>{new}</vsTrackNo>{UNIT}</vsUnit>"), ("</vsTrack>", track_xml(new, part))):
        where = text.rindex(tag) + len(tag)
        text = text[:where] + "\n" + xml + text[where:]
    return text


def add_to_project(path: Path, notes: list[Note], bpm: int, spoken: bool) -> None:
    """Ajoute la phrase au projet. L'ancienne version reste à côté, en « .bak »."""
    text = add_notes(path, notes, bpm, spoken)
    new = path.with_name(path.name + ".new")
    try:
        new.write_bytes(text.encode("utf-8"))
        shutil.copy2(path, path.with_name(path.name + ".bak"))
        os.replace(new, path)
    except OSError as e:
        new.unlink(missing_ok=True)
        raise MikuError(tr(f"Impossible de modifier « {path.name} » ({e.strerror}).",
                           f"Cannot change “{path.name}” ({e.strerror}).")) from e


# --------------------------------------------------------------------------- ouverture dans Tiny VOCALOID3

def installed(kind: str) -> dict[str, str]:
    """Ce que les installateurs de Vocaloid ont noté dans Windows : {identifiant: chemin}."""
    found = {}
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\{kind}", 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_32KEY) as key:
            for i in range(winreg.QueryInfoKey(key)[0]):
                name = winreg.EnumKey(key, i)
                with winreg.OpenKey(key, name) as entry:
                    found[name] = str(winreg.QueryValueEx(entry, "PATH")[0])
    except OSError:
        pass
    return found


def editor_path() -> Path:
    """Tiny VOCALOID3, livré avec Miku ; à défaut, l'éditeur VOCALOID3 ou VOCALOID4 complet."""
    paths = [p for product in ("VOCALOID3TINY", "VOCALOID3", "VOCALOID4")
             for p in installed(rf"{product}\APPLICATION").values()]
    paths += [os.path.join(os.environ.get(root, ""), "VOCALOID3TINY", "VOCALOID3TINY.exe")
              for root in ("ProgramFiles(x86)", "ProgramFiles")]
    for path in map(Path, paths):
        if path.suffix.lower() == ".exe" and path.is_file():
            return path
    raise MikuError(tr("Tiny VOCALOID3 n'est pas installé sur ce PC. Il est livré avec Hatsune Miku V3 English.",
                       "Tiny VOCALOID3 is not installed on this PC. It comes with Hatsune Miku V3 English."))


def missing() -> str:
    """Ce qui manque sur ce PC pour que Miku chante. Vide si tout est là."""
    try:
        editor_path()
    except MikuError as e:
        return str(e)
    if SINGER_ID not in installed(r"VOCALOID3\DATABASE\VOICE3"):
        return tr("La voix Hatsune Miku V3 English n'est pas installée sur ce PC : la phrase resterait muette.",
                  "The Hatsune Miku V3 English voice is not installed on this PC: the sentence would stay silent.")
    return ""


def _process_name(handle) -> str:
    buffer, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
    found = _kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size))
    return os.path.basename(buffer.value) if found else ""


def running_editor():
    """Vocaloid déjà ouvert : (processus, fenêtre principale). (None, None) s'il est fermé."""
    exe, windows = editor_path().name.lower(), {}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def collect(hwnd, _):
        pid, title = wintypes.DWORD(), ctypes.create_unicode_buffer(256)
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if _user32.IsWindowVisible(hwnd):           # pendant son démarrage, il n'a que des fenêtres cachées
            _user32.GetWindowTextW(hwnd, title, 256)
        windows.setdefault(pid.value, []).append((hwnd, title.value))
        return True

    _user32.EnumWindows(collect, 0)
    for pid, found in windows.items():
        process = _kernel32.OpenProcess(0x1000 | 0x100000, False, pid)     # lire le nom, attendre la fin
        if process and _process_name(process).lower() == exe:
            return process, next((h for h, title in found if re.search(r"VOCALOID\d", title)), None)
        if process:
            _kernel32.CloseHandle(process)
    return None, None


def close_editor(process, window, tell) -> None:
    """Fermeture normale, comme avec la croix : Vocaloid propose lui-même d'enregistrer."""
    if not window or not _user32.IsWindowEnabled(window) or _user32.IsHungAppWindow(window):
        raise MikuError(tr("Vocaloid démarre, ou attend une réponse dans une de ses fenêtres. "
                           "Réponds-lui, puis réessaie.",
                           "Vocaloid is starting, or one of its windows is waiting for an answer. "
                           "Answer it, then try again."))
    _user32.PostMessageW(window, 0x10, 0, 0)        # WM_CLOSE
    asked, deadline = False, time.monotonic() + 6
    while _kernel32.WaitForSingleObject(process, 200):
        if _user32.IsWindow(window) and not _user32.IsWindowEnabled(window):    # il pose sa question
            if not asked:
                asked = True
                _user32.SetForegroundWindow(window)
                tell(tr("Vocaloid demande s'il faut enregistrer : réponds-lui pour continuer.",
                        "Vocaloid is asking whether to save: answer it to continue."))
            deadline = time.monotonic() + 3
        elif time.monotonic() > deadline:
            raise MikuError(tr("Vocaloid est resté ouvert, la phrase n'a donc pas été chargée.",
                               "Vocaloid stayed open, so the sentence was not loaded."))


def close_running(tell) -> None:
    process, window = running_editor()
    if process:
        try:
            close_editor(process, window, tell)
        finally:
            _kernel32.CloseHandle(process)


def open_in_editor(path: Path, tell=lambda message: None) -> None:
    """Ouvre la phrase. Tiny refuse un deuxième fichier : celui qui est ouvert est fermé d'abord."""
    exe = editor_path()
    close_running(tell)
    _kernel32.SetDllDirectoryW(None)                # version .exe : ne pas prêter nos DLL à Vocaloid
    editor, deadline = subprocess.Popen([str(exe), str(path)], cwd=exe.parent), time.monotonic() + 20
    while time.monotonic() < deadline:              # tant qu'il n'est pas visible, il ignorerait une autre phrase
        if editor.poll() is not None:
            raise MikuError(tr("Vocaloid s'est refermé tout de suite. Ouvre-le une fois à la main pour voir pourquoi.",
                               "Vocaloid closed right away. Open it once by hand to see why."))
        process, _ = running_editor()
        if process:
            _kernel32.CloseHandle(process)
            return
        time.sleep(0.2)


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("auto", *VOICES):
        sys.exit('Usage : python engine.py auto|fr|en "La phrase"')
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        result, all_notes, tempo = create(" ".join(sys.argv[2:]), sys.argv[1], True, 1.0, 0, WORD_GAP_MS)
    except MikuError as error:
        sys.exit(str(error))
    for note in all_notes:
        print(f"{note.tick:6} {note.length:5} {note.pitch:4}  {note.lang}  {note.lyric:16} [{note.phonemes}]")
    print(f"{result}  ({len(all_notes)} notes, tempo {tempo})")
