# MikuSpeak

Write a sentence in English, French or in both, and Hatsune Miku says it in Vocaloid 3.

**[Download MikuSpeak](https://github.com/CreaTikaa/vocaloid3-text-to-speech/releases/latest)** (Windows, nothing to install)

*[Texte français plus bas.](#en-français)*

![The MikuSpeak window](screenshot.png)

- The sentence appears as notes while you type. English words are purple. Click a word in the notes to change its language.
- Punctuation counts: commas and full stops pause, a question rises at the end, a statement rises very slightly, and an exclamation has more energy.
- **Listen** plays the real Vocaloid sound without opening Vocaloid on screen.
- **Export as WAV** saves that sound to a file.
- **Create in Vocaloid** makes the `.vsqx` file and opens it in Tiny VOCALOID3.
- **Save as** and **Open** keep a sentence with its settings.
- **Add to a project** puts the sentence after the last note of an existing Vocaloid 3 project. The previous version is kept as `.bak`.
- **Update** appears when a new version is out. The app asks GitHub at startup, and sends nothing about you or your sentences.

**How it works:** eSpeak NG reads the text silently and gives each sound, its length and its pitch. MikuSpeak turns them into notes and phonemes for the Hatsune Miku V3 English voice. For "Listen", it runs your own Vocaloid on an invisible desktop and plays the sound it exports.

## What you need

- Windows 10 or 11, 64-bit.
- The Tiny VOCALOID3 editor and the Hatsune Miku V3 English voice, installed and activated. They are not in this repository.

The exe has no paid signature, so Windows may warn the first time. Click "More info", then "Run anyway".

## Limits

- Miku sings with her English voice, so she keeps an English accent in French.
- "Listen" and "Export as WAV" need your own Vocaloid to be closed: Windows only allows one at a time.
- Tiny VOCALOID3 opens one track with one part, and stops at 17 measures. That is about 3 minutes of speech.

## Run it from the code

With Python 3.12:

```
py -3.12 -m pip install customtkinter==6.0.0
```

Then double-click `MikuSpeak.pyw`. To build the exe and the zip in `dist`:

```
py -3.12 -m venv venv
venv\Scripts\pip install customtkinter==6.0.0 pyinstaller==6.22.3
venv\Scripts\python build.py
```

## Licence

GNU GPL version 3, `LICENCES.txt` lists everything it contains.
This is an unofficial fan-made tool. It is not affiliated with Crypton Future Media or Yamaha. 

## Contributing

Feel free to submit PR, fork, and more. I will try to review everything fast if you have a feature you want to add for your own usage. Fully AI-powered PR are allowed if it's not complete garbage.


---

# En français

Tu écris une phrase en français, en anglais ou dans les deux, et Hatsune Miku la dit dans Vocaloid 3.

**[Télécharger MikuSpeak](https://github.com/CreaTikaa/vocaloid3-text-to-speech/releases/latest)** (Windows, rien à installer)

- La phrase s'affiche en notes pendant que tu écris. Les mots anglais sont en violet. Clique sur un mot dans les notes pour changer sa langue.
- La ponctuation compte : les virgules et les points font une pause, une question monte à la fin, une affirmation monte à peine, une exclamation a plus d'élan.
- **Écouter** joue le vrai son de Vocaloid sans ouvrir Vocaloid à l'écran.
- **Exporter en WAV** enregistre ce son dans un fichier.
- **Créer dans Vocaloid** fabrique le fichier `.vsqx` et l'ouvre dans Tiny VOCALOID3.
- **Enregistrer sous** et **Ouvrir** gardent une phrase avec ses réglages.
- **Ajouter à un projet** met la phrase après la dernière note d'un projet Vocaloid 3 existant. L'ancienne version est gardée en `.bak`.
- **Mettre à jour** apparaît quand une nouvelle version est sortie. L'application demande à GitHub au démarrage, et n'envoie rien sur toi ni sur tes phrases.

**Comment ça marche :** eSpeak NG lit le texte en silence et donne chaque son, sa durée et sa hauteur. MikuSpeak les transforme en notes et en phonèmes pour la voix Hatsune Miku V3 English. Pour « Écouter », il lance ton propre Vocaloid sur un bureau invisible et joue le son qu'il exporte.

## Ce qu'il te faut

- Windows 10 ou 11, en 64 bits.
- L'éditeur Tiny VOCALOID3 et la voix Hatsune Miku V3 English, installés et activés. Ils ne sont pas dans ce dépôt.

L'exe n'a pas de signature payante, Windows peut donc t'avertir au premier lancement. Clique sur « Informations complémentaires », puis sur « Exécuter quand même ».

## Limites

- Miku chante avec sa voix anglaise. Elle garde donc un accent anglais en français.
- « Écouter » et « Exporter en WAV » demandent que ton Vocaloid soit fermé : Windows n'en accepte qu'un à la fois.
- Tiny VOCALOID3 n'ouvre qu'une piste avec une partie, et s'arrête à 17 mesures. Cela fait environ 3 minutes de parole.

Pour lancer ou construire le programme à partir du code, les commandes sont plus haut.

## Licence

GNU GPL version 3, `LICENCES.txt` donne la liste de tout ce qu'il contient.
C'est un outil fan-made, non officiel. Il n'est lié ni à Crypton Future Media, ni à Yamaha.
