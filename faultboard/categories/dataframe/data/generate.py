"""Fabrique les fichiers à analyser, et calcule la bonne réponse à chaque question.

Les réponses viennent de numpy, à partir des tableaux d'origine et jamais des fichiers : aucune
des technos testées ne sert à juger les autres. Les données et les paramètres changent à chaque
passage, donc une réponse ne peut pas être préparée d'avance.
"""

import json
import os
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

DATA = Path("/data")
CHUNK = 1_000_000  # lignes par groupe, la valeur d'origine de pyarrow
SEGMENTS = np.array(["business", "consumer", "education", "nonprofit", "public"])
STATUSES = np.array(["cancelled", "paid", "pending", "refunded"])
YEAR = np.datetime64("2025-01-01", "us")
DAY = 86_400_000_000  # en microsecondes

options = json.loads(os.environ["FB_OPTIONS"])
rows, rounds = options["rows"], options["rounds"]
wide_ids, large_quantities = options.get("wide_ids", False), options.get("large_quantities", False)
random = np.random.default_rng(int(os.environ["FB_SEED"]))


def names(count: int, length: int) -> np.ndarray:
    letters = random.integers(ord("a"), ord("z") + 1, (count * 2, length), dtype=np.uint8)
    return np.unique(letters.view(f"S{length}").ravel())[:count].astype(str)


def _day(number: int) -> str:
    return str(np.datetime64("2025-01-01") + np.timedelta64(number, "D"))


