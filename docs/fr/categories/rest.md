# API REST (`rest`)

[English version](../../categories/rest.md)

La même petite API écrite avec chaque techno. Le banc fournit le client et le service dont ton API dépend : tu n'écris que l'API. Ton manifeste n'a pas de section `[adapter]`, seulement `[service]`.

## Le contrat

Ton service écoute sur le port indiqué dans le manifeste et répond à trois routes.

**`GET /health`** répond 200 dès que le service est prêt.

**`POST /orders`** valide une commande et répond 201 avec son total :

```json
{"customer": "c-42", "items": [{"sku": "sku-7", "quantity": 3, "price_cents": 1250}]}
```
```json
{"customer": "c-42", "count": 3, "total_cents": 3750}
```

| Champ | Règle |
|---|---|
| `customer` | texte, de 1 à 64 caractères |
| `items` | liste, de 1 à 100 éléments |
| `sku` | texte non vide |
| `quantity` | entier, de 1 à 1 000 |
| `price_cents` | entier, de 0 à 1 000 000 |

Tous les champs sont obligatoires. Le reste est refusé par une erreur 4xx, jamais 5xx. `check` envoie 20 sortes de commandes invalides.

**`GET /products/{id}`** va chercher le produit chez un autre service, à `$FB_UPSTREAM/products/{id}`, et ajoute le prix avec 20 % de taxe :

```json
{"id": "p-1", "name": "Product p-1", "price_cents": 1000, "price_with_tax_cents": 1200}
```

| Variable | Contenu |
|---|---|
| `FB_UPSTREAM` | adresse de l'autre service |
| `FB_CPUS` | nombre de processeurs que ton service peut utiliser |

Règle ton service comme en production : nombre de processus, pas de mode debug, pas de journal des accès.

## Les tests

| Test | Charge | Passages |
|---|---|---|
| Commandes | 64 clients, une commande après l'autre, pendant 8 s. Le débit est divisé par le nombre de cœurs que le service occupe | 3, médiane |
| Appels à un service | 256 clients demandent des produits, l'autre service met 50 ms. L'idéal est donc de 5 120 requêtes par seconde | 3, médiane |
| Latence | 500 commandes par seconde pendant 10 s | 3, médiane |
| 1 000 clients d'un coup | chacun envoie une commande, avec une réponse en moins de 5 s | 3, le pire |
| Dépendance lente | 300 requêtes attendent un service qui met 8 s. Les commandes ordinaires doivent quand même avoir une réponse en moins de 1 s | 3, le pire |
| Clients lents | 300 clients ne finissent jamais leur requête. Même règle pour les autres | 3, le pire |
| Redéploiement | SIGTERM pendant 8 requêtes, qui doivent toutes aboutir | 3, le pire |

**Pourquoi une longue chauffe ?** Java et .NET compilent leur code en cours de route. Le service reçoit donc un trafic léger pendant 40 secondes avant chaque mesure de vitesse, et 10 secondes avant la plupart des épreuves. Ce trafic doit rester léger : sous forte charge, les threads de Spring Boot privaient le compilateur de processeur, et il paraissait sept fois plus lent qu'avec des threads virtuels. Une fois chauds, les deux font jeu égal sur ce test.

**Pourquoi un débit par cœur ?** Notre client atteint sa limite avant les services les plus rapides : le débit brut mesurait le client, et mettait ces technos à égalité. Rapporté au temps de processeur que le service consomme, le résultat ne dépend plus que du service.

Le service et le client sont sur des processeurs séparés. Un client se reconnecte toutes les 50 requêtes : avec des connexions éternelles, toutes ouvertes au même instant, le même serveur pouvait donner des résultats du simple au triple, selon la façon dont ses processus se les étaient partagées.

## Ce que ça ne dit pas

- **Aucun proxy devant.** En production, Nginx ou un répartiteur de charge absorbe souvent les clients lents. La documentation de Gunicorn en recommande fortement un.
- **Aucune base de données.** L'autre service joue le rôle d'une dépendance lente, sans avantager un pilote.
- **Les librairies comptent autant que le framework.** Avec FastAPI, remplacer `httpx` par `aiohttp` a multiplié les appels à l'autre service par plus de dix.
