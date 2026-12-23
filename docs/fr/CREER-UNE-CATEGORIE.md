# Créer une catégorie

[English version](../CREATE-A-CATEGORY.md)

Une catégorie, c'est une famille de technos qu'on peut soumettre au même test : stockage clé-valeur, verrou distribué, recherche de texte, lecteur de JSON… Contrairement à une techno, elle s'ajoute dans ce dépôt, par une pull request.

Tu ne touches ni au cœur, ni au site, ni au rapport, ni à la réception des résultats. Ils lisent ce que ta catégorie déclare.

## 1. Se poser trois questions

1. **Quelle est l'unité de travail ?** Une écriture, un document, une requête…
2. **Quelle promesse peut être rompue ?** Et comment le banc s'en aperçoit-il sans croire la techno sur parole ?
3. **Quels programmes l'auteur doit-il écrire ?** Le moins possible, et avec un dialogue d'une ligne de texte par échange.

Si la deuxième n'a pas de réponse nette, la catégorie donnera un classement de vitesse de plus. Il y en a déjà beaucoup.

## 2. Le dossier

```
faultboard/categories/<id>/
├── __init__.py        # se termine par CATEGORY = MaCategorie()
└── scenarios/*.toml   # un fichier par test
adapters/<id>/<techno>/  # au moins la techno de référence
docs/categories/<id>.md  # le contrat, pour les auteurs, en anglais (et en français dans docs/fr/)
```

Le dossier est détecté tout seul.

## 3. Le code

Deux classes, décrites dans [`faultboard/category.py`](../../faultboard/category.py) :

- **`Category`** déclare le nom, l'unité, les rôles, les promesses, les chiffres, les anomalies et les critères de classement. `kept()` dit si une promesse est tenue.
- **`Workload`** envoie le travail (`issue`), reçoit les réponses (`on_line`), dit quand tout est arrivé (`settled`) et fait les comptes (`outcome`). `verify` permet un contrôle final, comme tout relire.

Par défaut, le cœur envoie le travail au rythme de chaque test et déclenche la panne. Une charge qui a son propre déroulement met `paced = False` et écrit `play()`.

Si un programme différent par auteur faussait la comparaison, ta catégorie peut le fournir elle-même avec un `Tool` : un client qui mesure, une dépendance, ou un générateur de données. L'auteur écrit alors moins de code, voire rien d'autre que son service.

Pour un chiffre qui dépend de la vitesse de la machine, garde `ranked_by="ratio"`. Pour un taux d'erreur ou un rappel, mets `ranked_by="value"`.

Tout texte affiché existe en anglais et en français : `both("Task queues", "Files de tâches")`.

Des exemples très différents :

- [`faultboard/categories/queue`](../../faultboard/categories/queue) : deux programmes, un flux continu.
- [`faultboard/categories/rest`](../../faultboard/categories/rest) : l'auteur ne fournit qu'un service. La catégorie apporte le client et la dépendance.
- [`faultboard/categories/dataframe`](../../faultboard/categories/dataframe) : une librairie, sans serveur. La catégorie fabrique les données et connaît les réponses.
- [`tests/mini_kv`](../../tests/mini_kv) : un seul programme, des questions et des réponses, puis une relecture de tout. Une centaine de lignes en tout.

## 4. Un test

```toml
id = "serveur-tue"
title.en = "Server killed"
title.fr = "Serveur tué"
description.en = "The server is killed, then restarted one second later. Everything is read back at the end."
description.fr = "Le serveur est tué puis relancé une seconde plus tard. Tout est relu à la fin."
kind = "fault"                # "measure" pour la vitesse, "trial" pour des conditions difficiles du début à la fin
units = 400                   # quantité de travail
rate = 200                    # par seconde ; sans cette ligne, tout part d'un coup
fault = "service_kill"        # voir la liste dans METHODE.md
at_unit = 200                 # la panne commence après la 200e unité
duration = 1
```

Un test de type `trial` n'a pas de panne : il vérifie la promesse avec, par exemple, peu de mémoire (`memory = "512m"`) ou ce que fait `play()`.

Les autres champs sont dans [`faultboard/scenario.py`](../../faultboard/scenario.py).

## 5. Vérifier que le test sert à quelque chose

Avant de publier, mesure une techno que tu sais fragile, par exemple avec sa sauvegarde sur disque coupée. Si elle passe partout, c'est ton test qui est trop doux.

Certains défauts sont aussi hors de portée du banc actuel : il ne fait tourner qu'une machine, et ne sait pas encore donner un GPU à un conteneur.
