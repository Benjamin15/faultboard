# Dataframes (`dataframe`)

[Version française](../fr/categories/dataframe.md)

The same ten questions asked to the same files, at three sizes. We count the wrong answers, and those that never come because memory runs out.

## The contract

**`query`** answers one question at a time:

1. Prints `READY`.
2. Reads a question on stdin, in JSON on one line: `{"id": "top-0", "query": "top", "limit": 10}`.
3. Prints `{"id": "top-0", "answer": …}`, or `{"id": "top-0", "error": "…"}`.

Each answer starts again from the files, like a script you run. Do not keep anything from one question to the next. A killed program is restarted, and moves on to the next question.

| | |
|---|---|
| `FB_MEMORY_MB` | memory available, in MB. Beyond it, the program is killed |
| `/scratch` | a folder on the disk, to spill what does not fit in memory |

## The files

**`/data/orders.parquet`**, from 100,000 to 20 million rows. `/data/orders.csv` holds its first rows, 1 million at most.

| Column | Type | |
|---|---|---|
| `order_id` | int64 | |
| `customer_id` | int64 | missing in 1% of rows |
| `country` | text | 40 values |
| `status` | text | `cancelled`, `paid`, `pending` or `refunded` |
| `quantity` | int32 | |
| `price` | float64 | |
| `ordered_at` | timestamp, microseconds | in 2025, never twice the same |

**`/data/customers.parquet`**, ten times fewer rows: `customer_id` (int64), `segment` (text, 5 values), `email` (text).

Below, `revenue` is `quantity * price`. Orders without a customer are ignored whenever the question is about customers.

## The questions

| `query` | Parameters | `answer` |
|---|---|---|
| `filter` | `status`, `start`, `end` (excluded) | `[number of orders, revenue]` |
| `group` | | `[country, orders, total quantity, mean price]` for each country, sorted |
| `top` | `limit` | `[customer_id, revenue]` of the best customers, best first |
| `join` | `country` | `[segment, revenue]` for that country, sorted by segment |
| `latest` | | `[number of customers, revenue of the last order of each one]` |
| `distinct` | | `[country, number of distinct customers]`, sorted by country |
| `pivot` | | `[country, revenue for each status]`, statuses in alphabetical order |
| `rolling` | `status`, `limit` | `[day, average]`: the days whose average daily revenue over the last 7 days is the highest |
| `text` | `limit` | `[domain, number]`: the most frequent email domains, then alphabetical order |
| `csv` | `status` | same as `filter`, from the CSV and without dates |

Integers and texts must be exact, decimal numbers right to one part in a billion. The expected answers are computed with numpy while the files are made, never by one of the tested technologies.

## The tests

| Test | Data | Runs |
|---|---|---|
| Small, Medium, Large | 100,000, 1 million and 10 million rows | 3, median |
| 19-digit identifiers | customer numbers that a floating-point number would round | 1 |
| Sums above 32 bits | quantities up to 2 million, whose total exceeds 32 bits | 1 |
| 1 GB of memory, 512 MB of memory | 20 million rows | 3, worst |

The speed at a given size is the geometric mean over the ten questions: being twice as fast counts the same on each one. The first round is not counted.

The reference is pandas.

## What this does not tell you

- **A single machine.** PySpark and Dask can spread the work over a cluster, which is their reason to exist.
- **From file to answer.** In a notebook, you often load a dataframe once and then query it many times. Technologies that read files quickly have the advantage here.
- **No GPU.**
