# Add your technology to the leaderboard

[Version française](fr/AJOUTER-MA-TECHNO.md)

You need nobody's approval, and you do not change this repository. Everything happens in yours.

## 1. Pick your category

It tells you which small programs to write, and which promises you can announce.

| Category | For | Contract |
|---|---|---|
| `queue` | task queues, message brokers | [task queues](categories/queue.md) |
| `rest` | web frameworks | [REST APIs](categories/rest.md) |
| `dataframe` | dataframe libraries, local query engines | [dataframes](categories/dataframe.md) |

Yours does not exist yet? It has to be [created](CREATE-A-CATEGORY.md) first, in this repository.

## 2. Write the programs

Some categories, like REST APIs, provide them for you: go straight to step 3.

They connect the bench to your technology, in the language of your choice. The bench talks to them only through standard input and output, with the lines described in the category's contract.

| Variable | Content |
|---|---|
| `FB_HOST`, `FB_PORT` | address of your technology |

Rules shared by every category:

- **Print `READY`** once you are connected and ready.
- **Print nothing else on stdout** than what the contract asks for. Your messages go to stderr.
- **Retry when the connection drops.** The bench cuts the network and kills your technology on purpose. A program that crashes is restarted, and the number of crashes is shown.
- **No internet during the test**, and a read-only disk, except `/tmp`. Install everything in the Docker image.

## 3. A `faultboard.toml` file

```toml
category = "queue"

[tech]
id = "my-tech"                     # lowercase letters, digits and dashes
name = "My Tech"
version = "1.4.0"
url = "https://github.com/me/my-tech"
guarantee = "at-least-once"        # one of the category's promises
profile = "default settings"       # optional
notes = "A detail readers should know."  # optional, or notes.en and notes.fr

[service]                          # your technology
image = "ghcr.io/me/my-tech:1.4.0"     # or: build = "."
port = 7000
data = "/var/lib/my-tech"          # where it keeps its data; optional
# command = ["my-tech", "serve"]
# env = { KEY = "value" }

[adapter]                          # your programs
build = "bench"                    # a folder with a Dockerfile

[adapter.programs]                 # one per role in the contract
produce = ["python", "produce.py"]
consume = ["python", "consume.py"]
```

Is your technology a library built on Postgres or Redis? Put that database in `[service]` and your library in `[adapter]`.

`data` is the only folder that survives the power cut test. Without it, the bench assumes your technology keeps nothing.

The promise you announce matters: we check that you keep **yours**.

## 4. Test at home

You need Docker and Python 3.12 or later.

```bash
git clone https://github.com/Benjamin15/faultboard && cd faultboard
python -m faultboard check path/to/faultboard.toml   # the contract, in a few seconds
python -m faultboard run   path/to/faultboard.toml   # everything, in about 10 minutes
```

The log of your technology and the error messages of your programs are in `.faultboard/`.

## 5. Publish

Add `.github/workflows/faultboard.yml` to your public repository:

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
    permissions:
      contents: read
      id-token: write
```

With every release, the test runs on a GitHub machine, your row is updated, and a `report.md` appears in the artifacts of the run. `id-token: write` only serves to prove where the result comes from: that token gives no access to your repository.

## For inspiration

- [`adapters/queue/redis`](../adapters/queue/redis) and [`adapters/queue/postgres`](../adapters/queue/postgres), in Python
- [`examples/miniq`](../examples/miniq), a whole queue in Go with its two programs
