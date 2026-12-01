# Déploiement

## Build

```bat
deploy.bat
```

Étapes : vérification de `uv` → téléchargement de mpv si absent → téléchargement
de ffmpeg si absent → `uv sync --frozen` (ou `uv sync`) → génération de l'icône →
PyInstaller (`build/diora.spec`) → création de `Diora.lnk`.

Sortie : `dist/Diora/Diora.exe` (onedir, démarrage rapide). Taille mesurée :
**162 Mo** au total, dont 116 Mo pour `mpv.exe`, 9 Mo pour l'exe et le reste
pour Python, Tk et yt-dlp. ffmpeg (~90 Mo dans `bin/`) s'ajoute au build dès
qu'il est présent ; le spec ne l'inclut que s'il existe, pour ne pas casser un
checkout sans binaire.

Build vérifié le 29/11/2026 : `Diora.exe --selftest` produit les captures et
écrit dans le `data/` du projet, donc la remontée de dossier fonctionne dans le
build figé.

## Partage du dossier `data/`

L'exe est dans `dist/Diora/`. `config/paths.py` remonte jusqu'à trouver un
dossier `data/`, donc `C:\dive\diora\data` : dev et build partagent réellement
les mêmes préférences, le même historique et le même compte.

`dev.bat` et `deploy.bat` définissent en plus `DIORA_DATA_DIR=%~dp0data`, ce qui
lève toute ambiguïté.

## Raccourci

`Diora.lnk` pointe vers l'exe avec `WorkingDirectory` = racine du projet et
l'icône `assets/icon.ico`.

## Mise à jour de yt-dlp sur un poste packagé

L'exe embarque sa copie de yt-dlp. Quand YouTube casse la lecture :

1. `dev.bat` sur un poste de dev pour confirmer que la nouvelle version corrige ;
2. relancer `deploy.bat` pour reconstruire ;
3. remplacer `dist/Diora/`.

## Signature / antivirus

PyInstaller produit un exe non signé : Windows SmartScreen peut afficher un
avertissement au premier lancement. Pas de contournement sans certificat de
signature de code.

## CI future

Un pipeline minimal : `uv sync --frozen`, `ruff check`, `pytest -q`
(marqueur `network` exclu), puis `pyinstaller build/diora.spec` en artefact.
