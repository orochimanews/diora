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

Volume faible (≤ 100 entrées d'historique, cache borné), besoin d'édition
manuelle des préférences. Écritures atomiques suffisantes. SQLite pourra
arriver avec les playlists volumineuses.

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
