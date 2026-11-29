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
│ AccountService · HistoryService            │
└─────────┬──────────────────────────────────┘
          │ ports (Protocols) + domain models
┌─────────┴──── Adapters ────────────────────┐
│ YtDlpSource · MpvAudioEngine · FileAccount │
│ TtlCache · JsonStore · HistoryStore        │
└────────────────────────────────────────────┘
```

`app.py::build_context` est le seul endroit qui instancie les adapters et les
services. Remplacer YouTube par la radio = un nouvel adapter + une ligne dans
`build_context`.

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

## Threads

| Thread | Rôle | Règle |
|---|---|---|
| principal | Tk, tout widget | ne jamais bloquer (pas d'appel réseau/yt-dlp) |
| `TaskRunner` (3) | recherches, résolution, import cookies | publie sur le bus |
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
- Mode compact sous 900 px (libellés du menu masqués) ; la barre de lecture
  masque l'horloge sous 860 px.
- Pas de grandes zones vides : le contenu commence en haut, marges de 14–18 px.

## Points d'extension prévus

| Feature future | Où brancher |
|---|---|
| Radio (play/pause/search/favs/record) | `adapters/radio/`, `ports` réutilisés |
| Playlists sauvegardées | `adapters/storage/playlists.py` + service |
| Résumé OpenRouter | `adapters/llm/openrouter.py` + sous-titres yt-dlp |
| Enregistrement local | `adapters/encode/ffmpeg.py` (ffmpeg à côté de mpv) |
| Contrôle à distance | petite API HTTP locale, `DIORA_PORT` déjà documenté |
