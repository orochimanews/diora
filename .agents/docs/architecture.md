# Architecture

## Vue d'ensemble

Application desktop locale, sans serveur ni base de données. Trois couches et un
bus d'événements :

```
┌──────────── UI (CustomTkinter) ────────────┐
│ views / widgets / dialogs                  │
│         ▲ events (UiBridge, main thread)   │
└─────────┼──────────────────────────────────┘
          │
┌─────────┴──── Services ────────────────────┐
│ SearchService · PlaybackService            │
│ AccountService · FeedService · History      │
│ PlaylistService · DownloadService           │
│ RadioService                                │
└─────────┬──────────────────────────────────┘
          │ ports (Protocols) + domain models
┌─────────┴──── Adapters ────────────────────┐
│ YtDlpSource · YtDlpDownloader               │
│ InnertubeClient · MpvEngine                 │
│ RadioBrowserClient · RadioStreamResolver    │
│ FileAccount · TtlCache · JsonStore          │
│ PlaylistStore · HistoryStore                │
│ RadioFavoritesStore · LocalMediaStore       │
└────────────────────────────────────────────┘
```

`app.py::build_context` est le seul endroit qui instancie les adapters et les
services. Une nouvelle source (radio) se branche par un adapter et une ligne
dans `build_context`, sans toucher aux vues.

## Flux d'une lecture

1. `SearchView` → `SearchService.search(query)` (thread worker).
2. `YtDlpSource.search` → `ytsearchN:` → `list[Track]`.
3. `search.completed` sur le bus → la vue remplit `TrackList`.
4. Clic → `PlaybackService.play(track, queue, index)` : état `LOADING`.
5. Worker : `YtDlpSource.resolve` (URL directe, cache 5 h) puis
   `MpvAudioEngine.load` + `play`.
6. mpv émet `file-loaded`, `time-pos`, `pause`, `end-file` via l'IPC ;
   `PlaybackService` traduit en `player.state` / `player.position`.
7. `PlayerBar` met à jour les widgets en place (pas de reconstruction).

## Flux d'un téléchargement

1. `TrackRow` (audio ou vidéo) → `MainWindow._download_track` →
   `DownloadService.download(track, mode)`.
2. `DownloadService` refuse un doublon `(video_id, mode)`, publie
   `downloads.started`, puis confie le travail à son pool dédié.
3. `YtDlpDownloader` télécharge avec yt-dlp ; ffmpeg convertit en MP3 ou fusionne
   en MP4. La progression est throttlée avant `downloads.progress`.
4. Le fichier est indexé par `LocalMediaStore` dans
   `data/library/downloads.json`, puis `downloads.changed` rafraîchit l'onglet
   Local.
5. Un clic dans Local appelle `PlaybackService.play` avec une `Track`
   `source="local"` ; `YtDlpSource.resolve` renvoie directement le chemin du
   fichier à mpv, sans réseau.

## Flux d'une radio

1. `RadioView` → `RadioService.search(query, pays, langue, tag)` (worker) →
   `RadioBrowserClient.search` → `list[Track]` (`source="radio"`, URL dans `id`).
   Le texte interroge le nom, puis les tags si peu de résultats ; sans texte,
   les filtres ou la popularité déterminent la liste.
2. `radio.completed` remplit la liste ; un clic met la liste affichée en file.
   Les menus de filtres viennent de `radio.filters_ready`, chargé à l'ouverture
   de l'onglet et mis en cache 6 h.
3. `PlaybackService._resolve` passe par `SourceRouter` : `RadioStreamResolver`
   renvoie directement l'URL du flux (aucun yt-dlp).
4. mpv joue le flux comme un fichier audio ; `PlayerBar` désactive le curseur de
   position et affiche « Direct ».
5. « Enregistrer » appelle `PlaybackService.start_recording(path)` →
   `MpvAudioEngine.start_recording` (`stream-record`). mpv écrit le flux tel
   qu'il le reçoit dans `data/recordings/` ; le fichier est complété à l'arrêt
   puis indexé dans `downloads.json`, donc visible dans l'onglet Local.
6. Changement de piste, arrêt ou fermeture → `stop_recording`, qui referme le
   fichier et publie `player.recording`.

## Threads

| Thread | Rôle | Règle |
|---|---|---|
| principal | Tk, tout widget | ne jamais bloquer (pas d'appel réseau/yt-dlp) |
| `TaskRunner` (3) | recherches, résolution, import cookies, flux du compte | publie sur le bus |
| `TaskRunner` téléchargements (2) | yt-dlp + ffmpeg, long et lourd | pool séparé, publie `downloads.*` |
| `mpv-ipc` | lecture du pipe JSON | publie sur le bus, jamais de `command_sync` |
`UiBridge` vide la file dans un `root.after(30)`.

## Découpage UI

- `main_window` : coquille, onglets, raccourcis, rebuild, fermeture.
- `nav_bar` : onglets + engrenage, mode compact.
- `player_bar` : barre persistante, mise à jour en place.
- `views/` : une classe par onglet, parle uniquement aux services.
- `widgets/` : composants réutilisables (`TrackList`, `ElidedLabel`,
  `IconButton`, `NumberStepper`, `Tooltip`).
- `theme.py` : deux palettes, échelle typographique, `apply()`.
- `icons.py` : glyphes Segoe MDL2 Assets (aucun asset à télécharger).

## Contraintes de layout

- Aucun débordement horizontal : les titres passent par `ElidedLabel`
  (`place` interne, ne pousse pas la largeur).
- Taille minimale de fenêtre : 780 × 520.
- Mode compact sous 1060 px (seuil multiplié par `ui_scale`, libellés des
  onglets masqués, cases « Min »/« Reco »/« Vidéo » conservées) ; la barre de
  lecture masque l'horloge sous 860 px.
- Pas de grandes zones vides : le contenu commence en haut, marges de 14–18 px.

## Points d'extension prévus

| Feature future | Où brancher |
|---|---|
| Résumé OpenRouter | `adapters/llm/openrouter.py` + sous-titres yt-dlp |
| Contrôle à distance | petite API HTTP locale, `DIORA_PORT` déjà documenté |
