# Diora

Lecteur audio YouTube pour Windows : recherche, lecture **sans publicité**, en
arrière-plan, avec une interface compacte, un thème sombre ou clair et des
raccourcis clavier personnalisables.

Diora lit uniquement l'audio : la fenêtre peut être réduite ou masquée, la
musique continue, et l'application reste légère (environ 100 à 150 Mo de RAM au
total, dont mpv).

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
| Compte YouTube | Import des cookies de Firefox (ou d'un `cookies.txt`), session conservée entre les lancements, déconnexion |
| Personnalisation | Thème sombre/clair, taille de police, volume, qualité, raccourcis |
| Raccourcis | Ctrl+1…4 comme Chrome, espace, flèches, tout est modifiable |

Non inclus pour l'instant (prévu) : playlists enregistrées, radio, résumé de
vidéos via OpenRouter, téléchargement de vidéos.

---

## Installation

Pré-requis : Windows 10/11, [uv](https://docs.astral.sh/uv/), Python 3.11 ou plus.

```bat
dev.bat
```

`dev.bat` installe les dépendances (`uv sync`), télécharge `mpv.exe` dans `bin/`
s'il est absent, puis lance l'application.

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

- **Ctrl+1** Recherche · **Ctrl+2** Historique · **Ctrl+3** Compte · **Ctrl+4** Paramètres
- **Espace** lecture / pause
- **Ctrl+← / Ctrl+→** piste précédente / suivante
- **← / →** reculer / avancer de quelques secondes
- **Ctrl+↑ / Ctrl+↓** volume, **Ctrl+M** muet
- **Ctrl+F** aller à la recherche, **Ctrl+Q** quitter

Dans la liste de résultats : flèches haut/bas pour choisir, **Entrée** pour
lire. Un clic sur une ligne la lit immédiatement.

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

---

## Dossier `data/`

```
data/
├─ settings.toml          préférences et raccourcis
├─ cache/                 recherches et URL de flux (renouvelables)
├─ library/history.json   historique d'écoute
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
| « YouTube demande une vérification » | anti-robot / IP | Réessayer plus tard, ou importer les cookies du compte |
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
