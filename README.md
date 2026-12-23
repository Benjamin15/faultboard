# faultboard

Un classement ouvert de files de tâches, testées en vitesse **et en pleine panne** : réseau coupé, worker tué, queue tuée. N'importe qui peut ajouter la sienne depuis son propre dépôt, sans demander la permission.

- [Ajouter ma queue](docs/AJOUTER-MA-QUEUE.md)
- [Méthode et limites](docs/METHODE.md)

## Essayer

Il faut Docker et Python 3.12 ou plus. Le banc n'a aucune dépendance.

```bash
python -m faultboard check adapters/redis        # respecte-t-elle le contrat ? (quelques secondes)
python -m faultboard run adapters/redis          # tous les tests (10 minutes environ)
python -m faultboard run adapters/redis --only queue-tuee   # un seul test
python -m faultboard publish results site/data/results.json
python -m http.server -d site 8000               # voir le classement
```

Derrière un proxy d'entreprise, passe les options de `docker build` dans `FAULTBOARD_BUILD_ARGS`.

## Ce qu'il y a dans le dépôt

| Dossier | Rôle |
|---|---|
| `faultboard/` | le banc : charge, pannes, mesures. Chaque panne est un fichier dans `faultboard/scenarios/` |
| `adapters/` | Postgres (la référence) et Redis, avec et sans journal |
| `examples/miniq/` | une queue inventée en Go, ajoutée en suivant seulement la doc publique |
| `.github/workflows/queue.yml` | le workflow que les auteurs appellent depuis leur dépôt |
| `site/` | la page du classement, sans framework |
| `supabase/` | la table des résultats et la fonction `submit`, qui reçoit les résultats signés par GitHub |

## Comment un résultat arrive au classement

1. L'auteur publie une version de sa queue. Son dépôt appelle `queue.yml`.
2. Le test tourne chez GitHub, dans le compte de l'auteur. Son code reste dans des conteneurs.
3. GitHub signe un jeton qui dit quel workflow a tourné, dans quel dépôt et sur quel type de machine. L'empreinte du résultat est inscrite dedans.
4. La fonction `submit` vérifie la signature, le workflow, la machine et l'empreinte, puis enregistre la ligne avec le badge **Communauté**.

Les résultats de `results/`, mesurés par ce dépôt, portent le badge **Vérifié**.

## Mise en ligne

Le site est statique, sur Vercel. Il lit `site/data/results.json`, puis ajoute les résultats de la communauté lus dans Supabase. Aucun secret n'est à configurer : Supabase fournit sa clé à la fonction `submit`, et la clé visible dans `site/app.js` est publique et ne permet que la lecture.

Pour repartir de zéro ailleurs :

1. Crée un projet Supabase, applique `supabase/migrations/` et déploie `supabase/functions/submit`.
2. Remplace l'adresse et la clé publique Supabase dans `site/app.js`, `vercel.json` et `queue.yml`.
3. Importe le dépôt dans Vercel. Il n'y a rien à compiler.
4. Publie le tag `v1`. La fonction refuse les résultats produits par une version non publiée.

Si tu renommes le dépôt, change aussi `Benjamin15/faultboard` dans `queue.yml`, `supabase/functions/submit/submission.ts`, `site/` et `docs/`.

## Développer

```bash
pip install ruff pytest
ruff check . && ruff format --check . && pytest -q
cd supabase/functions/submit && deno test
```
