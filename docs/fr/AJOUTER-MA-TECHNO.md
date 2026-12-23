# Ajouter ma techno au classement

[English version](../ADD-YOUR-TECH.md)

Tu n'as besoin de l'accord de personne, et tu ne modifies pas ce dépôt. Tout se passe dans le tien.

## 1. Choisir ta catégorie

Elle dit quels petits programmes écrire, et quelles promesses tu peux annoncer.

| Catégorie | Pour | Contrat |
|---|---|---|
| `queue` | files de tâches, courtiers de messages | [files de tâches](categories/queue.md) |
| `rest` | frameworks web | [API REST](categories/rest.md) |
| `dataframe` | librairies de dataframes, moteurs de requêtes locaux | [dataframes](categories/dataframe.md) |

La tienne n'existe pas encore ? Il faut d'abord [la créer](CREER-UNE-CATEGORIE.md), cette fois dans ce dépôt.

## 2. Écrire les programmes

Certaines catégories, comme les API REST, les fournissent : passe directement à l'étape 3.

Ils font le lien entre le banc et ta techno, dans le langage de ton choix. Le banc leur parle uniquement par l'entrée et la sortie standard, avec les lignes décrites dans le contrat de la catégorie.

| Variable | Contenu |
|---|---|
| `FB_HOST`, `FB_PORT` | adresse de ta techno |

Les règles communes à toutes les catégories :

- **Affiche `READY`** quand tu es connecté et prêt.
- **Rien d'autre sur stdout** que ce que demande le contrat. Tes messages vont sur stderr.
- **Réessaie quand la connexion tombe.** Le banc coupe le réseau et tue ta techno exprès. Un programme qui plante est relancé, et le nombre de plantages est affiché.
- **Pas d'Internet pendant le test**, et un disque en lecture seule, sauf `/tmp`. Installe tout dans l'image Docker.

## 3. Un fichier `faultboard.toml`

```toml
category = "queue"

[tech]
id = "ma-techno"                   # minuscules, chiffres et tirets
name = "Ma Techno"
version = "1.4.0"
url = "https://github.com/moi/ma-techno"
guarantee = "at-least-once"        # une des promesses de la catégorie
profile = "réglage d'origine"      # facultatif
notes = "Un détail utile au lecteur."  # facultatif, ou notes.en et notes.fr

[service]                          # ta techno
image = "ghcr.io/moi/ma-techno:1.4.0"  # ou : build = "."
port = 7000
data = "/var/lib/ma-techno"         # où elle garde ses données ; facultatif
# command = ["ma-techno", "serve"]
# env = { CLE = "valeur" }

[adapter]                          # tes programmes
build = "bench"                    # dossier qui contient un Dockerfile

[adapter.programs]                 # un par rôle demandé dans le contrat
produce = ["python", "produce.py"]
consume = ["python", "consume.py"]
```

Ta techno est une librairie qui s'appuie sur Postgres ou Redis ? Mets cette base dans `[service]` et ta librairie dans `[adapter]`.

`data` est le seul dossier qui survit au test du courant coupé. Sans lui, le banc considère que ta techno ne garde rien.

La promesse annoncée compte : on vérifie que tu tiens **la tienne**.

## 4. Tester chez toi

Il faut Docker et Python 3.12 ou plus.

```bash
git clone https://github.com/Benjamin15/faultboard && cd faultboard
python -m faultboard check chemin/vers/faultboard.toml   # le contrat, en quelques secondes
python -m faultboard run   chemin/vers/faultboard.toml   # tout, en 10 minutes environ
```

Le journal de ta techno et les messages d'erreur de tes programmes sont dans `.faultboard/`.

## 5. Publier

Ajoute `.github/workflows/faultboard.yml` à ton dépôt public :

```yaml
name: faultboard
on:
  release:
    types: [published]
  workflow_dispatch:
jobs:
  bench:
    uses: Benjamin15/faultboard/.github/workflows/bench.yml@v3
    with:
      manifest: faultboard.toml
      language: fr            # langue du rapport
    permissions:
      contents: read
      id-token: write
```

À chaque version publiée, le test tourne sur une machine de GitHub, ta ligne se met à jour, et un rapport `report.md` apparaît dans les artifacts du passage. `id-token: write` sert seulement à prouver d'où vient le résultat : ce jeton ne donne aucun accès à ton dépôt.

## Pour t'inspirer

- [`adapters/queue/redis`](../../adapters/queue/redis) et [`adapters/queue/postgres`](../../adapters/queue/postgres), en Python
- [`examples/miniq`](../../examples/miniq), une queue complète en Go avec ses deux programmes
