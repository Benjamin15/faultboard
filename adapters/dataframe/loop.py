"""Boucle commune aux adaptateurs Python : lit une question, appelle la fonction qui y répond.

Chaque réponse repart des fichiers, comme un script qu'on lance. Rien n'est gardé d'une question
à l'autre.
"""

import json
import sys
import traceback
from collections.abc import Callable

ORDERS = "/data/orders.parquet"
ORDERS_CSV = "/data/orders.csv"
CUSTOMERS = "/data/customers.parquet"


def serve(*functions: Callable, alive: Callable[[], bool] = lambda: True) -> None:
    """`alive` dit, après une erreur, si la librairie peut encore servir. Sinon le banc relance tout."""
    answers = {function.__name__: function for function in functions}
    print("READY", flush=True)
    for line in sys.stdin:
        query = json.loads(line)
        identifier, name = query.pop("id"), query.pop("query")
        try:
            reply = {"id": identifier, "answer": answers[name](**query)}
        except Exception as error:
            traceback.print_exc()
            if not alive():
                sys.exit(1)
            reply = {"id": identifier, "error": str(error)[:200]}
        print(json.dumps(reply), flush=True)
