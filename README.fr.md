# faultboard

[English version](README.md)

Un classement ouvert de technos, testées en vitesse **et en pleine panne** : réseau coupé, programme tué, courant coupé. N'importe qui peut ajouter la sienne depuis son propre dépôt, sans demander la permission.

Trois catégories pour l'instant : les [files de tâches](docs/fr/categories/queue.md), les [API REST](docs/fr/categories/rest.md) et les [dataframes](docs/fr/categories/dataframe.md). Le banc n'est lié à aucune famille de technos, donc d'autres peuvent suivre.

- [Voir le classement](https://faultboard.vercel.app/fr/)
- [Ajouter ma techno](docs/fr/AJOUTER-MA-TECHNO.md)
- [Créer une catégorie](docs/fr/CREER-UNE-CATEGORIE.md)
- [Méthode et limites](docs/fr/METHODE.md)

## Essayer

Il faut Docker et Python 3.12 ou plus. Le banc n'a aucune dépendance.

```bash
python -m faultboard list                            # catégories et technos du dépôt
python -m faultboard check adapters/queue/redis      # respecte-t-elle le contrat ? (quelques secondes)
python -m faultboard run adapters/queue/redis        # tous les tests (10 minutes environ)
python -m faultboard run adapters/queue/redis --quick   # version courte (1 à 2 minutes)
python -m faultboard report results -o rapport.md --language fr
```

Derrière un proxy d'entreprise, passe les options de `docker build` dans `FAULTBOARD_BUILD_ARGS`.

## Ce qu'il y a dans le dépôt

| Dossier | Rôle |
|---|---|
| `faultboard/` | le cœur : conteneurs, pannes, répétitions, rapport. Il ne sait pas ce qu'il teste |
| `faultboard/categories/` | une famille de technos par dossier : sa charge, ses promesses, ses pannes |
| `adapters/<catégorie>/` | les technos mesurées par ce dépôt, dont la référence de chaque catégorie |
| `examples/miniq/` | une queue inventée en Go, ajoutée en suivant seulement la doc publique |
| `.github/workflows/bench.yml` | le workflow que les auteurs appellent depuis leur dépôt |
| `site/` | la page du classement, en anglais et en français, sans framework |
| `supabase/` | la table des résultats et la fonction `submit`, qui reçoit les résultats signés par GitHub |

Chaque résultat décrit lui-même sa catégorie, ses chiffres et ses unités. Le site, le rapport et la réception n'ont donc aucune ligne propre à une catégorie, et un test le vérifie.

## Le rapport du CI

À la fin de chaque passage, `rapport.md` est publié en artifact et affiché dans le résumé du passage. Il est écrit même quand une étape échoue. Les auteurs qui appellent `bench.yml` reçoivent le même rapport dans leur dépôt, en anglais ou en français.

## Comment un résultat arrive au classement

1. L'auteur publie une version de sa techno. Son dépôt appelle `bench.yml`.
2. Le test tourne chez GitHub, dans le compte de l'auteur. Son code reste dans des conteneurs.
3. GitHub signe un jeton qui dit quel workflow a tourné, dans quel dépôt et sur quel type de machine. L'empreinte du résultat est inscrite dedans.
4. La fonction `submit` vérifie la signature, le workflow, la machine et l'empreinte, puis enregistre la ligne avec le badge **Communauté**.

Les résultats de `results/`, mesurés par ce dépôt, portent le badge **Vérifié**. Pour les rafraîchir : lance le workflow CI à la main en cochant `complet`, copie les fichiers obtenus dans `results/`, puis `python -m faultboard publish results site/data/results.json`.

## Mise en ligne

Le site est statique, sur Vercel. Il lit `site/data/results.json`, puis ajoute les résultats de la communauté lus dans Supabase. Aucun secret n'est à configurer : Supabase fournit sa clé à la fonction `submit`, et la clé visible dans `site/app.js` est publique et ne permet que la lecture.

Pour repartir de zéro ailleurs :

1. Crée un projet Supabase, applique `supabase/migrations/` et déploie `supabase/functions/submit`.
2. Remplace l'adresse et la clé publique Supabase dans `site/app.js`, `vercel.json` et `bench.yml`.
3. Importe le dépôt dans Vercel. Il n'y a rien à compiler.
4. Publie le tag `v3`. La fonction refuse les résultats produits par une version non publiée.

Si tu renommes le dépôt, change aussi `Benjamin15/faultboard` dans `.github/workflows/`, `supabase/functions/submit/submission.ts`, `site/` et `docs/`.

## Développer

```bash
pip install ruff pytest
ruff check . && ruff format --check . && pytest -q
cd supabase/functions/submit && deno test --allow-read
```

Le code est commenté en français. Les messages de la ligne de commande et les textes publics sont en anglais, avec une traduction pour le site, le rapport et la doc.

## Licence

[MIT](LICENSE)
