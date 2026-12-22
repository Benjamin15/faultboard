"""GET /api/results : les résultats envoyés par la communauté."""

import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from _submission import published  # noqa: E402


class handler(BaseHTTPRequestHandler):  # noqa: N801 (nom imposé par Vercel)
    def do_GET(self) -> None:
        # Sans base configurée, le site affiche seulement les résultats du dépôt.
        rows = published() if os.environ.get("SUPABASE_URL") else []
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "public, s-maxage=60, stale-while-revalidate=600")
        self.end_headers()
        self.wfile.write(json.dumps(rows, ensure_ascii=False).encode())
