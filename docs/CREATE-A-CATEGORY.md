# Create a category

[Version française](fr/CREER-UNE-CATEGORIE.md)

A category is a family of technologies that can take the same test: key-value stores, distributed locks, text search, JSON parsers… Unlike a technology, it is added to this repository, through a pull request.

You do not touch the core, the site, the report or the reception of results. They read what your category declares.

## 1. Answer three questions

1. **What is the unit of work?** A write, a document, a request…
2. **Which promise can be broken?** And how does the bench notice, without taking the technology's word for it?
3. **Which programs must the author write?** As few as possible, exchanging one line of text at a time.

If the second one has no clear answer, the category will just be one more speed ranking. There are plenty already.

## 2. The folder

```
faultboard/categories/<id>/
├── __init__.py        # ends with CATEGORY = MyCategory()
└── scenarios/*.toml   # one file per test
adapters/<id>/<tech>/  # at least the reference technology
docs/categories/<id>.md  # the contract, for authors (a French version in docs/fr/ is welcome)
```

The folder is picked up automatically.

## 3. The code

Two classes, described in [`faultboard/category.py`](../faultboard/category.py):

- **`Category`** declares the name, the unit, the roles, the promises, the figures, the anomalies and the ranking criteria. `kept()` says whether a promise was kept.
- **`Workload`** sends the work (`issue`), receives the answers (`on_line`), says when everything has arrived (`settled`) and does the accounts (`outcome`). `verify` allows a final check, like reading everything back.

By default the core sends the work at the pace of each test and triggers the fault. A load with its own course of events sets `paced = False` and writes `play()`.

If a different program per author would distort the comparison, your category can provide it itself with a `Tool`: a client that measures, a dependency, or a data generator. The author then writes less, or nothing at all besides their service.

For a figure that depends on the speed of the machine, keep `ranked_by="ratio"`. For an error rate or a recall, use `ranked_by="value"`.

Every displayed text exists in English and French: `both("Task queues", "Files de tâches")`. If you do not speak French, a plain string works too.

Very different examples:

- [`faultboard/categories/queue`](../faultboard/categories/queue): two programs, a continuous flow.
- [`faultboard/categories/rest`](../faultboard/categories/rest): the author only provides a service. The category brings the client and the dependency.
- [`faultboard/categories/dataframe`](../faultboard/categories/dataframe): a library, without a server. The category makes the data and knows the answers.
- [`tests/mini_kv`](../tests/mini_kv): a single program, questions and answers, then everything is read back. About a hundred lines in total.

## 4. A test

```toml
id = "server-killed"
title = "Server killed"
description = "The server is killed, then restarted one second later. Everything is read back at the end."
kind = "fault"                # "measure" for speed, "trial" for harsh conditions from start to finish
units = 400                   # amount of work
rate = 200                    # per second; without this line, everything is sent at once
fault = "service_kill"        # see the list in METHOD.md
at_unit = 200                 # the fault starts after the 200th unit
duration = 1
```

A test of kind `trial` has no fault: it checks the promise with, for example, little memory (`memory = "512m"`) or whatever `play()` does.

The other fields are in [`faultboard/scenario.py`](../faultboard/scenario.py).

## 5. Check that the test is useful

Before publishing, measure a technology you know to be fragile, for example with its disk persistence turned off. If it passes everything, your test is too gentle.

Some defects are also out of reach of the current bench: it runs a single machine, and cannot give a GPU to a container yet.
