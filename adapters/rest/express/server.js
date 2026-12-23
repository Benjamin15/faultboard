// L'API avec Express. Zod valide les commandes, fetch appelle la dépendance.
import express from "express";
import { z } from "zod";

const UPSTREAM = process.env.FB_UPSTREAM;

const Order = z.object({
  customer: z.string().min(1).max(64),
  items: z.array(z.object({
    sku: z.string().min(1),
    quantity: z.int().min(1).max(1000),
    price_cents: z.int().min(0).max(1_000_000),
  })).min(1).max(100),
});

const app = express();
app.disable("x-powered-by");
app.use(express.json());

app.get("/health", (request, response) => response.json({ status: "ok" }));

app.post("/orders", (request, response) => {
  const { data: order, error } = Order.safeParse(request.body);
  if (error) return response.status(422).json({ error: error.issues });
  let count = 0, total = 0;
  for (const item of order.items) {
    count += item.quantity;
    total += item.quantity * item.price_cents;
  }
  response.status(201).json({ customer: order.customer, count, total_cents: total });
});

app.get("/products/:id", async (request, response) => {
  const answer = await fetch(`${UPSTREAM}/products/${encodeURIComponent(request.params.id)}`);
  if (!answer.ok) return response.status(502).json({ error: "bad upstream answer" });
  const product = await answer.json();
  response.json({ ...product, price_with_tax_cents: (product.price_cents * 6) / 5 });
});

// Un JSON illisible arrive ici, avec le code 400 choisi par express.json().
app.use((error, request, response, next) => {
  response.status(error.status ?? 500).json({ error: error.message });
});

app.listen(8000);
