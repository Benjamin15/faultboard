# REST APIs (`rest`)

[Version française](../fr/categories/rest.md)

The same small API written with each technology. The bench provides the client and the service your API depends on, so you only write the API. There is no `[adapter]` section in your manifest, only `[service]`.

## The contract

Your service listens on the port given in the manifest and answers three routes.

**`GET /health`** answers 200 as soon as the service is ready.

**`POST /orders`** checks an order and answers 201 with its total:

```json
{"customer": "c-42", "items": [{"sku": "sku-7", "quantity": 3, "price_cents": 1250}]}
```
```json
{"customer": "c-42", "count": 3, "total_cents": 3750}
```

| Field | Rule |
|---|---|
| `customer` | text, 1 to 64 characters |
| `items` | list, 1 to 100 elements |
| `sku` | text, not empty |
| `quantity` | integer, 1 to 1,000 |
| `price_cents` | integer, 0 to 1,000,000 |

Every field is required. Anything else is refused with a 4xx error, never a 5xx. `check` sends 20 kinds of invalid orders.

**`GET /products/{id}`** fetches the product from another service, at `$FB_UPSTREAM/products/{id}`, and adds the price with a 20% tax:

```json
{"id": "p-1", "name": "Product p-1", "price_cents": 1000, "price_with_tax_cents": 1200}
```

| Variable | Content |
|---|---|
| `FB_UPSTREAM` | address of the other service |
| `FB_CPUS` | number of cores your service can use |

Configure your service as you would in production: number of processes, no debug mode, no access log.

## The tests

| Test | Load | Runs |
|---|---|---|
| Orders | 64 clients, one order after the other, for 8 s. The rate is divided by the number of cores the service keeps busy | 3, median |
| Calls to a service | 256 clients ask for products, the other service takes 50 ms. The ideal is therefore 5,120 requests per second | 3, median |
| Latency | 500 orders per second for 10 s | 3, median |
| 1,000 clients at once | each sends one order, answered in less than 5 s | 3, the worst |
| Slow dependency | 300 requests wait for a service that takes 8 s. Ordinary orders must still be answered in less than 1 s | 3, the worst |
| Slow clients | 300 clients never finish their request. Same rule for the others | 3, the worst |
| Redeployment | SIGTERM during 8 requests, which must all succeed | 3, the worst |

**Why such a long warm-up?** Java and .NET compile their code on the fly. The service therefore gets light traffic for 40 seconds before each speed measure, and 10 seconds before most trials. That traffic has to stay light: under heavy load, Spring Boot's threads starved the compiler, and it looked seven times slower than with virtual threads. Once warm, the two are level on this test.

**Why a rate per core?** Our client reaches its limit before the fastest services do: the raw rate measured the client, and put those technologies level. Divided by the processor time the service consumes, the result depends on the service alone.

The service and the client run on separate cores. A client reconnects every 50 requests: with eternal connections all opened at the same instant, the same server could give results three times apart, depending on how its processes had shared them.

## What this does not tell you

- **No proxy in front.** In production, Nginx or a cloud load balancer often absorbs slow clients. Gunicorn's documentation strongly recommends one.
- **No database.** The other service plays the part of a slow dependency, without favouring a driver.
- **The libraries matter as much as the framework.** With FastAPI, replacing `httpx` with `aiohttp` multiplied the calls to the other service by more than ten.
