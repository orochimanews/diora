# API internes et externes

## Ports internes (`domain/ports.py`)

| Port | Implémentation actuelle | Contrat |
|---|---|---|
| `SearchProvider.search(query, limit)` | `YtDlpSource` | renvoie `list[Track]`, lève `MediaSourceError` |
| `StreamResolver.resolve(track)` | `YtDlpSource` | `ResolvedStream(url, headers, expires_at)`, lève `StreamResolveError` |
| `AudioEngine` | `MpvAudioEngine` | `start/load/play/pause/stop/seek/set_volume/set_mute/close` |
| `AccountRepository` | `FileAccountRepository` | `load/save/clear` + cookies |

## Événements du bus

| Sujet | Payload | Émis par |
|---|---|---|
| `search.started` | `query` | SearchService |
| `search.completed` | `query, tracks, cached` | SearchService |
| `search.failed` | `query, message` | SearchService |
| `player.state` | `state: PlaybackState` | PlaybackService |
| `player.position` | `position, duration` | PlaybackService |
| `history.changed` | — | HistoryService |
| `account.changed` | `info: AccountInfo` | AccountService |
| `account.busy` | `busy, message` | AccountService |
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

## YouTube (cookies)

- Import Firefox : lecture SQLite `moz_cookies`, `mode=ro&immutable=1`.
- Validation : POST `https://www.youtube.com/youtubei/v1/account/account_menu`
  avec l'en-tête `Authorization: SAPISIDHASH <ts>_<sha1(ts SAPISID origin)>`.
  Présence de `"accountName"` dans la réponse = connecté ; le nom est extrait
  s'il est présent. La page HTML ne contient plus de drapeau `LOGGED_IN`
  depuis 2026, d'où ce choix.
- Fichier Netscape : `data/account/cookies.txt`.
