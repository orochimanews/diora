# Bugs connus et limites

## Limites assumées

| # | Sujet | Détail | Contournement |
|---|---|---|---|
| L1 | Vidéos privées / 18+ | Les cookies ne sont pas envoyés à la résolution (ADR-003) | Activer « Envoyer les cookies au lecteur » si ça fonctionne chez vous |
| L2 | Chrome/Edge/Brave | Cookies chiffrés, import direct impossible | Export `cookies.txt` |
| L3 | Nom du compte | YouTube n'expose pas toujours le nom dans le HTML | L'UI affiche « Compte YouTube connecté » |
| L4 | yt-dlp figé dans l'exe | Pas de mise à jour intégrée | Reconstruire l'exe |
| L5 | Une seule instance | Deux lancements = deux lecteurs | À ajouter (verrou de fichier) |
| L6 | Pas de touches multimédia | Les touches physiques lecture/pause du clavier ne sont pas mappées ; le raccourci global Alt+P, lui, fonctionne hors de l'app | Choisir une combinaison dans Paramètres > Raccourcis |
| L7 | Pas de reprise de lecture | Position non sauvegardée | À faire |

## Journal des bugs corrigés

### B-001 — Conflit de gestionnaires de géométrie dans les paramètres
`pack` et `grid` sur le même parent (`TclError: cannot use geometry manager`).
Corrigé en utilisant `pack` partout dans les onglets du dialogue.

### B-002 — Deadlock potentiel dans le reader mpv
Appeler `command_sync` depuis le handler d'événements bloque le thread qui doit
livrer la réponse. Règle : uniquement `command()` (asynchrone) dans le handler.

### B-003 — `ElidedLabel.set_weight` utilisait un attribut absent
`self._size_name` n'était pas stocké. Corrigé.

### B-004 — Named pipe Windows : lecture bloquante = écriture bloquée
Symptôme : Diora se fige au démarrage de mpv, `observe_property` bloque à
l'infini. Cause : un handle de named pipe *synchrone* sérialise les I/O ; un
`read()` en attente dans le thread lecteur empêche le `write()` du thread
appelant. Correctif : `PeekNamedPipe` + `sleep(10ms)` avant chaque lecture, et
fermeture du pipe après la mort du process. Voir `mpv_ipc._read_loop`.

### B-005 — YouTube ne publie plus `LOGGED_IN` dans le HTML
Symptôme : un compte réellement connecté était rapporté « non connecté ».
Cause : la page d'accueil 2026 ne contient plus ce drapeau. Correctif :
endpoint Innertube `account/account_menu` signé avec SAPISIDHASH.

### B-006 — Reparentage `pack(in_=...)` invisible avec CustomTkinter
Symptôme : les contrôles du dialogue de paramètres n'étaient pas dessinés.
Cause : combinaison fragile master/geometry container avec les widgets CTk.
Correctif : chaque ligne crée son contrôle directement dans son conteneur
(`_add_control` + factory).

### B-007 — Fenêtre qui grossit/rétrécit à chaque lancement
Symptôme : la taille enregistrée changeait à chaque démarrage, et la barre de
lecture sortait de l'écran. Cause : CTk multiplie `geometry()` par
`ui_scale × DPI`, alors que `winfo_width` renvoie des pixels physiques.
Correctif : stocker les tailles en unités logiques (`to_logical`) et clamper à
la zone de travail Win32 (`work_area`).

### B-008 — Clic sur le texte d'une ligne sans effet
Symptôme : cliquer la ligne fonctionnait, cliquer précisément sur le titre ne
faisait rien. Cause : `ElidedLabel` est un frame dont le `Label` interne couvre
toute la surface ; Tk ne propage pas les clics vers le parent.
Correctif : `ElidedLabel.bind_recursive` lie le frame *et* le label interne.
Règle générale : tout widget composite doit exposer ce genre de helper.

### B-009 — Le focus quittait le champ de recherche
Symptôme : après une recherche, taper une nouvelle requête ne faisait rien.
Cause : `focus_first()` volait le focus au profit de la liste.
Correctif : le champ garde le focus, `Flèche bas` entre dans la liste. Le
premier résultat est seulement sélectionné visuellement.

### B-010 — Clic sans effet dans le menu « Ajouter à une playlist »
Symptôme : le menu s'ouvrait, choisir une playlist le refermait, mais aucune
piste n'était ajoutée (pas de toast, playlist toujours vide). Cause : sur
Windows, Tk ne dispatche la commande de l'élément sélectionné qu'après le retour
de `tk_popup` ; détruire le `Menu` dans le `finally` annulait silencieusement cet
appel. Correctif : garder un seul menu en mémoire jusqu'au prochain ouvert, sans
le détruire après `tk_popup` (`PlayerBar._menu`). Vérifié avec un vrai clic
souris, pas seulement `menu.invoke()`.

## Comment signaler un bug dans ce fichier

Ajouter : symptôme observable, cause racine, correctif, test associé (le cas
échéant). Ne pas supprimer une entrée : la garder comme mémoire du projet.
