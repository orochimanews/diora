# AGENTS.md

Point d'entrée pour l'agent de développement. Lire ce fichier avant toute tâche
**difficile**. Documentation détaillée dans `.agents/docs/`.

## Le projet en 30 secondes

Diora : lecteur audio YouTube et radio desktop (Windows), Python 3.11, uv,
CustomTkinter. Les flux YouTube sont résolus par **yt-dlp**, les radios viennent
du catalogue public **Radio Browser** ; **mpv** lit tout (processus fils, IPC
JSON). Tout l'état tient dans `data/` (TOML/JSON). Pas de serveur, pas de base
de données, pas de port ouvert.

## Commandes

| But | Commande |
|---|---|
| Lancer | `dev.bat` ou `uv run python -m diora` |
| Tests | `uv run pytest -q` (ajouter `-m network` pour les tests réseau) |
| Lint | `uv run ruff check src tests` |
| Captures UI | `uv run python -m diora --selftest` → `data/_selftest/*.png` |
| Construire l'exe | `deploy.bat` |
| Télécharger mpv | `uv run python scripts/fetch_mpv.py` |

`bin/mpv.exe` et `data/` sont ignorés par git (binaires / données utilisateur).

## Règles non négociables

1. **Tk n'est pas thread-safe.** Aucun widget hors du thread principal. Les
   services publient sur `EventBus`, l'UI écoute via `UiBridge` (queue +
   `root.after`).
2. **Les cookies ne servent pas à lire.** `YtDlpSource.resolve()` n'envoie pas
   les cookies (option `send_cookies_to_player`, désactivée). Sinon YouTube
   renvoie des formats SABR et casse la lecture.
3. **Aucune couleur en dur** dans les widgets : `theme.c("accent")`.
4. **Aucun réglage factice.** Un paramètre ajouté dans `settings.py` doit
   modifier un comportement réel, sinon il ne va pas dans l'UI.
5. **Les erreurs des adaptateurs deviennent des `DioraError`** avec un message
   français affichable. Jamais de traceback dans l'UI.
6. **Fichiers courts.** Un fichier = une responsabilité. Si un fichier dépasse
   ~300 lignes, chercher quoi extraire.
7. **`.bat` en CRLF, ASCII pur**, pas de `& | < >`, pas d'accents, pas d'emoji.
8. Code et commentaires en **anglais** ; interface en **français** (accents OK).

## Carte du code

```
src/diora/
├─ __main__.py        CLI, .env, logging, --selftest
├─ app.py             composition root : construit les services (build_context)
├─ core/              errors, events (bus), tasks (threads), keycombos, logging
├─ config/            env.py, paths.py, settings.py (schéma + validation)
├─ domain/            models.py (Track, PlaybackState), ports.py (Protocols)
├─ services/          search, playback (machine à états), radio, account,
│                      playlists, downloads, history, hotkeys
├─ adapters/          youtube/ (yt-dlp, cookies), radio/ (Radio Browser),
│                      audio/ (mpv IPC), storage/ (JSON), windows/ (hotkeys)
└─ ui/                theme, icons, bridge, shortcuts, nav_bar, player_bar, views/, dialogs/, widgets/
```

Sens des dépendances : `ui → services → domain ← adapters`, et `app.py` relie le
tout. Un service ne connaît jamais un widget ; une vue ne connaît jamais yt-dlp.

## Ajouter une fonctionnalité : la recette

1. Lire `.agents/docs/features.md` et `architecture.md`.
2. Modèle dans `domain/models.py`, port dans `domain/ports.py` si un service
   externe est impliqué.
3. Implémentation dans `adapters/…`, cas d'usage dans `services/…`.
4. Événements publiés sur le bus, jamais d'appel direct UI → adapter.
5. Vue dans `ui/views/`, réutiliser `TrackList`, `ElidedLabel`, `IconButton`.
6. Câblage dans `app.py` (`build_context`) et `main_window.py`.
7. Test dans `tests/` (unitaire, sans réseau) + `--selftest` pour la capture.
8. Mettre à jour `features.md` et, si l'architecture bouge, `architecture.md`.

## Pièges connus

- **yt-dlp casse régulièrement** (SABR, PO tokens). Voir
  `.agents/skills/ytdlp-playback-debug.md`.
- **YouTube ne sert plus de flux muxé** : une vidéo = deux URLs DASH. mpv joue
  l'image et prend le son via `audio-files` (sinon « no audio or video data
  played »). Toute option vidéo de mpv est fixée au démarrage : changer de mode
  impose de recréer le process (`PlaybackService._drop_engine`).
- **Radio = flux direct** : `Track.id` est l'URL et `RadioStreamResolver` la
  renvoie telle quelle ; ne pas passer par yt-dlp. L'enregistrement est fait par
  mpv (`stream-record`) et le fichier n'est complété qu'à l'arrêt.
- **mpv `--wid`** : passer le handle d'un `tk.Frame`; mpv dessine dedans et suit
  les redimensionnements. Couper `--input-default-bindings` sinon mpv avale
  Espace et les flèches.
- **CTk 6.0** : `command` se déclenche au relâchement, un clic sur un autre
  widget retire le focus d'un `CTkEntry`.
- **Rebuild complet** de l'UI au changement de thème/échelle
  (`MainWindow._rebuild`) : destructif, mais évite les fuites de style.
- Les widgets `tk` purs (lignes de liste) doivent recevoir `bg` explicitement.
- `elided_label` mesure la police via `tkinter.font` ; ne pas changer la police
  sans passer par `Theme`.
