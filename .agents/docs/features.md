# Fonctionnalités

Source de vérité : ce fichier décrit chaque fonctionnalité, son nom exact dans
le code, ses réglages et ses événements. **À mettre à jour à chaque ajout.**

---

## F1 · Recherche YouTube

- **UI** : `ui/views/search_view.py` → `SearchView`
- **Service** : `services/search_service.py` → `SearchService.search`
- **Adapter** : `adapters/youtube/ytdlp_client.py` → `YtDlpSource.search`
- **Événements** : `search.started`, `search.completed`, `search.failed`
- **Raccourci** : `focus_search` (Ctrl+F), onglet `nav_search` (Ctrl+2)
- **Réglage** : `[youtube] search_results` (10–50)
- **Cache** : `data/cache/search.json`, TTL 6 h, clé `search::{limit}::{query}`
- **Notes** : pas de clé API. Un jeton `self._token` invalide les réponses
  obsolètes si l'utilisateur relance une recherche entre-temps.

## F2 · Lecture audio sans publicité

- **UI** : `ui/player_bar.py` → `PlayerBar`
- **Service** : `services/playback_service.py` → `PlaybackService`
- **Adapter** : `adapters/audio/mpv_engine.py`, `mpv_ipc.py`
- **Événements** : `player.state`, `player.position`
- **Réglages** : `[playback] volume`, `seek_seconds`, `autoplay_next`,
  `stream_quality`
- **Cache de flux** : `data/cache/streams.json`, TTL 5 h, une entrée par mode
  (`audio`/`video`)
- **Notes** : mpv démarre au premier `play` (aucun processus au repos). Les
  cookies ne sont pas envoyés (ADR-003). Pas de publicité : on demande la piste
  `bestaudio` sur le CDN, pas la page du player — les pubs sont des créatives
  séparées que seul le player web insère.

## F2b · Mode vidéo (image + son)

- **UI** : `ui/nav_bar.py` → `ModeSwitch` (case « Vidéo », décochée = audio),
  `ui/widgets/video_stage.py` → `VideoStage`
- **Service** : `PlaybackService.set_mode()` / `attach_surface()`
- **Adapter** : `MpvAudioEngine(surface=...)` → mpv en `--wid` sur un `tk.Frame`
- **Réglage** : aucun ; le mode démarre toujours en audio et vaut pour la session
- **Notes** : YouTube ne sert plus de flux progressif (muxé). On résout donc une
  paire DASH (`bestvideo[height<=720]+bestaudio`) : mpv affiche l'URL vidéo et
  `audio-files` lui attache la piste son. Un seul `loadfile`, pas de
  téléchargement, seek natif. Sans image disponible, retour au son seul + toast.
  Changer de mode recharge le morceau à la même position (`start=`), l'engine
  mpv étant recréé (les options vidéo sont fixées au démarrage).

## F3 · File de lecture

- **Code** : `PlaybackService._queue`, `play/next/previous/play_at`
- **UI** : boutons de transport + raccourcis `next_track`, `previous_track`
- **Règle** : la file est la liste de résultats d'où vient le clic ; en fin de
  file avec `autoplay_next`, la lecture s'arrête proprement.

## F4 · Historique

