// Un processus par processeur, avec le module cluster de Node.
import cluster from "node:cluster";

if (cluster.isPrimary) {
  for (let n = 0; n < Number(process.env.FB_CPUS); n++) cluster.fork();
  // Chaque processus ferme son port, finit ses requêtes, puis s'arrête.
  process.on("SIGTERM", () => cluster.disconnect(() => process.exit(0)));
} else {
  process.on("SIGTERM", () => {}); // c'est le processus principal qui décide
  await import("./server.js");
}
