# Skill — vérifier l'UI sans interaction

Objectif : valider un changement visuel (couleurs, alignement, débordement,
thème clair) sans cliquer dans l'application.

## Procédure

```bat
uv run python -m diora --selftest
```

Génère dans `data/_selftest/` :

| Fichier | Écran |
|---|---|
| `01_playlists_dark.png` | playlists locales (onglet d'accueil) |
| `02_search_dark.png` | recherche, thème sombre |
| `03_radio_dark.png` | radio |
| `04_history_dark.png` | historique |
| `05_account_dark.png` | compte |
| `06_local_dark.png` | médias téléchargés |
| `07a…07e_*.png` | dialogue de paramètres, un onglet par capture |
| `08_search_light.png` | recherche, thème clair |

Ouvrir les images et vérifier :

1. aucun texte coupé horizontalement ni barre de défilement horizontale ;
2. contraste suffisant (pas de gris sur gris) ;
3. les icônes sont les bonnes (pas de carré vide = glyphe absent de
   Segoe MDL2 Assets) ;
4. la barre de lecture reste visible et lisible ;
5. en thème clair, tous les fonds ont suivi (pas de zone blanche sur blanc).

## Astuce

Pour tester un écran précis, ajouter un `snap("nom")` dans
`__main__._run_selftest`. Pour tester une largeur donnée, modifier
`window.root.geometry("820x600")` avant la capture.

## Nettoyage

`data/_selftest/` est ignoré par git (sous `data/`). Supprimer le dossier après
vérification.
