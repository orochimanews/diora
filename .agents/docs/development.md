# Développement

## Mise en route

```bat
uv sync
uv run python scripts/fetch_mpv.py
uv run python -m diora --debug
```

`bin/mpv.exe` (121 Mo) et `data/` sont ignorés par git : un clone neuf doit
lancer `fetch_mpv.py` (fait automatiquement par `dev.bat`).

## Tests

```bat
uv run pytest -q                 :: unitaires, aucun réseau
uv run pytest -q -m network      :: recherche + résolution réelles
uv run ruff check src tests
```

Les tests réseau sont opt-in car ils dépendent de YouTube et peuvent échouer
pour des raisons externes (anti-robot, SABR). Un test réseau qui échoue n'est
pas forcément un bug Diora : vérifier la version de yt-dlp avant de chercher.

## Vérifier l'UI sans cliquer

```bat
uv run python -m diora --selftest
```

Écrit 12 captures dans `data/_selftest/` (playlists, recherche, radio,
historique, compte, local, onglets des paramètres, recherche claire) puis
quitte. Utile pour valider un changement de layout sans lancer l'app à la main.
Le détail est dans `.agents/skills/ui-selftest.md`.

## Conventions

- Une fonction = un rôle ; paramètres explicites plutôt que globales.
- Les adapters traduisent les exceptions techniques en `DioraError`.
- Les services publient des événements ; ils ne retournent pas de valeurs à
  l'UI pour les actions asynchrones.
- Les vues lisent l'état courant à la construction (elles sont reconstruites au
  changement de thème).
- Pas de dépendance nouvelle sans justifier : chaque paquet ajouté est un coût
  de maintenance et de packaging.

## Ajouter un adapter

1. Créer `src/diora/adapters/<domaine>/<nom>.py`.
2. Implémenter le `Protocol` de `domain/ports.py`.
3. Instancier dans `app.py::build_context`.
4. Ajouter un test avec un double (fake) et, si pertinent, un test `network`.

## Déboguer

- Logs applicatifs : `data/logs/diora.log` (rotation 2 Mo × 3).
- Sortie mpv : `data/logs/mpv.log`.
- `--debug` passe le logger en DEBUG (yt-dlp devient plus bavard).
- IPC mpv : `mpv.exe --input-ipc-server=...` puis envoyer
  `{"command":["get_property","path"]}` sur le pipe.

## Pièges rencontrés

- `CTkFrame` + enfants `tk` : toujours passer `bg=` explicitement, sinon fond
  blanc/gris par défaut.
- `pack(in_=...)` pour placer un widget créé chez un parent dans un sous-frame :
  fonctionne, mais ne pas mélanger `pack` et `grid` dans le **même** parent.
- `root.bind_all` capture aussi la saisie : `is_text_input(event.widget)` protège
  les champs.
- `sun-valley` / thèmes CTk 5.x : inutiles, le thème est codé dans `ui/theme.py`.
