# faultboard

[Version française](README.fr.md)

An open leaderboard of technologies, tested for speed **and while things break**: network down, program killed, power cut. Anyone can add their own from their own repository, without asking for permission.

Three categories so far: [task queues](docs/categories/queue.md), [REST APIs](docs/categories/rest.md) and [dataframes](docs/categories/dataframe.md). The bench is not tied to any family of technologies, so others can follow.

- [See the leaderboard](https://faultboard.vercel.app)
- [Add your technology](docs/ADD-YOUR-TECH.md)
- [Create a category](docs/CREATE-A-CATEGORY.md)
- [Method and limits](docs/METHOD.md)

## Try it

You need Docker and Python 3.12 or later. The bench has no dependencies.

```bash
python -m faultboard list                               # categories and technologies in this repository
python -m faultboard check adapters/queue/redis         # does it follow the contract? (a few seconds)
python -m faultboard run adapters/queue/redis           # every test (about 10 minutes)
python -m faultboard run adapters/queue/redis --quick   # short version (2 to 3 minutes)
python -m faultboard report results -o report.md        # the readable report
```

Behind a corporate proxy, pass `docker build` options through `FAULTBOARD_BUILD_ARGS`.

## What is in the repository

| Folder | Role |
|---|---|
| `faultboard/` | the core: containers, faults, repetitions, report. It does not know what it is testing |
| `faultboard/categories/` | one family of technologies per folder: its load, its promises, its faults |
| `adapters/<category>/` | the technologies measured by this repository, including each category's reference |
| `examples/miniq/` | a queue made up in Go, added by following only the public guide |
| `.github/workflows/bench.yml` | the workflow authors call from their own repository |
| `site/` | the leaderboard page, in English and French, without a framework |
| `supabase/` | the results table and the `submit` function, which receives results signed by GitHub |

Each result describes its own category, figures and units. So the site, the report and the reception contain no line specific to a category, and a test checks that.

## The CI report

At the end of every run, a Markdown report is published as an artifact and shown in the run summary. It is written even when a step fails. Authors who call `bench.yml` get the same report in their own repository.

## How a result reaches the leaderboard

1. The author releases a version of their technology. Their repository calls `bench.yml`.
2. The test runs on GitHub, in the author's account. Their code stays inside containers.
3. GitHub signs a token that says which workflow ran, in which repository and on what kind of machine. The fingerprint of the result is written inside.
4. The `submit` function checks the signature, the workflow, the machine and the fingerprint, then saves the row with the **Community** badge.

Results in `results/`, measured by this repository, carry the **Verified** badge. To refresh them: start the CI workflow by hand with `complet` ticked, copy the files it produces into `results/`, then run `python -m faultboard publish results site/data/results.json`.

## Deployment

The site is static, on Vercel. It reads `site/data/results.json`, then adds the community results read from Supabase. There is no secret to configure: Supabase gives the `submit` function its own key, and the key visible in `site/app.js` is public and read-only.

To start from scratch elsewhere:

1. Create a Supabase project, apply `supabase/migrations/` and deploy `supabase/functions/submit`.
2. Replace the Supabase address and public key in `site/app.js`, `vercel.json` and `bench.yml`.
3. Import the repository in Vercel. There is nothing to build.
4. Publish the `v3` tag. The function rejects results produced by an unreleased version.

If you rename the repository, also change `Benjamin15/faultboard` in `.github/workflows/`, `supabase/functions/submit/submission.ts`, `site/` and `docs/`.

## Development

```bash
pip install ruff pytest
ruff check . && ruff format --check . && pytest -q
cd supabase/functions/submit && deno test --allow-read
```

Code comments are in French. Command-line messages and public texts are in English, with a French translation of the site, the report and the docs. Issues and pull requests are welcome in either language.

## Licence

[MIT](LICENSE)
