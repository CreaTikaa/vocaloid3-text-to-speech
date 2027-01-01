MikuSpeak 1.3
=============

Tu écris une phrase en français, en anglais ou dans les deux, et Hatsune Miku la dit dans Vocaloid 3.
English text below.


Ce qu'il te faut
----------------
- Windows 10 ou 11, en 64 bits.
- L'éditeur Tiny VOCALOID3 et la voix Hatsune Miku V3 English, installés et activés.
  Ils sont vendus ensemble. MikuSpeak ne les contient pas.


Comment faire
-------------
1. Mets « MikuSpeak.exe » où tu veux, puis double-clique dessus. Il n'y a rien à installer.
2. Écris ta phrase, en français, en anglais ou dans les deux. Ses notes s'affichent pendant que tu écris.
   Les mots anglais sont en violet. Si un mot est dans la mauvaise langue, clique dessus dans les notes.
3. Choisis la mélodie. « Parlée » suit l'intonation d'une voix : une question monte à la fin,
   une phrase affirmative aussi, mais à peine. « Notes à plat » met toutes les syllabes à la même hauteur, et tu dessines la mélodie dans Vocaloid.
4. Règle la vitesse, la hauteur et l'espace entre les mots.
   Un double-clic sur un curseur le remet à sa position de départ.
5. « Écouter » joue la phrase sans ouvrir Vocaloid. « Créer dans Vocaloid » (Ctrl+Entrée) l'ouvre dedans.

« Écouter » se sert de ton Vocaloid, en invisible. Ferme le tien avant : Windows n'en accepte qu'un à la fois.
La première écoute prend une dizaine de secondes, les suivantes moins de cinq. Le Vocaloid invisible se ferme
au bout de 30 secondes. D'ici là, ouvrir Vocaloid à la main peut ne rien faire.

« Enregistrer sous » garde la phrase et ses réglages, et « Ouvrir » les retrouve.
« Exporter en WAV » enregistre le son dans un fichier, avec le même Vocaloid invisible que « Écouter ».
« Ajouter à un projet » met la phrase après la dernière note d'un projet Vocaloid 3 qui utilise la voix
Hatsune Miku V3 English. L'ancienne version du projet reste à côté, en « .bak ».

Si Vocaloid est déjà ouvert, MikuSpeak le ferme avant d'y créer ou d'y ajouter une phrase.
Vocaloid te propose alors d'enregistrer ton morceau.

Tes phrases sont dans Documents\MikuSpeak. Si tu crées un dossier « Phrases » à côté de l'exe,
les suivantes iront dedans.


Mises à jour
------------
Au démarrage, MikuSpeak demande à GitHub s'il y a une nouvelle version. Il n'envoie ni tes phrases, ni rien sur toi.
S'il y en a une, « Mettre à jour » apparaît en bas. Un clic la télécharge, la vérifie et relance MikuSpeak.


Si Windows bloque le programme
------------------------------
L'exe n'a pas de signature payante. Au premier lancement, Windows peut donc afficher
« Windows a protégé votre ordinateur ». Clique sur « Informations complémentaires »,
puis sur « Exécuter quand même ».

Sur certains PC, le « Contrôle intelligent des applications » de Windows 11 bloque tous les programmes
sans signature. Il ne propose pas ce bouton.


Limites
-------
- Miku chante avec sa voix anglaise. Elle garde donc un accent anglais en français.
- Tiny VOCALOID3 s'arrête à 17 mesures. Cela fait environ 3 minutes de parole. Coupe les textes plus longs.


Désinstaller
------------
Supprime l'exe et le dossier %APPDATA%\MikuSpeak, qui contient tes réglages.


Licences
--------
MikuSpeak est un outil de fan, gratuit et non officiel. Il n'est lié ni à Crypton Future Media, ni à Yamaha.
C'est un logiciel libre, sous licence GNU GPL version 3. Son code est dans le dossier « source ».
Il utilise eSpeak NG, CustomTkinter et les listes de mots FrequencyWords. Toutes les licences sont dans LICENCES.txt.



English
=======

You write a sentence in French, in English or in both, and Hatsune Miku says it in Vocaloid 3.


What you need
-------------
- Windows 10 or 11, 64-bit.
- The Tiny VOCALOID3 editor and the Hatsune Miku V3 English voice, installed and activated.
  They are sold together. MikuSpeak does not contain them.


How to use it
-------------
1. Put "MikuSpeak.exe" anywhere you like and double-click it. There is nothing to install.
2. Write your sentence, in French, in English or in both. Its notes appear while you type.
   English words are purple. If a word is in the wrong language, click it in the notes.
3. Choose the melody. "Spoken" follows the intonation of a voice: a question rises at the end,
   and a statement does too, very slightly. "Flat notes" puts every syllable at the same pitch, and you draw the melody in Vocaloid.
4. Set the speed, the pitch and the space between words.
   Double-click a slider to put it back where it was at first.
5. "Listen" plays the sentence without opening Vocaloid. "Create in Vocaloid" (Ctrl+Enter) opens it there.

"Listen" uses your Vocaloid, out of sight. Close yours first: Windows only allows one at a time.
The first time takes about ten seconds, the next ones less than five. The invisible Vocaloid closes
after 30 seconds. Until then, opening Vocaloid by hand may do nothing.

"Save as" keeps the sentence and its settings, and "Open" brings them back.
"Export as WAV" saves the sound to a file, with the same invisible Vocaloid as "Listen".
"Add to a project" puts the sentence after the last note of a Vocaloid 3 project that uses the
Hatsune Miku V3 English voice. The previous version of the project stays next to it, as ".bak".

If Vocaloid is already open, MikuSpeak closes it before creating or adding a sentence.
Vocaloid then offers to save your song.

Your sentences are in Documents\MikuSpeak. If you create a folder named "Phrases" next to the exe,
the next ones will go there.


Updates
-------
When it starts, MikuSpeak asks GitHub whether there is a new version. It does not send your sentences
or anything about you. If there is one, "Update" appears at the bottom. One click downloads it, checks it
and restarts MikuSpeak.


If Windows blocks the program
-----------------------------
The exe has no paid signature. The first time, Windows may show "Windows protected your PC".
Click "More info", then "Run anyway".

On some PCs, Smart App Control in Windows 11 blocks every program that has no signature.
It does not offer that button.


Limits
------
- Miku sings with her English voice, so she keeps an English accent in French.
- Tiny VOCALOID3 stops at 17 measures. That is about 3 minutes of speech. Split longer texts.


Uninstall
---------
Delete the exe and the folder %APPDATA%\MikuSpeak, which holds your settings.


Licences
--------
MikuSpeak is a free, unofficial fan-made tool. It is not affiliated with Crypton Future Media or Yamaha.
It is free software under the GNU GPL version 3. Its code is in the "source" folder.
It uses eSpeak NG, CustomTkinter and the FrequencyWords word lists. All the licences are in LICENCES.txt.
