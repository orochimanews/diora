# Skill — diagnostiquer une lecture YouTube cassée

Symptômes typiques : « Requested format is not available », HTTP 403, « Sign in
to confirm you're not a bot », lecture qui s'arrête après quelques secondes.

## Ordre d'investigation

1. **Version de yt-dlp** : `uv run python -c "import yt_dlp; print(yt_dlp.version.__version__)"`.
   Si la version date de plus de deux mois, mettre à jour d'abord :
   `uv sync --upgrade-package yt-dlp`.
2. **Reproduire hors UI** :
   ```bat
   uv run yt-dlp -f bestaudio -g "https://www.youtube.com/watch?v=ID"
   ```
   - succès → le problème est dans Diora (headers, URL expirée, cache) ;
   - échec → le problème est côté yt-dlp/YouTube.
3. **Tester sans cookies** : si la lecture ne marche que déconnecté, c'est le
   cas SABR/PO token (ADR-003). Vérifier
   `[youtube] send_cookies_to_player = false`.
4. **Cache de flux périmé** : `data/cache/streams.json` garde les URL 5 h.
   Supprimer le fichier force une nouvelle résolution.
5. **Logs mpv** : `data/logs/mpv.log` contient la raison exacte d'un `end-file`.
6. **`--debug`** : passe yt-dlp en verbeux dans `data/logs/diora.log`.

## Formes d'erreur et sens

| Message | Sens | Action |
|---|---|---|
| `Some web client https formats have been skipped… SABR` | format non téléchargeable | laisser yt-dlp choisir un autre client (défaut) |
| `requires a GVS PO Token` | client exigeant un token | ne pas forcer `player_client` |
| `Sign in to confirm you're not a bot` | blocage IP/session | cookies de compte, ou attendre |
| `HTTP Error 403` sur l'URL googlevideo | URL expirée ou IP changée | invalider le cache de flux |
| `Requested format is not available` | plus aucun format compatible | mettre à jour yt-dlp |

## Règle

Ne jamais « corriger » en forçant `player_client=android` ou `ios` : ces
contournements cassent vite et masquent la vraie cause. Préférer la mise à jour
de yt-dlp et le comportement par défaut.
