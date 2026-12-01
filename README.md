# Diora

Lecteur audio YouTube pour Windows : recherche, lecture **sans publicité**, en
arrière-plan, avec une interface compacte, un thème sombre ou clair et des
raccourcis clavier personnalisables.

Diora lit d'abord l'audio : la fenêtre peut être réduite ou masquée, la
musique continue, et l'application reste légère (environ 100 à 150 Mo de RAM au
total, dont mpv). Le mode vidéo et les téléchargements vidéo sont optionnels.

Application Windows uniquement : il n'y a pas de version web ou mobile. Le menu
se réduit en icônes sur une fenêtre étroite.

---

## Ce que fait Diora aujourd'hui

| Fonction | Détail |
|---|---|
| Recherche YouTube | Sans clé API, résultats en cache 6 h |
| Lecture audio sans pub | Le flux média est lu directement par mpv, pas dans le lecteur web |
| File de lecture | Piste suivante / précédente, enchaînement automatique |
| Historique | 100 dernières écoutes, stockées localement |
| Playlists locales | Créer, renommer, réordonner et supprimer des playlists, même sans compte |
| Radios | Recherche par nom, filtres pays/langue/catégorie, stations populaires, favoris, lecture et enregistrement |
| Téléchargements locaux | Enregistrer une piste en audio (MP3) ou en vidéo (MP4), puis la retrouver dans l'onglet Local |
| Compte YouTube | Import des cookies de Firefox (ou d'un `cookies.txt`), session conservée entre les lancements, déconnexion |
| Recommandations et playlists | Fil « Pour vous » personnalisé et playlists enregistrées du compte connecté, en lecture directe |
| Personnalisation | Thème sombre/clair, taille de police, volume, qualité, raccourcis |
| Raccourcis | Ctrl+1…7 comme Chrome, espace, flèches, tout est modifiable |

Non inclus pour l'instant (prévu) : résumé de vidéos via OpenRouter.

---

## Installation

Pré-requis : Windows 10/11, [uv](https://docs.astral.sh/uv/), Python 3.11 ou plus.

```bat
dev.bat
```

`dev.bat` installe les dépendances (`uv sync`), télécharge `mpv.exe` (et
`ffmpeg.exe` pour les téléchargements) dans `bin/` s'ils sont absents, puis
lance l'application.

Pour lancer à la main :

```bat
uv sync
uv run python -m diora
```

### Configuration

Copiez `.env.example` vers `.env` (déjà présent) et ajustez si besoin. Toutes les
valeurs sont optionnelles.

Les préférences vivent dans **`data/settings.toml`**, généré au premier
lancement, commenté et modifiable à la main (redémarrage nécessaire). Le même
fichier est utilisé par la version développement et par l'exécutable.

---

## Utilisation

- **Ctrl+1** Playlists · **Ctrl+2** Recherche · **Ctrl+3** Radio ·
  **Ctrl+4** Historique · **Ctrl+5** Compte · **Ctrl+6** Local ·
  **Ctrl+7** Paramètres
- **Ctrl+Tab / Ctrl+Shift+Tab** onglet suivant / précédent (comme Chrome)
- **Espace** lecture / pause
- **Alt+P** lecture / pause **même quand Diora est en arrière-plan**
  (raccourci global Windows)
- **Ctrl+← / Ctrl+→** piste précédente / suivante
- **← / →** reculer / avancer de quelques secondes
- **Ctrl+↑ / Ctrl+↓** volume, **Ctrl+M** muet
- **Ctrl+F** aller à la recherche, **Ctrl+Q** quitter

Dans la liste de résultats : flèches haut/bas pour choisir, **Entrée** pour
lire. Un clic sur une ligne la lit immédiatement.

### Playlists locales

L'onglet **Playlists** ne dépend pas du compte YouTube : les listes et leurs
titres sont enregistrés dans `data/library/playlists.json`.

- **+** crée une playlist ; le crayon la renomme, la croix la supprime.
- Sélectionnez un titre puis les flèches pour le monter ou le descendre ;
  la croix le retire de la playlist.
- Pendant la lecture, le **+** de la barre du lecteur ajoute le titre en cours à
  une playlist existante (une coche indique celles qui le contiennent déjà) ou
  en crée une.

Un clic sur un titre le lit et met toute la playlist en file de lecture.

### Radios

L'onglet **Radio** (Ctrl+3) cherche dans le catalogue public
[Radio Browser](https://www.radio-browser.info/) : aucun compte ni clé API.
Le champ de recherche reste global (nom de station). La barre de filtres permet
de préciser le **pays**, la **langue** et la **catégorie/tag** ; les menus
proposent les valeurs les plus représentées du catalogue, avec **France** puis
**Japon** en tête (et **Français** puis **Japonais** pour les langues). Le
bouton **Populaires** affiche les stations les plus écoutées, en conservant les
filtres actifs. Sans texte ni filtre, les stations populaires s'affichent à
l'ouverture de l'onglet.

Un clic sur une station l'écoute ; le cœur ou un clic droit l'ajoute aux
favoris. Les favoris sont enregistrés dans `data/library/radio_favorites.json`
et restent disponibles hors du catalogue.

La lecture utilise la même barre que le reste de l'application (Espace pour
pause, volume, piste suivante dans la liste). Un flux radio n'a pas de durée :
le curseur de position est désactivé et l'horloge affiche « Direct ».

Le bouton **● Enregistrer** de l'onglet Radio copie le flux en cours dans
`data/recordings/`, sans réencodage ni ffmpeg. Le fichier prend l'extension du
codec (`mp3`, `aac`, `ogg`, `.ts` pour HLS) et l'enregistrement s'arrête au
changement de station, à l'arrêt ou à la fermeture de Diora. Une fois terminé,
le fichier est indexé et apparaît aussi dans l'onglet **Local** ; l'icône
dossier de l'onglet Radio ouvre `data/recordings/`.

### Télécharger en local

Dans n'importe quelle liste (recherche, historique, playlists, compte,
recommandations), l'icône de téléchargement au bout d'une ligne propose deux
formats :

- **Audio (MP3)** : la piste est convertie en MP3 192 kbit/s ;
- **Vidéo (MP4)** : l'image et le son sont fusionnés jusqu'en 1080p.

Le fichier est enregistré dans `data/downloads/` et apparaît dans l'onglet
**Local** (Ctrl+6). Un clic le lit avec la liste locale comme file de lecture ;
l'icône dossier ouvre le dossier des téléchargements et la croix supprime le
fichier du disque. Un même titre peut être enregistré en audio et en vidéo.

Le téléchargement demande **ffmpeg** : `dev.bat` le télécharge dans `bin/` s'il
n'est trouvé ni dans `bin/` ni dans le `PATH` ; `deploy.bat` le prépare pour
l'exécutable. À la main :

```bat
uv run python scripts/fetch_ffmpeg.py
```

### Se connecter à YouTube

Onglet **Compte** :

1. **Firefox** : ouvrez YouTube dans Firefox, connectez-vous, puis cliquez
   « Se connecter ». Diora lit directement la base de cookies du navigateur
   (aucun mot de passe ne transite par Diora).
2. **Chrome / Edge / Brave** : ces navigateurs chiffrent leurs cookies depuis
   2024 (et les lient à l'application depuis la version 127). Exportez un
   fichier `cookies.txt` avec une extension de navigateur, puis utilisez
   « Importer cookies.txt ».

Les cookies sont stockés dans `data/account/cookies.txt`, jamais envoyés
ailleurs qu'à YouTube/Google, et supprimés à la déconnexion.

Une fois connecté, le panneau de droite de l'onglet **Compte** affiche :

- **Pour vous** : le fil de recommandations du compte (le vrai fil YouTube,
  pas une recherche générique) ;
- **Playlists** : vos playlists enregistrées, y compris « J'aime » et
  « À regarder plus tard ». Un clic sur une playlist affiche ses vidéos ; un
  clic sur une vidéo la lit et met la liste en file de lecture.

Le bouton ↻ actualise la page affichée. Ces deux pages passent par l'API
Innertube avec vos cookies (contrairement à la lecture, qui reste anonyme) et
sont mises en cache quelques minutes dans `data/cache/feed.json`.

---

## Dossier `data/`

```
data/
├─ settings.toml          préférences et raccourcis
├─ cache/                 recherches, flux et pages du compte (renouvelables)
├─ library/history.json   historique d'écoute
├─ library/playlists.json playlists locales et leurs titres
├─ library/radio_favorites.json radios favorites
├─ library/downloads.json index des médias téléchargés
├─ downloads/             fichiers audio (MP3) et vidéo (MP4) enregistrés
├─ recordings/            flux radio enregistrés
├─ account/               cookies + métadonnées du compte
└─ logs/                  diora.log, mpv.log
```

Tout est local. Sauvegarder `settings.toml` et `library/` suffit à retrouver son
environnement ; `cache/` est jetable.

---

## Construire l'exécutable

```bat
deploy.bat
```

Produit `dist/Diora/Diora.exe` et `Diora.lnk` à la racine. L'exe partage le même
dossier `data/` que la version développement.

---

## Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| « YouTube a changé son format de diffusion » | yt-dlp trop ancien | Paramètres → À propos → Mettre à jour yt-dlp, puis redémarrer |
| « Impossible de communiquer avec mpv » | `bin/mpv.exe` absent | `uv run python scripts/fetch_mpv.py` |
| « ffmpeg est introuvable » à l'enregistrement | ffmpeg absent du `PATH` et de `bin/` | `uv run python scripts/fetch_ffmpeg.py` |
| « YouTube demande une vérification » | anti-robot / IP | Réessayer plus tard, ou importer les cookies du compte |
| Une radio refuse de démarrer | flux coupé, URL changée ou station hors ligne | Essayer une autre station ; retirer puis rajouter le favori |
| Le fichier radio enregistré semble vide pendant la capture | mpv tamponne l'écriture | Attendre l'arrêt de l'enregistrement : le fichier est complété à ce moment |
| La lecture échoue après connexion | YouTube refuse les flux authentifiés (SABR) | Vérifier que « Envoyer les cookies au lecteur » est désactivé (par défaut) |
| Les cookies Firefox ne sont pas trouvés | Plusieurs profils | Ouvrir YouTube dans le profil voulu, relancer Diora |

Les journaux détaillés sont dans `data/logs/diora.log`.

---

## Notes techniques et légales

- YouTube interdit dans ses CGU l'extraction de flux et le contournement des
  publicités. Diora est prévu pour un usage personnel ; vous restez responsable
  de son utilisation.
- La lecture dépend de `yt-dlp` et des changements côté YouTube : c'est le point
  le plus fragile du projet, d'où le bouton de mise à jour.
