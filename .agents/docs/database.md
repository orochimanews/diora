# Données et stockage

Aucune base de données. Deux formats seulement : **TOML** pour la configuration
humaine, **JSON** pour les données applicatives.

Tout est sous `data/` (surchargeable par `DIORA_DATA_DIR`), jamais dans
`%APPDATA%`, pour que la version dev et l'exe partagent le même état.

## Fichiers

| Chemin | Écrit par | Contenu | Perte acceptable |
|---|---|---|---|
| `data/settings.toml` | `Settings.save` | préférences + raccourcis, commenté | non (régénéré avec les défauts) |
| `data/cache/search.json` | `TtlCache` | requêtes → résultats, TTL 6 h | oui |
| `data/cache/radio.json` | `TtlCache` | requêtes radio + listes de filtres (6 h) | oui |
| `data/cache/streams.json` | `TtlCache` | id vidéo → URL + headers, TTL 5 h | oui |
| `data/cache/ytdlp/` | yt-dlp | cache joueur interne | oui |
| `data/library/history.json` | `HistoryStore` | 100 dernières écoutes | oui |
| `data/library/playlists.json` | `PlaylistStore` | playlists locales + leurs pistes | non |
| `data/library/radio_favorites.json` | `RadioFavoritesStore` | radios favorites et leurs métadonnées | non |
| `data/library/downloads.json` | `LocalMediaStore` | index des médias téléchargés et des radios enregistrées | oui (les fichiers restent sur le disque) |
| `data/downloads/` | `YtDlpDownloader` | fichiers MP3 et MP4 enregistrés | non |
| `data/recordings/` | mpv (`stream-record`) | flux radio enregistrés (MP3, AAC, OGG, TS), indexés dans `downloads.json` | non |
| `data/account/account.json` | `FileAccountRepository` | nom, date d'import, nb de cookies | oui |
| `data/account/cookies.txt` | idem | cookies Netscape (secret) | oui |
| `data/logs/diora.log` | logging | rotation 2 Mo × 3 | oui |
| `data/logs/mpv.log` | mpv stderr | diagnostics lecteur | oui |

`data/` est dans `.gitignore` ; les cookies ne doivent **jamais** être commités.

## Écritures

- JSON : `JsonStore.write` écrit un fichier temporaire puis `os.replace`
  (atomique). Un fichier corrompu est renommé en `*.broken`, l'app démarre avec
  les valeurs par défaut.
- TOML : même stratégie (`settings.toml.tmp` → `replace`).
- Les clés inconnues de `settings.toml` sont **conservées** lors d'une
  sauvegarde par l'UI.

## Schéma des modèles

`Track` (immuable) : `id`, `title`, `channel`, `duration`, `source`
(`youtube`, `local` ou `radio`), `thumbnail`, `codec`. Pour une radio, `id` est
l'URL du flux et `codec` sert à choisir l'extension de l'enregistrement. L'URL
d'une vidéo YouTube n'est **pas** dans le modèle : elle expire, elle vit dans le
cache de flux.

`PlaybackState` : `status` (`idle|loading|playing|paused|error`), `track`,
`position`, `duration`, `volume`, `muted`, `error`.

`AccountInfo` : `connected`, `display_name`, `browser`, `imported_at`,
`cookie_count`.

`LocalPlaylist` : `id`, `name`, `tracks` (tuple de `Track`), `created_at`.
Sérialisé dans `data/library/playlists.json` ; une piste en double n'est pas
ajoutée.

`LocalMedia` : `path` (identité du fichier), `title`, `channel`, `duration`,
`thumbnail`, `mode` (`audio`/`video`), `size_bytes`, `created_at`, `video_id`
(identifiant YouTube d'origine, ou URL de la station pour un enregistrement
radio). `to_track()` produit une `Track` `source="local"` dont l'`id` est le
chemin du fichier.

Les radios favorites utilisent directement `Track` (`source="radio"`), avec les
métadonnées du catalogue dans `channel`/`thumbnail`. Une station n'apparaît
qu'une fois, par URL.

## Migration

Pas de version de schéma nécessaire aujourd'hui : les champs manquants prennent
leur valeur par défaut (`Settings._coerce`, `Track.from_dict`). Si un format
change de façon incompatible, ajouter un `version` racine et une fonction de
migration dans le module de stockage concerné.
