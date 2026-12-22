# Ajouter ma queue au classement

Tu n'as besoin de l'accord de personne, et tu ne modifies pas ce dépôt. Tout se passe dans le tien.

## 1. Deux petits programmes

Écris-les dans le langage de ton choix. Le banc leur parle uniquement par l'entrée et la sortie standard.

**`produce`** met les tâches dans ta queue :

1. Se connecte et prépare ce qu'il faut (table, flux, sujet…), puis affiche `READY`.
2. Lit une tâche par ligne sur stdin. C'est un texte opaque de 64 caractères.
3. Une fois la tâche **acceptée par ta queue**, réaffiche la même ligne sur stdout.

**`consume`** les traite. Le banc en lance plusieurs en parallèle :

1. Se connecte, puis affiche `READY`.
2. Reçoit une tâche et attend `FB_WORK_MS` millisecondes, pour simuler le travail.
3. Affiche la ligne sur stdout, **puis** acquitte la tâche auprès de ta queue.

| Variable | Contenu |
|---|---|
| `FB_HOST`, `FB_PORT` | adresse de ta queue |
| `FB_WORK_MS` | durée du travail simulé, en millisecondes (souvent 0) |

Quatre règles à respecter :

- **Rien d'autre sur stdout.** Tes messages vont sur stderr.
- **Envoie les tâches sans attendre d'en avoir un lot complet**, sinon le test de latence en souffre. Regrouper ce qui est déjà arrivé est permis.
- **Réessaie quand la connexion tombe.** Le banc coupe le réseau et tue ta queue exprès. Un programme qui plante est relancé, et le nombre de plantages est affiché.
- **Pas d'Internet pendant le test**, et un disque en lecture seule, sauf `/tmp`. Installe tout dans l'image Docker.

## 2. Un fichier `faultboard.toml`

```toml
[queue]
id = "ma-queue"                    # minuscules, chiffres et tirets
name = "Ma Queue"
version = "1.4.0"
url = "https://github.com/moi/ma-queue"
guarantee = "at-least-once"        # ou at-most-once, exactly-once
profile = "réglage d'origine"      # facultatif
notes = "Un détail utile au lecteur."  # facultatif

[service]                          # la queue elle-même
image = "ghcr.io/moi/ma-queue:1.4.0"   # ou : build = "."
port = 7000
# command = ["ma-queue", "serve"]
# env = { CLE = "valeur" }

[adapter]                          # tes deux programmes
build = "bench"                    # dossier qui contient un Dockerfile
produce = ["python", "produce.py"]
consume = ["python", "consume.py"]
```

Ta queue est une librairie qui s'appuie sur Postgres ou Redis ? Mets cette base dans `[service]` et ta librairie dans `[adapter]`.

La garantie déclarée compte : on vérifie que tu tiens **ta** promesse. Avec `at-least-once`, les doublons sont permis et affichés, mais une tâche perdue fait échouer le test.

## 3. Tester chez toi

Il faut Docker et Python 3.12 ou plus.

```bash
python -m faultboard check chemin/vers/faultboard.toml   # le contrat, en quelques secondes
python -m faultboard run   chemin/vers/faultboard.toml   # tout, en 10 minutes environ
```

Les messages d'erreur de tes programmes sont dans `.faultboard/<id>/`.

## 4. Publier

Ajoute `.github/workflows/faultboard.yml` à ton dépôt public :

```yaml
name: faultboard
on:
  release:
    types: [published]
  workflow_dispatch:
jobs:
  bench:
    uses: Benjamin15/faultboard/.github/workflows/queue.yml@v1
    with:
      manifest: faultboard.toml
    permissions:
      contents: read
      id-token: write
```

À chaque version publiée, le test tourne sur une machine de GitHub et ta ligne se met à jour. `id-token: write` sert seulement à prouver d'où vient le résultat : ce jeton ne donne aucun accès à ton dépôt.

## Pour t'inspirer

- [`adapters/redis`](../adapters/redis) et [`adapters/postgres`](../adapters/postgres), en Python
- [`examples/miniq`](../examples/miniq), une queue complète en Go avec ses deux programmes
