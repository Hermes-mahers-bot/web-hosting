#!/usr/bin/env python3
"""Verify a deployed hostname in four layers: DNS, HTTP, TLS, bytes.

Usage:
    ./verify_host.py demo.example.com
    ./verify_host.py demo.example.com --expect /srv/sites/demo/index.html
    ./verify_host.py demo.example.com --path /about/ --expect-site-root /srv/sites/demo

Checks:
  1. DNS      hostname resolves, print every address
  2. HTTP     final status code is 200 (redirect chain reported)
  3. TLS      certificate subject, issuer, expiry, SAN coverage
  4. bytes    md5 of the served body equals the local file, when --expect is given

Exit code 0 when every requested check passes, 1 otherwise. Stdlib only.
"""

from __future__ import annotations

import argparse
import hashlib
import socket
import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path

TIMEOUT = 15
USER_AGENT = "verify-host/1.0"


def check_dns(host: str) -> tuple[bool, str]:
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        return False, f"DNS failed: {exc}"
    addrs = sorted({i[4][0] for i in infos})
    return True, "DNS " + ", ".join(addrs)


def check_http(url: str) -> tuple[bool, bytes | None, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            body = resp.read()
            code = resp.status
            final = resp.geturl()
    except urllib.error.HTTPError as exc:
        body = exc.read()
        return False, body, f"HTTP {exc.code} from {exc.geturl()}"
    except Exception as exc:  # noqa: BLE001 (report any transport failure)
        return False, None, f"HTTP failed: {exc}"
    note = f"HTTP {code} {final}"
    return code == 200, body, note


def check_tls(host: str) -> tuple[bool, str]:
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((host, 443), timeout=TIMEOUT) as raw:
            with ctx.wrap_socket(raw, server_hostname=host) as tls:
                cert = tls.getpeercert()
    except Exception as exc:  # noqa: BLE001
        return False, f"TLS failed: {exc}"

    subject = dict(x[0] for x in cert.get("subject", ())).get("commonName", "?")
    issuer = dict(x[0] for x in cert.get("issuer", ())).get("organizationName", "?")
    if "STAGING" in str(cert.get("issuer", ())):
        issuer += " (STAGING)"
    expiry = cert.get("notAfter", "?")
    names = [v for k, v in cert.get("subjectAltName", ()) if k == "DNS"]
    covered = any(n == host or (n.startswith("*.") and host.endswith(n[1:])) for n in names)
    detail = f"TLS CN={subject} issuer={issuer} expires={expiry} san={','.join(names) or 'none'}"
    if not covered:
        detail += f" | does not cover {host}"
    return covered, detail


def md5_bytes(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("host", help="hostname, without scheme")
    parser.add_argument("--path", default="/", help="path to request, default /")
    parser.add_argument("--expect", help="local file whose md5 must match the served bytes")
    parser.add_argument("--skip-tls", action="store_true")
    args = parser.parse_args()

    host = args.host.strip().rstrip("/")
    url = f"https://{host}{args.path}"
    ok_all = True

    ok, msg = check_dns(host)
    ok_all &= ok
    print(("OK   " if ok else "FAIL ") + msg)

    ok, body, msg = check_http(url)
    ok_all &= ok
    print(("OK   " if ok else "FAIL ") + msg)

    if not args.skip_tls:
        ok, msg = check_tls(host)
        ok_all &= ok
        print(("OK   " if ok else "FAIL ") + msg)

    if args.expect:
        local = Path(args.expect)
        if not local.is_file():
            print(f"FAIL local file missing: {local}")
            ok_all = False
        elif body is None:
            print("FAIL no served body to compare")
            ok_all = False
        else:
            same = md5_bytes(body) == hashlib.md5(local.read_bytes()).hexdigest()
            ok_all &= same
            print(("OK   " if same else "FAIL ") + f"md5 served={md5_bytes(body)} local={md5_bytes(local.read_bytes())}")

    print("RESULT " + ("OK" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
