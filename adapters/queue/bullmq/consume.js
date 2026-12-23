// Traite les tâches d'une queue BullMQ. La tâche est acquittée quand la fonction se termine.

import { setTimeout as sleep } from "node:timers/promises";
import { Worker } from "bullmq";

const work = Number(process.env.FB_WORK_MS);

const worker = new Worker(
  "jobs",
  async (job) => {
    if (work) await sleep(work);
    process.stdout.write(`${job.data.body}\n`);
  },
  {
    connection: { host: process.env.FB_HOST, port: Number(process.env.FB_PORT) },
    concurrency: 10,
    // Un worker renouvelle le verrou de ses tâches. S'il disparaît, elles sont reprises par un
    // autre. À 30 s chacun, les délais d'origine demanderaient jusqu'à une minute.
    lockDuration: 5000,
    stalledInterval: 5000,
  },
);
worker.on("error", (error) => console.error(error.message));

await worker.waitUntilReady();
console.log("READY");
