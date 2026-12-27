# Miku Phrases

Write a sentence in French or English, and Hatsune Miku says it in Vocaloid 3.

*[Texte français plus bas.](#en-français)*

![The Miku Phrases window](screenshot.png)

The sentence appears as notes while you type. One click creates the `.vsqx` file and opens it in Tiny VOCALOID3.

eSpeak NG reads the text silently and gives each sound, its length and its pitch. Miku Phrases turns them into notes and phonemes for the Hatsune Miku V3 English voice.

## What you need

- Windows 10 or 11, 64-bit.
- The Tiny VOCALOID3 editor and the Hatsune Miku V3 English voice, installed and activated. They are not in this repository.
- Python 3.12, to run or build the program from this code.

## Run it

```
py -3.12 -m pip install customtkinter==6.0.0
```

Then double-click `Miku Phrases.pyw`.

## Build the exe

```
py -3.12 -m venv venv
venv\Scripts\pip install customtkinter==6.0.0 pyinstaller==6.22.3
venv\Scripts\python build.py
```

The `dist` folder then holds the exe and a zip to share. The exe has no paid signature, so Windows may warn the first time. Click "More info", then "Run anyway".

## Limits

- Miku sings with her English voice, so she keeps an English accent in French.
- Tiny VOCALOID3 stops at 17 measures. That is about 3 minutes of speech.

## Licence

GNU GPL version 3, because the program includes eSpeak NG. `LICENCES.txt` lists everything it contains.

This is an unofficial fan-made tool. It is not affiliated with Crypton Future Media or Yamaha.

# En français

Tu écris une phrase en français ou en anglais, et Hatsune Miku la dit dans Vocaloid 3.

La phrase s'affiche en notes pendant que tu écris. Un clic crée le fichier `.vsqx` et l'ouvre dans Tiny VOCALOID3.

eSpeak NG lit le texte en silence et donne chaque son, sa durée et sa hauteur. Miku Phrases les transforme en notes et en phonèmes pour la voix Hatsune Miku V3 English.

## Ce qu'il te faut

- Windows 10 ou 11, en 64 bits.
- L'éditeur Tiny VOCALOID3 et la voix Hatsune Miku V3 English, installés et activés. Ils ne sont pas dans ce dépôt.
- Python 3.12, pour lancer ou construire le programme à partir de ce code.

## Lancer et construire

Les commandes sont les mêmes que plus haut. Après `build.py`, le dossier `dist` contient l'exe et un zip à partager. L'exe n'a pas de signature payante, Windows peut donc t'avertir au premier lancement. Clique sur « Informations complémentaires », puis sur « Exécuter quand même ».

## Limites

- Miku chante avec sa voix anglaise. Elle garde donc un accent anglais en français.
- Tiny VOCALOID3 s'arrête à 17 mesures. Cela fait environ 3 minutes de parole.

## Licence

GNU GPL version 3, parce que le programme contient eSpeak NG. `LICENCES.txt` donne la liste de tout ce qu'il contient.

C'est un outil de fan, non officiel. Il n'est lié ni à Crypton Future Media, ni à Yamaha.
