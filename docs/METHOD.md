# Method and limits

[Version française](fr/METHODE.md)

This applies to every category. Each one also describes what it counts and its tests: [task queues](categories/queue.md), [REST APIs](categories/rest.md), [dataframes](categories/dataframe.md).

## The principle

A technology never reports its own numbers. The bench sends random data to the author's programs, looks at what comes back, and keeps the time itself. A line made up by a program would be recognised as such.

We only judge what the technology has **accepted**. If it refuses a request during a fault, the caller knows it must retry, and that is not a loss.

## Isolation

The technology and each program run in separate containers, without internet access. The programs can only reach each other through the technology.

The bench also checks that nothing comes through while the technology is unreachable. That would be impossible without bypassing it, and the result is then rejected.

## The faults

| Fault | What happens |
|---|---|
| `network_stall` | bytes are held back, then released |
| `network_reset` | connections are closed with RST, then refused for a while |
| `service_kill` | `kill -9` on the technology, then restart |
| `power_cut` | the machine of the technology loses power, then starts again |
| `program_kill` | `kill -9` on one of the author's programs |

Each fault is repeated, and the **worst** run is the one that counts.

Some tests inject nothing at a precise moment: they impose harsh conditions from start to finish, like little memory or hundreds of slow clients. The same rule applies to them, a single failure is enough.

### Why cut the power

After a `kill -9`, the operating system is still there: it finishes writing to disk what the program had handed over. So a technology that never forces a write (`fsync`) looks perfect.

For `power_cut`, the data folder is a real ext4 file system on top of a disk image. At the moment of the cut, we freeze the technology and keep the image exactly as it is: whatever the system still held in memory is gone. The technology starts again in a brand new container with that disk, and ext4 replays its journal as it would after a real outage. Everything that dates from the installation is written for good before the load starts.

A test like this one could easily accuse a technology by mistake. To check it, we cut the power 168 times on twelve GitHub machines, on Postgres and pgmq, which both write to disk before they answer: not a single task was lost.

## The figures

Speed depends on the machine, and GitHub's machines are not all equal. So each category has a reference technology, measured right after each run on the same machine, and the ranking uses the **ratio**. Figures that do not depend on the machine, like an error rate, are compared as they are.

The ratio fixes most of it, not all: a technology may benefit from a given processor more than the reference does. Read a speed ranking as an order of magnitude.

We keep the median of several runs, and show the range.

## What this does not tell you

- **A single machine.** Nothing here tests a cluster, a leader election or a split network. For that, see [Jepsen](https://jepsen.io).
- **A lone machine is a harsh case.** Some technologies, like Kafka, rely on their copies on other machines rather than on the disk. Losing tasks here does not mean losing any in a well configured cluster.
- **The simulated disk is honest.** A real disk may lie about having written something, or write only part of a block.
- **The silence is simulated.** The proxy accepts new connections without answering them, while a network that is really down would not answer at all.
- **The adapter matters.** We measure a technology *and* the way the author's programs use it, including their language. Another configuration would give other figures.
- **Few runs.** Three attempts catch blatant defects, not a loss that happens once in a thousand.
