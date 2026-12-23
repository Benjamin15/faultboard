"""Client Redis minimal, sans librairie : SET et GET, une commande à la fois."""

import os
import socket
import sys
import time

link = None


def ask(*parts: str) -> bytes | None:
    """Envoie une commande et lit la réponse, en réessayant tant que le serveur est absent."""
    global link
    message = f"*{len(parts)}\r\n" + "".join(f"${len(part)}\r\n{part}\r\n" for part in parts)
    while True:
        try:
            if link is None:
                address = (os.environ["FB_HOST"], int(os.environ["FB_PORT"]))
                link = socket.create_connection(address, timeout=3).makefile("rwb")
            link.write(message.encode())
            link.flush()
            head = link.readline()
            if not head:
                raise ConnectionError("connexion fermée")
            if head[:1] == b"-":
                raise ConnectionError(head.decode())
            if head[:1] != b"$":
                return head
            size = int(head[1:])
            return None if size < 0 else link.read(size + 2)[:-2]
        except (OSError, ValueError) as error:
            print(error, file=sys.stderr, flush=True)
            link = None
            time.sleep(0.1)


ask("PING")
print("READY", flush=True)
for line in sys.stdin:
    verb, key, *value = line.split()
    answer = ask(verb, key, *value)
    if verb == "SET":
        print("OK", key, flush=True)
    else:
        print("VAL", key, answer.decode() if answer else "", flush=True)
