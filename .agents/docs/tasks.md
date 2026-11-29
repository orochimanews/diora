# Tâches

## Fait (v0.1)

- [x] Squelette uv, git, .env, dev.bat / deploy.bat
- [x] Configuration TOML validée et commentée
- [x] Moteur mpv (IPC) + machine à états de lecture
- [x] Recherche YouTube + cache + file de lecture
- [x] Historique local
- [x] Connexion compte par cookies Firefox / cookies.txt
- [x] Thème sombre/clair, échelle de police, mode compact
- [x] Raccourcis personnalisables + capture clavier
- [x] Toasts, icône d'application, exe PyInstaller
- [x] Tests unitaires + captures `--selftest`

## Prochaines étapes (ordre conseillé)

1. **Verrou d'instance unique** (`data/.lock`) — évite deux lecteurs.
2. **Reprise de lecture** — mémoriser position + dernière piste.
3. **Favoris / playlists** — `data/library/playlists/*.json`, onglet
   Bibliothèque, glisser-déposer à ajouter.
4. **Touches multimédia Windows** (`RegisterHotKey`) — play/pause même app
   masquée.
5. **Mini-player** — fenêtre compacte toujours au premier plan.
6. **Téléchargement audio** — `yt-dlp` + ffmpeg, dossier `data/downloads/`.
7. **Radio** — nouvel adapter `adapters/radio/`, mêmes ports.
8. **Résumé OpenRouter** — sous-titres via yt-dlp → API → panneau de résumé.
9. **Contrôle à distance** — API locale sur `DIORA_PORT`.

## Idées à évaluer (pas décidées)

- Recherche par URL collée (lien YouTube direct).
- Import de playlists YouTube (cookies + yt-dlp `--flat-playlist`).
- Égaliseur simple (mpv `af`).
- Mode « données mobiles » : forcer la qualité basse.