class Data:
    """Les colonnes, en mémoire. Les textes sont gardés sous forme de numéros."""

    def __init__(self) -> None:
        self.customers = max(1000, rows // 10)
        self.country_names = np.sort(random.permutation(names(40, 2)))
        self.domains = np.sort(names(500, 8)) + ".com"
        # Un identifiant de 19 chiffres ne tient pas dans un nombre à virgule, qui en garde 16.
        first = 4_000_000_000_000_000_001 if wide_ids else 1
        step = 7 if wide_ids else 1
        self.ids = first + step * np.arange(self.customers, dtype=np.int64)

        self.customer = random.integers(0, self.customers, rows, dtype=np.int32)
        self.anonymous = random.random(rows) < 0.01  # commandes sans client connu
        self.country = random.integers(0, len(self.country_names), rows, dtype=np.int8)
        self.status = random.integers(0, len(STATUSES), rows, dtype=np.int8)
        top = 2_000_000 if large_quantities else 20
        self.quantity = random.integers(1, top + 1, rows, dtype=np.int32)
        self.price = random.integers(50, 50_000, rows, dtype=np.int32) / 100
        # Des instants tous différents, pour que « la dernière commande » soit toujours unique.
        self.moment = random.permutation(rows).astype(np.int64) * (365 * DAY // rows)
        self.segment = random.integers(0, len(SEGMENTS), self.customers, dtype=np.int8)
        self.domain = random.zipf(1.3, self.customers) % len(self.domains)
        self.revenue = self.quantity * self.price

    def write(self) -> None:
        orders = None
        for start in range(0, rows, CHUNK):
            part = slice(start, start + CHUNK)
            table = pa.table(
                {
                    "order_id": np.arange(start, min(rows, start + CHUNK), dtype=np.int64),
                    "customer_id": pa.array(self.ids[self.customer[part]], mask=self.anonymous[part]),
                    "country": self.country_names[self.country[part]],
                    "status": STATUSES[self.status[part]],
                    "quantity": self.quantity[part],
                    "price": self.price[part],
                    "ordered_at": YEAR + self.moment[part].astype("timedelta64[us]"),
                }
            )
            orders = orders or pq.ParquetWriter(DATA / "orders.parquet", table.schema)
            orders.write_table(table)
            if start == 0:  # le CSV reprend le début des mêmes commandes
                self.csv_rows = len(table)
                pacsv.write_csv(table, DATA / "orders.csv")
        orders.close()

        order = random.permutation(self.customers)
        emails = np.char.add(names(self.customers, 12)[: self.customers], "@")
        pq.write_table(
            pa.table(
                {
                    "customer_id": self.ids[order],
                    "segment": SEGMENTS[self.segment[order]],
                    "email": np.char.add(emails, self.domains[self.domain])[order],
                }
            ),
            DATA / "customers.parquet",
        )

    # Une question = ses paramètres, et sa réponse.

    def filter(self):
        status = random.integers(len(STATUSES))
        first = int(random.integers(0, 300))
        keep = (self.status == status) & (self.moment >= first * DAY) & (self.moment < (first + 30) * DAY)
        params = {"status": str(STATUSES[status]), "start": _day(first), "end": _day(first + 30)}
        return params, [int(keep.sum()), float(self.revenue[keep].sum())]

    def group(self):
        size = len(self.country_names)
        count = np.bincount(self.country, minlength=size)
        # Exact : ces sommes restent loin des 2^53 qu'un nombre à virgule représente sans erreur.
        quantity = np.bincount(self.country, weights=self.quantity, minlength=size)
        price = np.bincount(self.country, weights=self.price, minlength=size) / count
        rows = zip(self.country_names, count, quantity, price, strict=True)
        return {}, [[str(name), int(c), int(q), float(p)] for name, c, q, p in rows]

    def top(self):
        known = ~self.anonymous
        limit = int(random.integers(8, 13))
        revenue = np.bincount(self.customer[known], weights=self.revenue[known], minlength=self.customers)
        best = np.argsort(-revenue)[:limit]
        return {"limit": limit}, [[int(self.ids[i]), float(revenue[i])] for i in best]

    def join(self):
        country = random.integers(len(self.country_names))
        keep = (self.country == country) & ~self.anonymous
        segment = self.segment[self.customer[keep]]
        revenue = np.bincount(segment, weights=self.revenue[keep], minlength=len(SEGMENTS))
        params = {"country": str(self.country_names[country])}
        return params, [[str(name), float(total)] for name, total in zip(SEGMENTS, revenue, strict=True)]

    def latest(self):
        known = np.flatnonzero(~self.anonymous)
        known = known[np.argsort(self.moment[known])]
        last = np.full(self.customers, -1)
        last[self.customer[known]] = known  # la dernière écriture l'emporte
        last = last[last >= 0]
        return {}, [len(last), float(self.revenue[last].sum())]

    def distinct(self):
        pairs = self.country.astype(np.int64) * self.customers + self.customer
        seen = np.zeros(len(self.country_names) * self.customers, dtype=bool)
        seen[pairs[~self.anonymous]] = True
        count = seen.reshape(len(self.country_names), -1).sum(axis=1)
        return {}, [[str(name), int(n)] for name, n in zip(self.country_names, count, strict=True)]

    def pivot(self):
        cell = self.country.astype(np.int64) * len(STATUSES) + self.status
        shape = (len(self.country_names), len(STATUSES))
        table = np.bincount(cell, weights=self.revenue, minlength=shape[0] * shape[1]).reshape(shape)
        return {}, [
            [str(name), *map(float, line)] for name, line in zip(self.country_names, table, strict=True)
        ]

    def rolling(self):
        status, limit = random.integers(len(STATUSES)), int(random.integers(3, 8))
        keep = self.status == status
        daily = np.bincount(self.moment[keep] // DAY, weights=self.revenue[keep], minlength=365)
        average = np.convolve(daily, np.ones(7) / 7, mode="valid")  # la première finit le 7e jour
        best = np.argsort(-average)[:limit]
        params = {"status": str(STATUSES[status]), "limit": limit}
        return params, [[_day(int(i) + 6), float(average[i])] for i in best]

    def text(self):
        limit = int(random.integers(8, 13))
        count = np.bincount(self.domain, minlength=len(self.domains))
        best = np.lexsort((self.domains, -count))[:limit]
        return {"limit": limit}, [[str(self.domains[i]), int(count[i])] for i in best]

    def csv(self):
        part = slice(0, self.csv_rows)
        status = random.integers(len(STATUSES))
        keep = self.status[part] == status
        return {"status": str(STATUSES[status])}, [int(keep.sum()), float(self.revenue[part][keep].sum())]


data = Data()
data.write()
for number in range(rounds):
    for name in options["queries"]:
        params, answer = getattr(data, name)()
        query = {"id": f"{name}-{number}", "query": name} | params
        print(json.dumps({"query": query, "answer": answer}), flush=True)
