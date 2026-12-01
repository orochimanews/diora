# Décisions techniques (ADR)

Format court : contexte → décision → conséquences.

## ADR-001 — CustomTkinter, pas d'UI web

Pas de version mobile. L'application est un exécutable Windows unique, partagé
avec le dossier `data/`. CustomTkinter évite un serveur, un port et un build
front ; le "responsive" se limite au mode compact (libellés masqués, tailles
relatives). Conséquence : pas de Speech-to-Text navigateur, pas d'accès depuis
un téléphone.

## ADR-002 — mpv en processus fils, pas de binding DLL

`mpv.exe` est lancé avec `--no-video --idle=yes` et piloté par son IPC JSON sur
un named pipe. Aucune DLL, aucun ctypes, et un crash de mpv ne tue pas l'UI.
Alternative écartée : `python-mpv` (dépend d'une DLL à packager), VLC (dépend
d'une installation système).

## ADR-003 — Les cookies ne sont pas envoyés à la résolution

Contexte : depuis 2026, YouTube renvoie aux sessions authentifiées des formats
SABR-only nécessitant un PO token ; `yt-dlp` échoue alors avec
« Requested format is not available » alors que la requête anonyme fonctionne.
Décision : les cookies servent à l'identité (nom du compte, validation de la
session) et ne sont **pas** transmis au `loadfile`/résolution. Option
`send_cookies_to_player` pour inverser si YouTube change.
Conséquence : les vidéos privées/âge-restreint peuvent rester illisibles même
connecté. Assumé et documenté.

## ADR-004 — Connexion par cookies de navigateur

Google bloque la connexion dans une webview embarquée et l'API Data ne permet
pas la lecture. Firefox est lu directement (SQLite non chiffré) ; Chrome, Edge
et Brave exigent un export `cookies.txt` (App-Bound Encryption depuis v127).
Pas de décrypteur Chromium maison : mieux vaut un message clair qu'un import
silencieusement cassé.

## ADR-005 — Recherche par yt-dlp, pas par l'API Data

`ytsearchN:` ne consomme pas de quota et ne demande aucune clé. L'API Data
(10 000 unités/jour, 100 par recherche) serait épuisée en 100 recherches.
Conséquence : pas de résultats personnalisés ni de pagination fine.

## ADR-006 — Stockage JSON/TOML, pas de SQLite

Volume faible (≤ 100 entrées d'historique, playlists locales de quelques
centaines de titres, cache borné), besoin d'édition manuelle des préférences.
Écritures atomiques suffisantes. SQLite pourra arriver si les playlists
deviennent volumineuses.

## ADR-007 — Rebuild complet de l'UI au changement de thème

CTk ne permet pas de re-thémer proprement des widgets existants. Détruire et
reconstruire la coquille (~30 widgets) prend quelques dizaines de ms et évite
une couche de gestion de style. Les services et la lecture ne sont pas touchés.

## ADR-008 — Icônes Segoe MDL2 Assets

Police système Windows : nette à toutes les tailles, zéro asset, pas de problème
de rendu emoji dans Tk. Une icône = un sens (croix cerclée pour supprimer).

## ADR-009 — `yt-dlp` mis à jour depuis l'application (source uniquement)

En dev, le bouton lance `uv sync --upgrade-package yt-dlp`. Dans un build
PyInstaller, yt-dlp est figé : le bouton est masqué et le README renvoie vers
une reconstruction. Évite un bouton qui ne fait rien.

## ADR-010 — IPC mpv en interrogation, pas en lecture bloquante

Windows sérialise les I/O d'un handle de named pipe synchrone : un `read()`
bloquant dans un thread empêche tout `write()` depuis un autre, ce qui fige
l'application au premier `observe_property`. Le reader fait donc
`PeekNamedPipe` puis dort 10 ms quand le pipe est vide.
Coût : ~100 appels système/s (négligeable), latence max 10 ms sur les
événements. Alternative écartée : `pywin32` + I/O overlapped (dépendance et
complexité supplémentaires pour un gain nul à cette échelle).

## ADR-011 — Connexion vérifiée par Innertube, pas par le HTML

Le HTML de YouTube n'expose plus `LOGGED_IN`. La vérification poste sur
`account/account_menu` avec `SAPISIDHASH`, exactement comme le client web.
Conséquence : si Google change cet endpoint, la vérification casse — mais elle
échoue proprement avec un message clair, et ne « ment » jamais en déclarant
connecté un compte qui ne l'est pas.

## ADR-012 — Playlists locales copiées, pas des références

