# API internes et externes

## Ports internes (`domain/ports.py`)

| Port | Implémentation actuelle | Contrat |
|---|---|---|
| `SearchProvider.search(query, limit)` | `YtDlpSource`, `RadioBrowserClient` | renvoie `list[Track]`, lève `MediaSourceError` |
| `RadioProvider.search/countries/languages/tags` | `RadioBrowserClient` | recherche texte + filtres, listes de filtres, lève `MediaSourceError` |
| `StreamResolver.resolve(track)` | `YtDlpSource` + `RadioStreamResolver` via `SourceRouter` | `ResolvedStream(url, headers, expires_at)`, lève `StreamResolveError` |
| `MediaDownloader.download(track, mode, on_progress)` | `YtDlpDownloader` | chemin du fichier créé, lève `DownloadError` |
| `FeedProvider.home/playlists/playlist_items` | `InnertubeClient` | pages du compte connecté, lève `MediaSourceError` |
| `AudioEngine` | `MpvAudioEngine` | `start/load/play/pause/stop/seek/set_volume/set_mute/start_recording/stop_recording/close` |
| `AccountRepository` | `FileAccountRepository` | `load/save/clear` + cookies |

## Événements du bus

| Sujet | Payload | Émis par |
|---|---|---|
| `search.started` | `query` | SearchService |
| `search.completed` | `query, tracks, cached` | SearchService |
| `search.failed` | `query, message` | SearchService |
| `player.state` | `state: PlaybackState` | PlaybackService |
| `player.position` | `position, duration` | PlaybackService |
| `player.recording` | `recording, path` | PlaybackService |
| `radio.started` | `query` | RadioService |
| `radio.completed` | `query, tracks, cached` | RadioService |
| `radio.failed` | `query, message` | RadioService |
| `radio.filters_ready` | `countries, languages, tags` | RadioService |
| `radio.favorites_changed` | — | RadioService |
| `history.changed` | — | HistoryService |
| `playlists.changed` | — | PlaylistService |
| `downloads.started` | `video_id, mode, title` | DownloadService |
| `downloads.progress` | `video_id, mode, percent` (0–1) | DownloadService |
| `downloads.completed` | `video_id, mode, title, path` | DownloadService |
| `downloads.failed` | `video_id, mode, message` | DownloadService |
| `downloads.changed` | — | DownloadService |
| `account.changed` | `info: AccountInfo` | AccountService |
| `account.busy` | `busy, message` | AccountService |
| `feed.started` | `section` (`home/playlists/playlist`) | FeedService |
| `feed.home` | `tracks, cached` | FeedService |
| `feed.playlists` | `playlists, cached` | FeedService |
| `feed.playlist` | `playlist_id, title, tracks` | FeedService |
| `feed.failed` | `section, message` | FeedService |
| `toast` | `message, kind` (`info/success/error`) | services |

Ajouter un événement = l'ajouter ici et dans `features.md`.

## yt-dlp

- Recherche : `ytsearch{limit}:{query}`, `extract_flat="in_playlist"`, sans clé
  API.
- Résolution : `format=bestaudio/best` (ou plafond de bitrate),
  `extractor_args={"youtube": {"player_client": ["default"]}}`.
- **Pas de cookies à la résolution** par défaut (voir `decisions.md`, ADR-003).
- En cas d'échec : message français mappé par `_friendly_error`
  (`src/diora/adapters/youtube/ytdlp_client.py`).
- Téléchargement : `bestaudio` → postprocesseur `FFmpegExtractAudio` (MP3 192),
  ou `bestvideo[height<=1080]+bestaudio` → fusion MP4. `ffmpeg_location` pointe
  sur le binaire embarqué quand il existe. Le nom de fichier est
  `<titre nettoyé> [<video_id>].<ext>`.

## mpv (IPC JSON)

- Lancement : `mpv.exe --no-config --idle=yes --no-video --input-ipc-server=\\.\pipe\diora-<pid>-<rand>`.
- Propriétés observées : `time-pos`, `duration`, `pause`, `volume`, `mute`,
  `idle-active`.