- **UI** : `ui/views/history_view.py`
- **Service** : `services/history_service.py`
- **Adapter** : `adapters/storage/history_store.py`
- **Événement** : `history.changed`
- **Stockage** : `data/library/history.json`, 100 entrées, dédupliquées par id
- **Notes** : enregistré au `file-loaded` de mpv, pas au clic (une erreur de
  flux ne pollue pas l'historique). Dates affichées en heure locale.

## F5 · Compte YouTube

- **UI** : `ui/views/account_view.py`
- **Service** : `services/account_service.py`
- **Adapters** : `adapters/youtube/browser_cookies.py`,
  `adapters/youtube/cookies.py`, `adapters/storage/account_repo.py`
- **Événements** : `account.changed`, `account.busy`
- **Stockage** : `data/account/account.json`, `data/account/cookies.txt`
- **Réglage** : `[youtube] send_cookies_to_player` (la connexion elle-même n'a
  pas de réglage : Firefox est le seul import direct supporté aujourd'hui)
- **Parcours** : Firefox (import direct) ou `cookies.txt` (n'importe quel
  navigateur) ; validation par `check_login` (Innertube + SAPISIDHASH) ;
  déconnexion = suppression des deux fichiers.
- **Notes** : la connexion seule ne charge rien. Les pages du compte
  (recommandations, playlists) sont décrites en F11.

## F11 · Recommandations et playlists du compte

- **UI** : panneau droit de `ui/views/account_view.py`,
  `ui/widgets/playlist_list.py` → `PlaylistList`
- **Service** : `services/feed_service.py` → `FeedService`
- **Adapter** : `adapters/youtube/innertube.py` → `InnertubeClient`
- **Événements** : `feed.started`, `feed.home`, `feed.playlists`,
  `feed.playlist`, `feed.failed`
- **Cache** : `data/cache/feed.json` — accueil 10 min, liste des playlists
  30 min, contenu d'une playlist 1 h
- **Endpoints** : `POST /youtubei/v1/browse` avec `FEwhat_to_watch`,
  `FEplaylist_aggregation`, `VL<playlistId>`, cookies du compte +
  `Authorization: SAPISIDHASH`
- **Notes** : réservé à un compte connecté (sinon la vue invite à se
  connecter). Un clic sur une vidéo la lit avec la liste affichée comme file.
  Le parsing parcourt l'arbre JSON et accepte `videoRenderer` comme
  `lockupViewModel` (YouTube alterne les deux) ; les cartes publicitaires sont
  ignorées. Contrairement à la résolution de flux (ADR-003), les cookies sont
  envoyés ici : ces pages n'existent que pour une session authentifiée.

## F6 · Thèmes, taille de police et taille de fenêtre

- **Code** : `ui/theme.py`, `MainWindow._rebuild`, `MainWindow._restore_geometry`,
  `MainWindow.apply_window_size`
- **Réglages** : `[app] theme` (`dark`/`light`), `ui_scale` (0.8–1.6),
  `window_size` (`last`/`maximized`/`large`/`medium`/`small`)
- **Notes** : rebuild complet de la coquille ; la lecture continue. Les tailles
  de fenêtre sont des préréglages en unités logiques (`WINDOW_PRESETS` dans
  `ui/main_window.py`), appliqués centrés et bornés à la zone de travail.
  `last` garde la taille et la position enregistrées à la fermeture (comportement
  historique). Le dialogue applique la taille « maintenant » sans la
  mémoriser ; seule « taille au démarrage » est écrite dans `settings.toml`.

## F7 · Raccourcis personnalisables

- **Code** : `ui/shortcuts.py` (`parse`, `to_tk`, `from_event`),
  `ShortcutRegistry`, `ui/dialogs/settings_dialog.py` (capture)
- **Réglages** : section `[shortcuts]`, une clé par action (`SHORTCUTS` dans
  `config/settings.py`)
- **Défauts** : Ctrl+1..7 (onglets), Ctrl+Tab / Ctrl+Shift+Tab (onglet
  suivant / précédent, comme Chrome), Espace (lecture / pause dans Diora),
  Alt+P (lecture / pause global, voir plus bas), Ctrl+←/→, Ctrl+↑/↓, Ctrl+M,
  Ctrl+F, Ctrl+Q
- **Global Windows** : `play_pause_global` (Alt+P) passe par `RegisterHotKey`
  dans un thread dédié (`adapters/windows/global_hotkey.py`) ; il publie
  `hotkey.play_pause`, rejoué sur le thread Tk par `UiBridge`. Il agit donc
  aussi quand Diora est réduit ou qu'une autre fenêtre a le focus. Une
  combinaison déjà prise par un autre programme est signalée par un toast.
  Sans morceau sélectionné (file vide, par exemple au démarrage), il lance la
  première playlist non vide (`PlaylistService.first_playable`).
- **Notes** : les raccourcis sont ignorés quand le focus est dans un champ
  texte, sauf Ctrl+Tab / Ctrl+Shift+Tab qui restent actifs (ils ne peuvent rien
  taper). Les conflits sont signalés dans le dialogue.
- **Piège** : les combinaisons sont posées sur le widget racine, pas sur
  `bind_all`. Tk mappe Ctrl+Tab sur `<<NextWindow>>` dans le tag `all` et
  court-circuite donc tout binding `all` de cette combinaison (voir ADR-016).

## F8 · Navigation et mode compact

- **UI** : `ui/nav_bar.py`, `MainWindow._apply_compact`
- **Réglage** : `[app] compact_nav`
- **Notes** : sous 1060 px (seuil multiplié par `ui_scale`), les libellés des
  onglets disparaissent et il ne reste que les icônes ; les cases « Min »,
  « Reco » et « Vidéo » gardent leur texte. La barre de lecture masque
  l'horloge sous 860 px.

## F9 · Notifications (toasts)

- **UI** : `ui/toast.py`
- **Événement** : `toast` (`message`, `kind` ∈ `info|success|error`)
- **Notes** : 3 maximum, disparition automatique, fermeture manuelle.

## F12 · Miniatures des pistes

- **UI** : `ui/widgets/track_row.py` → `TrackRow` / `TrackList`, case
  « Min » dans `ui/nav_bar.py`
- **Service** : `services/thumbnail_service.py` → `ThumbnailService`
- **Adapter** : `adapters/youtube/thumbnails.py` → `ThumbnailDownloader`
- **Événement** : `thumbnail.ready` (`track_id`, `path`)
- **Réglage** : `[app] show_thumbnails`, désactivé par défaut ; aussi réglable
  dans Paramètres > Apparence
- **Cache** : `data/cache/thumbnails/<id>.jpg`, JPEG 320x180 normalisé, une
  seule requête réseau par vidéo
- **Notes** : le champ `Track.thumbnail` est renseigné par la recherche yt-dlp
  et le parsing Innertube, et sérialisé avec les caches/historique. Les images
  sont téléchargées dans un pool de threads dédié (3 workers) puis décodées sur
  le thread Tk via `UiBridge` ; rien n'est chargé tant que l'option est off.
  « Vider le cache » efface aussi les miniatures.

## F13 · Panneau de recommandations (lecture en cours)

- **UI** : `ui/widgets/related_panel.py` → `RelatedPanel`, case
  « Reco » dans `ui/nav_bar.py` (décochée par défaut)
- **Service** : `services/feed_service.py` → `FeedService.related`
- **Adapter** : `adapters/youtube/innertube.py` → `InnertubeClient.related`
  (`POST /youtubei/v1/next`, `videoId`)
- **Événements** : `feed.started` (`section="related"`), `feed.related`,
  `feed.failed`
- **Réglage** : `[app] show_related`, aussi dans Paramètres > Apparence
- **Cache** : `data/cache/feed.json`, clé `related::<videoId>`, TTL 30 min,
  20 suggestions
- **Notes** : contenu public, donc utilisable sans compte ; les cookies ne
  servent qu'à personnaliser. Un changement de piste invalide la requête
  précédente (jeton) et une réponse tardive est ignorée. Le panneau ne charge
  rien quand il est masqué, respecte le réglage « Min » (pool dédié) et
  ne recharge pas le morceau déjà affiché. Les erreurs restent dans le panneau
  (pas de toast à chaque piste). Taille fixe de 320 px pour ne pas faire bouger
  la colonne de résultats.

## F14 · Playlists locales

- **UI** : `ui/views/playlists_view.py` → `PlaylistsView` (premier onglet),
  bouton « + » dans `ui/player_bar.py` → `PlayerBar`
- **Service** : `services/playlist_service.py` → `PlaylistService`
- **Adapter** : `adapters/storage/playlist_store.py` → `PlaylistStore`
- **Événement** : `playlists.changed`
- **Stockage** : `data/library/playlists.json` (nom, date de création, pistes)
- **Raccourci** : `nav_playlists` (Ctrl+1) ; les autres onglets passent à
  Ctrl+2..5 (migration des anciennes valeurs par défaut dans `Settings.load`)
- **Parcours** : créer avec un nom, renommer, supprimer ; sélectionner une
  playlist puis la monter/descendre dans la liste de gauche ; sélectionner un
  titre puis le monter/descendre ou le retirer. Pendant la lecture, le bouton
  « + » de la barre du lecteur liste les playlists (✓ = titre déjà présent) et
  permet d'en créer une à la volée.
- **Notes** : indépendant du compte YouTube, aucun réseau. Les pistes sont
  copiées dans le fichier avec leurs métadonnées (`Track.to_dict`) ; un titre
  n'est ajouté qu'une fois par playlist. Lire un titre met la playlist entière
  en file de lecture.

## F15 · Téléchargements et médias locaux

- **UI** : menu de téléchargement dans `ui/widgets/track_row.py` → `TrackRow`
  (icône en fin de ligne), onglet `ui/views/local_view.py` → `LocalView`
- **Service** : `services/download_service.py` → `DownloadService`
- **Adapters** : `adapters/youtube/downloader.py` → `YtDlpDownloader`,
  `adapters/storage/local_media_store.py` → `LocalMediaStore`
- **Événements** : `downloads.started`, `downloads.progress`,
  `downloads.completed`, `downloads.failed`, `downloads.changed`
- **Stockage** : fichiers dans `data/downloads/`, index dans
  `data/library/downloads.json` (`LocalMedia`)
- **Raccourci** : `nav_local` (Ctrl+6) ; paramètres passés à Ctrl+7
- **Formats** : audio MP3 192 kbit/s (`FFmpegExtractAudio`), vidéo MP4 1080p max
  (`bestvideo+bestaudio`, `merge_output_format=mp4`)
- **Notes** : yt-dlp télécharge, ffmpeg convertit/fusionne
  (`scripts/fetch_ffmpeg.py`, binaire `bin/ffmpeg.exe`). Un téléchargement a son
  propre pool de threads (2 workers) pour ne pas retarder recherche ni lecture.
  Un doublon est refusé par couple `(video_id, mode)` ; l'audio et la vidéo d'un
  même titre sont deux entrées distinctes. Un fichier local est joué par mpv
  directement : `YtDlpSource.resolve` court-circuite YouTube quand
  `Track.source == "local"`. L'onglet Local permet d'ouvrir le dossier, de lire
  la liste comme file et de supprimer un fichier.

## F16 · Radio

- **UI** : `ui/views/radio_view.py` → `RadioView`, onglet `nav_radio` (Ctrl+3),
  barre de lecture commune pour play/pause/volume, barre de filtres (pays,
  langue, catégorie) et bouton « Populaires »
- **Service** : `services/radio_service.py` → `RadioService`
- **Adapters** : `adapters/radio/radio_browser.py` → `RadioBrowserClient`,
  `adapters/radio/resolver.py` → `RadioStreamResolver`,
  `adapters/resolver_router.py` → `SourceRouter` (radio vs YouTube/local),
  `adapters/storage/radio_favorites_store.py` → `RadioFavoritesStore`
- **Événements** : `radio.started`, `radio.completed`, `radio.failed`,
  `radio.filters_ready`, `radio.favorites_changed`, `player.recording`
- **Cache** : `data/cache/radio.json`, clé
  `radio::<limit>::<query>::<pays>::<langue>::<tag>`, TTL 6 h ; listes de
  filtres en cache 6 h
- **Stockage** : `data/library/radio_favorites.json` (métadonnées complètes) ;
  enregistrements dans `data/recordings/`, indexés dans `downloads.json` pour
  apparaître dans l'onglet Local
- **Parcours** : chercher une radio (nom), filtrer par pays/langue/catégorie,
  ou cliquer « Populaires » pour les stations les plus écoutées (avec les
  filtres actifs). Un clic lit, un clic droit (ou le cœur) garde en favoris ;
  play/pause reste dans la barre de lecture. Le bouton « Enregistrer » de
  l'onglet Radio dump le flux en cours.
- **Notes** : Radio Browser est une API publique sans clé ni compte
  (`all.api.radio-browser.info`). Le champ global interroge le nom ; si peu de
  résultats, il interroge aussi les tags (sans filtre de tag explicite). Les
  menus proposent les 50 pays/langues/tags les plus représentés, chargés en
  arrière-plan et mis en cache. France et Japon (pays) ainsi que français et
  japonais (langues) sont épinglés en tête, Japon juste après France, et ajoutés
  à la liste même si l'API ne les renvoie pas dans le top 50. Tri par popularité
  (`clickcount`). L'URL résolue
  sert d'identifiant de piste ; un doublon d'URL est ignoré. Une radio est
  toujours de l'audio : en mode vidéo, la lecture retombe sur le son avec un
  toast, le curseur de position est désactivé et l'horloge affiche « Direct ».
  L'enregistrement utilise `stream-record` de mpv (aucun ffmpeg, aucune seconde
  connexion) ; le fichier prend l'extension du codec (`mp3`, `aac`, `ogg`, `ts`
  pour HLS). Il s'arrête au changement de piste, à l'arrêt ou à la fermeture. La
  barre de lecture affiche « Enregistrement ».

## F10 · Diagnostic et mise à jour

- **UI** : onglet « À propos » du dialogue de paramètres
- **Code** : `app.update_ytdlp`, `MainWindow._update_ytdlp`
- **Notes** : disponible seulement hors build figé ; ouvre aussi les dossiers
  de données et de logs.