Contexte : les playlists locales doivent rester lisibles sans compte YouTube et
sans réseau. Décision : `LocalPlaylist` stocke les métadonnées complètes de
chaque `Track` (`data/library/playlists.json`), au lieu d'une liste d'identifiants
à résoudre chez YouTube. Conséquence : un titre supprimé de YouTube reste dans
la playlist (il ne pourra simplement plus être lu) ; renommer ou réordonner ne
coûte aucune requête. Une piste n'est ajoutée qu'une fois par playlist (id).

## ADR-013 — Téléchargement via yt-dlp + ffmpeg embarqué

Contexte : enregistrer une piste en MP3 ou en MP4 demande une conversion et une
fusion que yt-dlp ne fait pas seul. Décision : `YtDlpDownloader` utilise yt-dlp
pour le réseau et ffmpeg pour le format ; `scripts/fetch_ffmpeg.py` place
`ffmpeg.exe` (et `ffprobe.exe`) dans `bin/`, comme mpv. Conséquence : premier
build ou première installation plus lourds (~90 Mo), mais un utilisateur sans
ffmpeg système peut télécharger. Le binaire est optionnel au build (le spec ne
l'inclut que s'il existe) et `ffmpeg` du `PATH` sert de repli en développement.

## ADR-014 — Radio par Radio Browser, URL comme identité

Contexte : chercher des radios ne doit demander ni clé API ni compte, et les
flux doivent être jouables tels quels par mpv. Décision : `RadioBrowserClient`
interroge l'API publique `all.api.radio-browser.info` (nom + tri par
popularité) et utilise `url_resolved` comme `Track.id`. Conséquence : un favori
reste lisible même si le catalogue change, mais si une station change d'URL
l'ancienne entrée devient muette ; un doublon d'URL est ignoré. Aucune
résolution supplémentaire n'est nécessaire, d'où `RadioStreamResolver` et un
`SourceRouter` dans `app.py`.

## ADR-015 — Enregistrement radio par mpv `stream-record`

Contexte : enregistrer un flux radio ne doit pas refaire un téléchargement ni
imposer ffmpeg pour une simple copie. Décision : mpv enregistre lui-même le flux
qu'il décode déjà (`stream-record`), dans `data/recordings/`, et le fichier est
refermé par `stop_recording`. Conséquence : la copie est bit-à-bit (pas de
réencodage), le coût réseau est nul, et l'extension vient du codec annoncé par
Radio Browser (`mp3`, `aac`, `ogg`, `ts` pour HLS). mpv tamponne l'écriture : le
fichier grossit surtout à l'arrêt ou par rafales, ce qui est normal.

## ADR-016 — Raccourcis posés sur le widget racine, pas sur `bind_all`

Contexte : le raccourci d'onglet suivant doit être Ctrl+Tab, comme Chrome. Sur
Windows, Tk associe Ctrl+Tab à l'événement virtuel `<<NextWindow>>` du tag
`all` (traversée de focus) : lorsque cet événement virtuel correspond, Tk
exécute son script et **ignore le binding physique de la même combinaison sur
`all`**. Un raccourci global posé avec `bind_all` ne se déclenche donc jamais
pour Ctrl+Tab.
Décision : `ShortcutRegistry` pose les combinaisons sur le widget racine
(`root.bind`). Les bindtags d'un enfant sont `(widget, classe, toplevel, all)` :
la combinaison est reçue partout dans la fenêtre principale, avant le tag `all`,
et le `break` renvoyé par le gestionnaire empêche la traversée de focus.
Conséquence : les raccourcis ne s'appliquent pas aux fenêtres modales (le
dialogue de paramètres garde ses propres touches), ce qui est le comportement
attendu. Ctrl+Tab reste actif quand le focus est dans un champ texte ; tous les
autres raccourcis y sont ignorés.

## ADR-017 — Raccourci global par `RegisterHotKey` sur un thread dédié

Contexte : Alt+P doit mettre en lecture/pause même quand Diora est en
arrière-plan. `RegisterHotKey` livre `WM_HOTKEY` à la **file de messages du
thread** qui l'a enregistré, pas à une fenêtre ; le sub classement de la fenêtre
Tk serait fragile.
Décision : `WindowsGlobalHotkey` démarre un thread qui enregistre la
combinaison (`MOD_NOREPEAT` pour éviter les bascules en rafale) et boucle sur
`PeekMessageW`. Sur `WM_HOTKEY`, il publie `hotkey.play_pause` sur `EventBus` ;
`UiBridge` rejoue l'action sur le thread Tk, donc aucune fonction de lecture
n'est appelée depuis un thread secondaire. Le thread s'arrête et se
désenregistre dans `shutdown`.
Conséquence : la combinaison est réservée à l'échelle du système (les autres
applications ne la reçoivent plus). Un échec (`ERROR_HOTKEY_ALREADY_REGISTERED`
ou combinaison sans modificateur) est remonté en toast, sans bloquer l'app.
