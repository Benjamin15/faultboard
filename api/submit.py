"""POST /api/submit : reçoit un résultat envoyé par le workflow officiel."""

import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from _submission import MAX_BYTES, Rejected, parse, save, verify  # noqa: E402


class handler(BaseHTTPRequestHandler):  # noqa: N801 (nom imposé par Vercel)
    def do_POST(self) -> None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= MAX_BYTES:
                raise Rejected("résultat vide ou trop volumineux")
            body = self.rfile.read(length)
            source = verify(self.headers.get("Authorization", "").removeprefix("Bearer "), body)
            result = parse(body)
            save(result, source)
        except Rejected as reason:
            return self._reply(422, {"error": str(reason)})
        self._reply(200, {"ok": True, "queue": result["queue"]["id"], "repository": source["repository"]})

    def _reply(self, status: int, payload: dict) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps(payload, ensure_ascii=False).encode())
