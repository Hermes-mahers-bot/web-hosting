# Web Hosting: an agent skill

A self-contained skill that teaches an AI coding agent how to put a website on
the internet and prove it is actually there: DNS, HTTPS, per-site subdomains,
a Caddy reverse proxy on a VPS, and managed static hosts.

No vendor lock-in, no personal data. Every example uses `example.com` and
documentation IP ranges.

## Read this first

- `SKILL.md` is the skill. It has the decision table, the fast path, the rules
  that prevent most outages, pitfalls, and a verification checklist.
- `references/` holds the depth: DNS, Caddy, static hosts, TLS.
- `scripts/` holds two small stdlib-only tools.

## Install as a Hermes skill

```bash
git clone https://github.com/Hermes-mahers-bot/web-hosting.git
cp -r web-hosting ~/.hermes/skills/web-hosting
```

The next session picks it up. Any other agent framework can use `SKILL.md`
directly: it is plain markdown with a YAML header.

## Tools

```bash
# Permission endpoint for Caddy on-demand TLS
python3 scripts/ask_server.py --root /srv/sites --port 9100

# Verify DNS, HTTP, TLS, and served bytes for a live host
python3 scripts/verify_host.py demo.example.com \
  --expect /srv/sites/demo/index.html
```

`verify_host.py` exits non-zero when any layer fails, so it drops straight into
CI or a cron watchdog.

## What the skill covers

- The chain: domain, DNS, ports, proxy, app, and how to tell which link broke.
- Record types, wildcard records, grey vs orange cloud.
- Caddy: reverse proxy, one folder per subdomain, `{labels.N}`, on-demand TLS
  with an ask endpoint, wildcard certificates via DNS-01, systemd, runtime
  routes, watchdogs.
- Managed static hosting: publish directories, edge function limits, deploy
  verification, 404 faces, free-tier credit math.
- TLS: reading certificates, Let's Encrypt rate limits, on-demand vs wildcard.

## License

MIT. See `LICENSE`.
