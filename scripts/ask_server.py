#!/usr/bin/env python3
"""Minimal permission endpoint for Caddy on-demand TLS.

Caddy asks this server before issuing a certificate. Answer 2xx to allow,
anything else to refuse. The hostname arrives as the `domain` query parameter,
for example:

    GET /allow?domain=demo.example.com

Run it as its own service (systemd unit or cron keepalive), bound to localhost,
and point Caddy at it from the global options block:

    {
        on_demand_tls {
            ask http://127.0.0.1:9100/allow
        }
    }

Usage:
    ./ask_server.py --root /srv/sites --port 9100
    ./ask_server.py --root /srv/sites --extra www,api

Exit codes: 0 healthy start, 2 bad arguments, 3 root directory missing.
"""

from __future__ import annotations

import argparse
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path("/srv/sites")
EXTRA = set()


class Handler(BaseHTTPRequestHandler):
    server_version = "ask-server/1.0"

    def _reply(self, code: int, text: str) -> None:
        body = text.encode() + b"\n"
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 (stdlib naming)
        parsed = urlparse(self.path)
        domain = (parse_qs(parsed.query).get("domain") or [""])[0].strip().lower()

        if not domain:
            self._reply(400, "missing domain parameter")
            return

        label = domain.split(".")[0]
        allowed = domain in EXTRA or label in EXTRA or (label and (ROOT / label).is_dir())
        if allowed:
            self._reply(200, "allow")
        else:
            self._reply(404, "deny")

    def log_message(self, fmt: str, *args) -> None:
        # One line per decision, useful in journalctl.
        sys.stderr.write("ask %s %s\n" % (self.address_string(), fmt % args))


def main() -> int:
    global ROOT, EXTRA

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default="/srv/sites", help="directory holding one folder per subdomain")
    parser.add_argument("--port", type=int, default=9100)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument(
        "--extra",
        default="",
        help="comma separated extra hostnames to allow, for example www,api",
    )
    args = parser.parse_args()

    ROOT = Path(args.root).resolve()
    if not ROOT.is_dir():
        print(f"root is not a directory: {ROOT}", file=sys.stderr)
        return 3
    EXTRA = {h.strip().lower() for h in args.extra.split(",") if h.strip()}

    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"ask-server listening on http://{args.host}:{args.port}/allow root={ROOT}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
