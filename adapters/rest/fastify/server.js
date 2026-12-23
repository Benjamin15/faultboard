// L'API avec Fastify. Les schémas JSON servent à valider les commandes et à écrire les réponses.
import Fastify from "fastify";

const UPSTREAM = process.env.FB_UPSTREAM;
const integer = (minimum, maximum) => ({ type: "integer", minimum, maximum });
const text = { type: "string", minLength: 1 };
const answers = (status, properties) => ({ response: { [status]: { type: "object", properties } } });

const app = Fastify();

app.get("/health", async () => ({ status: "ok" }));

app.post("/orders", {
  schema: {
    body: {
      type: "object",
      required: ["customer", "items"],
      properties: {
        customer: { ...text, maxLength: 64 },
        items: {
          type: "array",
          minItems: 1,
          maxItems: 100,
          items: {
            type: "object",
            required: ["sku", "quantity", "price_cents"],
            properties: { sku: text, quantity: integer(1, 1000), price_cents: integer(0, 1_000_000) },
          },
        },
      },
    },
    ...answers(201, { customer: text, count: { type: "integer" }, total_cents: { type: "integer" } }),
  },
}, async (request, reply) => {
  let count = 0, total = 0;
  for (const item of request.body.items) {
    count += item.quantity;
    total += item.quantity * item.price_cents;
  }
  reply.code(201);
  return { customer: request.body.customer, count, total_cents: total };
});

app.get("/products/:id", {
  schema: answers(200, {
    id: text, name: text, price_cents: { type: "integer" }, price_with_tax_cents: { type: "integer" },
  }),
}, async (request, reply) => {
  const answer = await fetch(`${UPSTREAM}/products/${encodeURIComponent(request.params.id)}`);
  if (!answer.ok) return reply.code(502).send({ error: "bad upstream answer" });
  const product = await answer.json();
  return { ...product, price_with_tax_cents: (product.price_cents * 6) / 5 };
});

await app.listen({ host: "0.0.0.0", port: 8000 });
