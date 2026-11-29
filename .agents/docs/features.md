# Fonctionnalités

Source de vérité : ce fichier décrit chaque fonctionnalité, son nom exact dans
le code, ses réglages et ses événements. **À mettre à jour à chaque ajout.**

---

## F1 · Recherche YouTube

- **UI** : `ui/views/search_view.py` → `SearchView`
- **Service** : `services/search_service.py` → `SearchService.search`
- **Adapter** : `adapters/youtube/ytdlp_client.py` → `YtDlpSource.search`
- **Événements** : `search.started`, `search.completed`, `search.failed`
- **Raccourci** : `focus_search` (Ctrl+F), onglet `nav_search` (Ctrl+1)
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
- **Cache de flux** : `data/cache/streams.json`, TTL 5 h
- **Notes** : mpv démarre au premier `play` (aucun processus au repos). Les
  cookies ne sont pas envoyés (ADR-003).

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

## F6 · Thèmes et taille de police

- **Code** : `ui/theme.py`, `MainWindow._rebuild`
- **Réglages** : `[app] theme` (`dark`/`light`), `ui_scale` (0.8–1.6)
- **Notes** : rebuild complet de la coquille ; la lecture continue.

## F7 · Raccourcis personnalisables

- **Code** : `ui/shortcuts.py` (`parse`, `to_tk`, `from_event`),
  `ShortcutRegistry`, `ui/dialogs/settings_dialog.py` (capture)
- **Réglages** : section `[shortcuts]`, une clé par action (`SHORTCUTS` dans
  `config/settings.py`)
- **Défauts** : Ctrl+1..4 comme Chrome, `space`, Ctrl+←/→, Ctrl+↑/↓, Ctrl+M,
  Ctrl+F, Ctrl+Q
- **Notes** : les raccourcis sont ignorés quand le focus est dans un champ
  texte. Les conflits sont signalés dans le dialogue.

## F8 · Navigation et mode compact

- **UI** : `ui/nav_bar.py`, `MainWindow._apply_compact`
- **Réglage** : `[app] compact_nav`
- **Notes** : sous 900 px, les libellés disparaissent et il ne reste que les
  icônes ; la barre de lecture masque l'horloge sous 860 px.

## F9 · Notifications (toasts)

- **UI** : `ui/toast.py`
- **Événement** : `toast` (`message`, `kind` ∈ `info|success|error`)
- **Notes** : 3 maximum, disparition automatique, fermeture manuelle.

## F10 · Diagnostic et mise à jour

- **UI** : onglet « À propos » du dialogue de paramètres
- **Code** : `app.update_ytdlp`, `MainWindow._update_ytdlp`
- **Notes** : disponible seulement hors build figé ; ouvre aussi les dossiers
  de données et de logs.