- Événements utilisés : `file-loaded`, `start-file`, `end-file`, `shutdown`.
- **Lecture non bloquante obligatoire** : un handle de named pipe synchrone
  sérialise les I/O, donc un `read()` bloquant empêche tout `write()`. Le reader
  appelle `PeekNamedPipe` (via ctypes) toutes les 10 ms et ne lit que si des
  octets sont disponibles.
- `MpvIpc.command_sync` ne doit **jamais** être appelé depuis le handler
  d'événements (deadlock : le reader attend sa propre réponse).
- `MpvAudioEngine.close()` : `quit` asynchrone → attente du process → fermeture
  du pipe **après** la mort du process.
- Enregistrement radio : `set_property stream-record <chemin>` (propriété
  modifiable à chaud), puis `""` pour arrêter et refermer le fichier. mpv écrit
  les octets reçus tels quels : pas de réencodage, pas de seconde connexion HTTP
  et aucun ffmpeg. Le fichier est complété et vidé sur le disque à l'arrêt.

## Radio Browser

- `GET https://all.api.radio-browser.info/json/stations/search` avec
  `name`, `tag`, `country`, `language`, `limit`, `hidebroken=true`,
  `order=clickcount&reverse=true` et un `User-Agent` descriptif. Aucune clé,
  aucun compte.
- Le champ global interroge `name` ; si la requête renvoie moins de `limit`
  stations et qu'aucun filtre de tag n'est actif, une seconde requête
  `tag=<requête>` complète la liste (fusion dédupliquée par URL).
- Sans texte, la recherche renvoie les stations correspondant aux filtres,
  triées par popularité ; sans aucun critère, elle renvoie les plus écoutées.
- Menus de filtres : `GET /json/countries`, `/json/languages` et `/json/tags`
  avec `order=stationcount&reverse=true&limit=50`. Les noms restent ceux du
  catalogue (anglais pour les pays et les langues) ; la vue affiche les langues
  avec une majuscule. `France`/`Japon` et `français`/`japonais` sont libellés en
  français et épinglés en tête, Japon juste après France, même si le Japon sort
  du top 50 des pays (la vue l'ajoute alors explicitement).
- Le JSON des stations contient `url_resolved` (flux direct), `name`, `country`,
  `tags`, `codec`, `bitrate`, `hls` et `favicon`. L'URL résolue devient
  `Track.id` ; les doublons d'URL sont ignorés. `hls=1` force le codec `hls`
  (extension `.ts` à l'enregistrement).
- Les erreurs réseau/HTTP/JSON deviennent des `MediaSourceError` en français.

## YouTube (cookies)

- Import Firefox : lecture SQLite `moz_cookies`, `mode=ro&immutable=1`.
- Validation : POST `https://www.youtube.com/youtubei/v1/account/account_menu`
  avec l'en-tête `Authorization: SAPISIDHASH <ts>_<sha1(ts SAPISID origin)>`.
  Présence de `"accountName"` dans la réponse = connecté ; le nom est extrait
  s'il est présent. La page HTML ne contient plus de drapeau `LOGGED_IN`
  depuis 2026, d'où ce choix.
- Fichier Netscape : `data/account/cookies.txt`.

## YouTube (Innertube authentifié)

- `POST https://www.youtube.com/youtubei/v1/browse?key=…&prettyPrint=false`
  avec le même en-tête SAPISIDHASH et le cookie de session.
- `browseId` utilisés : `FEwhat_to_watch` (accueil personnalisé),
  `FEplaylist_aggregation` (playlists enregistrées), `VL<playlistId>`
  (contenu d'une playlist).
- La clé API et `clientVersion` sont lues depuis le HTML de YouTube à la
  première requête, avec des constantes de repli : une version de client trop
  ancienne est refusée.
- Le parsing est tolérant : parcours récursif du JSON, `videoRenderer` /
  `playlistVideoRenderer` / `lockupViewModel`, badge de durée dans
  `thumbnailBottomOverlayViewModel` ou `thumbnailOverlayBadgeViewModel`.
- Les erreurs deviennent des `MediaSourceError` en français (compte non
  connecté, 401/403, réseau, réponse illisible).
