import os
import re

from datafusion import RuntimeEnvBuilder, SessionContext
from loop import CUSTOMERS, ORDERS, ORDERS_CSV, serve

# DataFusion peut déborder sur le disque, à condition de savoir où et à partir de quand.
memory = int(int(os.environ["FB_MEMORY_MB"]) * 0.6) * 1024 * 1024
runtime = RuntimeEnvBuilder().with_disk_manager_specified("/scratch").with_fair_spill_pool(memory)
context = SessionContext(runtime=runtime)


def rows(sql):
    # Les fichiers sont déclarés à chaque question, pour repartir du disque comme les autres.
    for name, register, path in (
        ("orders", context.register_parquet, ORDERS),
        ("customers", context.register_parquet, CUSTOMERS),
        ("orders_csv", context.register_csv, ORDERS_CSV),
    ):
        if re.search(rf"\b{name}\b", sql):
            context.deregister_table(name)
            register(name, path)
    return [list(line.values()) for line in context.sql(sql).to_pylist()]


def filter(status, start, end):
    return rows(
        f"""SELECT count(*) AS n, sum(quantity * price) AS revenue FROM orders
            WHERE status = '{status}'
              AND ordered_at >= TIMESTAMP '{start}' AND ordered_at < TIMESTAMP '{end}'"""
    )[0]


def group():
    return rows(
        """SELECT country, count(*) AS n, sum(quantity) AS quantity, avg(price) AS price FROM orders
           GROUP BY country ORDER BY country"""
    )


def top(limit):
    return rows(
        f"""SELECT customer_id, sum(quantity * price) AS revenue FROM orders
            WHERE customer_id IS NOT NULL GROUP BY customer_id ORDER BY revenue DESC LIMIT {limit}"""
    )


def join(country):
    return rows(
        f"""SELECT segment, sum(quantity * price) AS revenue
            FROM orders JOIN customers ON orders.customer_id = customers.customer_id
            WHERE country = '{country}' GROUP BY segment ORDER BY segment"""
    )


def latest():
    return rows(
        """SELECT count(*) AS n, sum(revenue) AS revenue FROM (
               SELECT last_value(quantity * price ORDER BY ordered_at) AS revenue FROM orders
               WHERE customer_id IS NOT NULL GROUP BY customer_id)"""
    )[0]


def distinct():
    return rows(
        """SELECT country, count(DISTINCT customer_id) AS n FROM orders
           GROUP BY country ORDER BY country"""
    )


def pivot():
    cells = ", ".join(
        f"sum(quantity * price) FILTER (WHERE status = '{status}') AS {status}"
        for status in ("cancelled", "paid", "pending", "refunded")
    )
    return rows(f"SELECT country, {cells} FROM orders GROUP BY country ORDER BY country")


def rolling(status, limit):
    return rows(
        f"""SELECT to_char(day, '%Y-%m-%d') AS day, average FROM (
                SELECT day, avg(revenue) OVER (ORDER BY day ROWS 6 PRECEDING) AS average,
                       row_number() OVER (ORDER BY day) AS position
                FROM (SELECT ordered_at::DATE AS day, sum(quantity * price) AS revenue
                      FROM orders WHERE status = '{status}' GROUP BY 1))
            WHERE position >= 7 ORDER BY average DESC LIMIT {limit}"""
    )


def text(limit):
    return rows(
        f"""SELECT split_part(email, '@', 2) AS domain, count(*) AS n FROM customers
            GROUP BY 1 ORDER BY n DESC, domain LIMIT {limit}"""
    )


def csv(status):
    return rows(
        f"SELECT count(*) AS n, sum(quantity * price) AS revenue FROM orders_csv WHERE status = '{status}'"
    )[0]


serve(filter, group, top, join, latest, distinct, pivot, rolling, text, csv)
