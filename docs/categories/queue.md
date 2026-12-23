# Task queues (`queue`)

[Version française](../fr/categories/queue.md)

Some programs drop off work, others do it. We count the tasks a queue accepts and never delivers.

## The contract

**`produce`** puts tasks in your queue:

1. Connects and sets up what is needed (table, stream, subject…), then prints `READY`.
2. Reads one task per line on stdin. It is an opaque text of 64 characters.
3. Once the task is **accepted by your queue**, prints the same line on stdout.

**`consume`** handles them. The bench starts several in parallel:

1. Connects, then prints `READY`.
2. Receives a task and waits `FB_WORK_MS` milliseconds, to simulate the work.
3. Prints the line on stdout, **then** acknowledges the task to your queue.

| Variable | Content |
|---|---|
| `FB_WORK_MS` | duration of the simulated work, in milliseconds (often 0) |

Send tasks without waiting for a full batch, or the latency test will suffer. Grouping what has already arrived is fine.

## The promises

| `guarantee` | The test fails if |
|---|---|
| `at-least-once` | a task is lost. Duplicates are allowed, and shown |
| `at-most-once` | a task comes out twice |
| `exactly-once` | either one |

## What we count

| Term | Definition |
|---|---|
| **Lost** | confirmed by `produce`, but never delivered to `consume` |
| **Never accepted** | neither confirmed nor delivered. The caller knows it must retry, so it is not a loss |
| **Duplicate** | delivered more than once |

The two programs are on separate networks: they can only reach each other through the queue.

## The tests

| Test | Load | Runs |
|---|---|---|
| Throughput | 20,000 tasks at once, 2 workers | 3, median |
| Latency | 200 tasks/s for 10 s | 3, median |
| 2 s of silence | 200 tasks/s, bytes held back then released | 3, the worst |
| 30 s of silence | same | 1 |
| Connections reset | closed with RST, refused for 5 s | 3, the worst |
| Worker killed | `kill -9` on one worker out of two, 20 ms of work per task | 3, the worst |
| Queue killed | workers paused for 1 s, then `kill -9` and restart after 3 s | 3, the worst |
| Power cut | workers paused for 1 s, then a 3 s cut. Only what reached the disk is kept | 3, the worst |

The pause before the last two tests is essential. Without it the queue is almost empty at the moment of impact, and even a queue that stores nothing on disk looks perfect.

## How this repository's adapters work

They all follow the official documentation of their technology, and the settings that matter are written next to each result. To keep the comparison fair, a worker takes up to 100 tasks at a time everywhere. BullMQ is the exception: it has no batches, so each worker handles 10 tasks in parallel.

When the default settings lose tasks during the power cut and the vendor documents a safer one, both are measured.

The reference is Postgres, with `SELECT … FOR UPDATE SKIP LOCKED`. From one GitHub machine to the next, it went from 17,000 to 25,000 tasks/s: that is why the ranking uses the ratio, and a throughput gap below 25% means nothing.

The bench itself can follow about 200,000 tasks/s, measured with a relay that does nothing. So it does not slow anyone down, but the client does: at 20,000 tasks/s, a Python program weighs as much as the queue it talks to. Read the throughput as "with this client", not as the limit of the server.
