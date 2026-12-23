// Ajoute chaque ligne reçue dans une queue BullMQ, et la réaffiche une fois acceptée par Redis.

import { setTimeout as sleep } from "node:timers/promises";
import { Queue } from "bullmq";

const queue = new Queue("jobs", {
  // Redis injoignable : `addBulk` échoue tout de suite, et c'est `accept` qui réessaie.
  connection: {
    host: process.env.FB_HOST,
    port: Number(process.env.FB_PORT),
    enableOfflineQueue: false,
    maxRetriesPerRequest: 1,
  },
  defaultJobOptions: { removeOnComplete: true },
});
queue.on("error", (error) => console.error(error.message));

/** Réessaie jusqu'à ce que Redis confirme : une panne ne doit pas faire oublier une tâche. */
async function accept(bodies) {
  const jobs = bodies.map((body) => ({ name: "job", data: { body } }));
  while (true) {
    try {
      await queue.addBulk(jobs);
      return;
    } catch (error) {
      console.error(error.message);
      await sleep(100);
    }
  }
}

await queue.waitUntilReady();
console.log("READY");

let rest = "";
for await (const chunk of process.stdin.setEncoding("utf8")) {
  // Tout ce qui est disponible, sans attendre un lot complet.
  const bodies = (rest + chunk).split("\n");
  rest = bodies.pop();
  if (bodies.length) {
    await accept(bodies);
    process.stdout.write(`${bodies.join("\n")}\n`);
  }
}
process.exit(0);
