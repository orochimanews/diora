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
| `data/cache/streams.json` | `TtlCache` | id vidéo → URL + headers, TTL 5 h | oui |
| `data/cache/ytdlp/` | yt-dlp | cache joueur interne | oui |
| `data/library/history.json` | `HistoryStore` | 100 dernières écoutes | oui |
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
(`youtube` pour l'instant), `thumbnail`. L'URL de lecture n'est **pas** dans le
modèle : elle expire, elle vit dans le cache de flux.

`PlaybackState` : `status` (`idle|loading|playing|paused|error`), `track`,
`position`, `duration`, `volume`, `muted`, `error`.

`AccountInfo` : `connected`, `display_name`, `browser`, `imported_at`,
`cookie_count`.

## Migration

Pas de version de schéma nécessaire aujourd'hui : les champs manquants prennent
leur valeur par défaut (`Settings._coerce`, `Track.from_dict`). Si un format
change de façon incompatible, ajouter un `version` racine et une fonction de
migration dans le module de stockage concerné.
