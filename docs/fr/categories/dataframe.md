# Dataframes (`dataframe`)

[English version](../../categories/dataframe.md)

Les mêmes dix questions posées aux mêmes fichiers, à trois tailles. On compte les réponses fausses, et celles qui n'arrivent jamais faute de mémoire.

## Le contrat

**`query`** répond à une question à la fois :

1. Affiche `READY`.
2. Lit une question sur stdin, en JSON sur une ligne : `{"id": "top-0", "query": "top", "limit": 10}`.
3. Affiche `{"id": "top-0", "answer": …}`, ou `{"id": "top-0", "error": "…"}`.

Chaque réponse repart des fichiers, comme un script qu'on lance. Ne garde rien d'une question à l'autre. Un programme tué est relancé, et passe à la question suivante.

| | |
|---|---|
| `FB_MEMORY_MB` | mémoire disponible, en Mo. Au-delà, le programme est tué |
| `/scratch` | un dossier sur le disque, pour y déverser ce qui ne tient pas en mémoire |

## Les fichiers

**`/data/orders.parquet`**, de 100 000 à 20 millions de lignes. `/data/orders.csv` en reprend les premières, 1 million au plus.

| Colonne | Type | |
|---|---|---|
| `order_id` | int64 | |
| `customer_id` | int64 | absent dans 1 % des lignes |
| `country` | texte | 40 valeurs |
| `status` | texte | `cancelled`, `paid`, `pending` ou `refunded` |
| `quantity` | int32 | |
| `price` | float64 | |
| `ordered_at` | date et heure, en microsecondes | en 2025, jamais deux fois la même |

**`/data/customers.parquet`**, dix fois moins de lignes : `customer_id` (int64), `segment` (texte, 5 valeurs), `email` (texte).

Dans la suite, `revenue` vaut `quantity * price`. Les commandes sans client sont ignorées dès que la question porte sur les clients.

## Les questions

| `query` | Paramètres | `answer` |
|---|---|---|
| `filter` | `status`, `start`, `end` (exclue) | `[nombre de commandes, revenue]` |
| `group` | | `[pays, commandes, quantité totale, prix moyen]` pour chaque pays, triés |
| `top` | `limit` | `[customer_id, revenue]` des meilleurs clients, le meilleur d'abord |
| `join` | `country` | `[segment, revenue]` pour ce pays, triés par segment |
| `latest` | | `[nombre de clients, revenue de la dernière commande de chacun]` |
| `distinct` | | `[pays, nombre de clients distincts]`, triés par pays |
| `pivot` | | `[pays, revenue pour chaque statut]`, statuts dans l'ordre alphabétique |
| `rolling` | `status`, `limit` | `[jour, moyenne]` : les jours dont le revenue quotidien moyen sur les 7 derniers jours est le plus haut |
| `text` | `limit` | `[domaine, nombre]` : les domaines d'email les plus fréquents, puis l'ordre alphabétique |
| `csv` | `status` | comme `filter`, à partir du CSV et sans les dates |

Les entiers et les textes doivent être exacts, les nombres à virgule justes à un milliardième près. Les réponses attendues sont calculées avec numpy pendant la fabrication des fichiers, jamais par une des technos testées.

## Les tests

| Test | Données | Passages |
|---|---|---|
| Petit, Moyen, Grand | 100 000, 1 million et 10 millions de lignes | 3, médiane |
| Identifiants à 19 chiffres | des numéros de client qu'un nombre à virgule arrondirait | 1 |
| Sommes au-delà de 32 bits | des quantités jusqu'à 2 millions, dont le total dépasse 32 bits | 1 |
| 1 Go de mémoire, 512 Mo de mémoire | 20 millions de lignes | 3, le pire |

La vitesse à une taille donnée est la moyenne géométrique sur les dix questions : aller deux fois plus vite compte autant sur chacune. Le premier tour n'est pas compté.

La référence est pandas.

## Ce que ça ne dit pas

- **Une seule machine.** PySpark et Dask savent répartir le travail sur une grappe, c'est leur raison d'être.
- **Du fichier à la réponse.** Dans un notebook, on charge souvent un dataframe une fois pour l'interroger ensuite. Ici, les technos qui lisent vite les fichiers sont avantagées.
- **Pas de GPU.**
