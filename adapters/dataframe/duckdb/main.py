import os

import duckdb
from loop import CUSTOMERS, ORDERS, ORDERS_CSV, serve

db = duckdb.connect()
# DuckDB peut déborder sur le disque, à condition de savoir où et à partir de quand. Sa documentation
# conseille 50 à 60 % de la mémoire quand le système risque de tuer le processus.
db.execute("SET temp_directory = '/scratch'")
db.execute(f"SET memory_limit = '{int(int(os.environ['FB_MEMORY_MB']) * 0.6)}MB'")


def rows(sql, *values):
    return [list(row) for row in db.execute(sql, values).fetchall()]


def filter(status, start, end):
    return rows(
        f"""SELECT count(*), sum(quantity * price) FROM '{ORDERS}'
            WHERE status = ? AND ordered_at >= ?::TIMESTAMP AND ordered_at < ?::TIMESTAMP""",
        status, start, end,
    )[0]  # fmt: skip


def group():
    return rows(
        f"""SELECT country, count(*), sum(quantity), avg(price) FROM '{ORDERS}'
            GROUP BY country ORDER BY country"""
    )


def top(limit):
    return rows(
        f"""SELECT customer_id, sum(quantity * price) AS revenue FROM '{ORDERS}'
            WHERE customer_id IS NOT NULL
            GROUP BY customer_id ORDER BY revenue DESC LIMIT ?""",
        limit,
    )


def join(country):
    return rows(
        f"""SELECT segment, sum(quantity * price) FROM '{ORDERS}' JOIN '{CUSTOMERS}' USING (customer_id)
            WHERE country = ? GROUP BY segment ORDER BY segment""",
        country,
    )


def latest():
    return rows(
        f"""SELECT count(*), sum(revenue) FROM (
                SELECT arg_max(quantity * price, ordered_at) AS revenue FROM '{ORDERS}'
                WHERE customer_id IS NOT NULL GROUP BY customer_id)"""
    )[0]


def distinct():
    return rows(
        f"""SELECT country, count(DISTINCT customer_id) FROM '{ORDERS}'
            GROUP BY country ORDER BY country"""
    )


def pivot():
    return rows(
        f"""PIVOT (SELECT country, status, quantity * price AS revenue FROM '{ORDERS}')
            ON status IN ('cancelled', 'paid', 'pending', 'refunded')
            USING sum(revenue) GROUP BY country ORDER BY country"""
    )


def rolling(status, limit):
    return rows(
        f"""SELECT strftime(day, '%Y-%m-%d'), average FROM (
                SELECT day, avg(revenue) OVER (ORDER BY day ROWS 6 PRECEDING) AS average,
                       row_number() OVER (ORDER BY day) AS position
                FROM (SELECT ordered_at::DATE AS day, sum(quantity * price) AS revenue
                      FROM '{ORDERS}' WHERE status = ? GROUP BY day))
            WHERE position >= 7 ORDER BY average DESC LIMIT ?""",
        status, limit,
    )  # fmt: skip


def text(limit):
    return rows(
        f"""SELECT split_part(email, '@', 2) AS domain, count(*) AS n FROM '{CUSTOMERS}'
            GROUP BY domain ORDER BY n DESC, domain LIMIT ?""",
        limit,
    )


def csv(status):
    return rows(f"SELECT count(*), sum(quantity * price) FROM '{ORDERS_CSV}' WHERE status = ?", status)[0]


serve(filter, group, top, join, latest, distinct, pivot, rolling, text, csv)
