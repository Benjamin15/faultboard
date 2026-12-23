import os

from loop import CUSTOMERS, ORDERS, ORDERS_CSV, serve
from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as f

spark = (
    SparkSession.builder.master("local[*]")
    # Le reste de la mémoire sert à Python et à la JVM elle-même.
    .config("spark.driver.memory", f"{int(int(os.environ['FB_MEMORY_MB']) * 0.6)}m")
    .config("spark.local.dir", "/scratch")
    .config("spark.ui.enabled", "false")
    # Par défaut, Spark découpe en 200 morceaux, ce qui vise une grappe de machines.
    .config("spark.sql.shuffle.partitions", os.cpu_count())
    .config("spark.sql.session.timeZone", "UTC")
    .getOrCreate()
)
spark.sparkContext.setLogLevel("ERROR")


def orders():
    return spark.read.parquet(ORDERS).withColumn("revenue", f.col("quantity") * f.col("price"))


def known():
    return orders().where(f.col("customer_id").isNotNull())


def rows(frame):
    return [list(row) for row in frame.collect()]


def filter(status, start, end):
    period = (f.col("ordered_at") >= start) & (f.col("ordered_at") < end)
    kept = orders().where((f.col("status") == status) & period)
    return rows(kept.agg(f.count("*"), f.sum("revenue")))[0]


def group():
    grouped = orders().groupBy("country")
    return rows(grouped.agg(f.count("*"), f.sum("quantity"), f.avg("price")).orderBy("country"))


def top(limit):
    revenue = known().groupBy("customer_id").agg(f.sum("revenue").alias("revenue"))
    return rows(revenue.orderBy(f.desc("revenue")).limit(limit))


def join(country):
    customers = spark.read.parquet(CUSTOMERS).select("customer_id", "segment")
    joined = orders().where(f.col("country") == country).join(customers, "customer_id")
    return rows(joined.groupBy("segment").agg(f.sum("revenue")).orderBy("segment"))


def latest():
    last = known().groupBy("customer_id").agg(f.max_by("revenue", "ordered_at").alias("revenue"))
    return rows(last.agg(f.count("*"), f.sum("revenue")))[0]


def distinct():
    return rows(known().groupBy("country").agg(f.countDistinct("customer_id")).orderBy("country"))


def pivot():
    statuses = ["cancelled", "paid", "pending", "refunded"]
    return rows(orders().groupBy("country").pivot("status", statuses).sum("revenue").orderBy("country"))


def rolling(status, limit):
    daily = orders().where(f.col("status") == status).groupBy(f.to_date("ordered_at").alias("day"))
    daily = daily.agg(f.sum("revenue").alias("revenue"))
    week = Window.orderBy("day").rowsBetween(-6, 0)
    average = daily.select(
        "day", f.avg("revenue").over(week).alias("average"), f.count("*").over(week).alias("n")
    )
    best = average.where("n = 7").orderBy(f.desc("average")).limit(limit)
    return rows(best.select(f.col("day").cast("string"), "average"))


def text(limit):
    domain = f.split("email", "@")[1].alias("domain")
    count = spark.read.parquet(CUSTOMERS).groupBy(domain).agg(f.count("*").alias("n"))
    return rows(count.orderBy(f.desc("n"), "domain").limit(limit))


def csv(status):
    # Donner les types évite à Spark de lire le fichier deux fois pour les deviner.
    schema = """order_id BIGINT, customer_id BIGINT, country STRING, status STRING,
                quantity INT, price DOUBLE, ordered_at TIMESTAMP"""
    kept = spark.read.csv(ORDERS_CSV, header=True, schema=schema).where(f.col("status") == status)
    return rows(kept.agg(f.count("*"), f.sum(f.col("quantity") * f.col("price"))))[0]


def alive():
    """À court de mémoire, Spark s'arrête pour de bon mais laisse Python tourner."""
    try:
        return not spark.sparkContext._jsc.sc().isStopped()
    except Exception:  # la JVM elle-même ne répond plus
        return False


serve(filter, group, top, join, latest, distinct, pivot, rolling, text, csv, alive=alive)
