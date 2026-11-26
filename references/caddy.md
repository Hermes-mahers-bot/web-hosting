# Caddy on a VPS

Caddy is a single binary that terminates TLS, obtains and renews certificates,
and serves static files or proxies to a local app. One process on 80/443 can
front any number of sites.

## Minimal reverse proxy

```caddyfile
example.com, www.example.com {
    reverse_proxy 127.0.0.1:7000
}
```

`caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile` before every
reload. Then `caddy reload --config /etc/caddy/Caddyfile` (or
`systemctl reload caddy`).

Verify the running config, not the file:

```bash
curl -s http://127.0.0.1:2019/config/ | head -c 400
curl -s http://127.0.0.1:2019/config/apps/http/servers/srv0/routes
```

A rejected reload leaves the previous config running. `systemctl is-active` will
still report active, which is why the admin API check matters.

## Static site per subdomain, one folder each

```caddyfile
*.example.com {
    root * /srv/sites/{labels.2}
    file_server
}
```

- `{labels.N}` indexes DNS labels from the right. For `demo.example.com`:
  `labels.0` = `com`, `labels.1` = `example`, `labels.2` = `demo`.
- `{labels.0}` in `root` is the classic bug: TLS succeeds, every page returns
  404 with an empty body, because the root resolved to `/srv/sites/com`.
- The apex needs its own block. A `*.example.com` block matches subdomains only.

On its own, this block makes Caddy try to obtain a literal wildcard certificate.
It has no solver for that by default, so issuance retries forever and every
subdomain fails TLS with `SSL_ERROR_INTERNAL_ERROR_ALERT`. Logs show
`"identifier":"*.example.com"` plus `offered=[dns-01]`.

Two working fixes:

### A. Per-subdomain on-demand certificates (no DNS API token)

```caddyfile
{
    on_demand_tls {
        ask http://127.0.0.1:9100/allow
    }
}

*.example.com {
    tls {
        on_demand
    }
    root * /srv/sites/{labels.2}
    file_server
}
```

- `on_demand` is a bare flag. A nested block fails to parse with
  `unknown subdirective: {`.
- Caddy refuses to start on-demand TLS without a permission module:
  `on-demand TLS cannot be enabled without a permission module to prevent abuse`.
- The ask endpoint receives the hostname as a `domain` query parameter, for
  example `GET /allow?domain=demo.example.com`. Return 2xx to allow issuance,
  anything else to refuse. Unknown subdomains then never get a certificate,
  which is the abuse guard.
- `scripts/ask_server.py` is a working implementation: allow only when
  `/srv/sites/<first-label>` exists.
- First visit to a new subdomain pays issuance inline, a few seconds. Crawlers
  may time out and never come back, so a site can be live but invisible to
  search purely because of this.
- On-demand certificates are not guaranteed to persist on disk. After a Caddy
  restart, sites can go cold and re-issue on first visit. A burst of first visits
  can hit ACME rate limits and fail temporarily.

### B. One wildcard certificate via DNS-01 (needs a DNS API token)

```caddyfile
{
    email admin@example.com
}

*.example.com, example.com {
    tls {
        dns cloudflare {env.CLOUDFLARE_API_TOKEN}
    }
    root * /srv/sites/{labels.2}
    file_server
}
```

- This requires a Caddy build with the DNS provider plugin compiled in.
- The block form is required. The one-line form is rejected by some builds.
- One certificate covers every subdomain, issuance happens once, and restarts are
  safe because the certificate lives on disk.
- Test against the Let's Encrypt staging endpoint first, then switch to
  production.

## systemd unit

```ini
[Unit]
Description=Caddy
After=network-online.target
Wants=network-online.target

[Service]
User=root
Environment=HOME=/root
ExecStart=/usr/bin/caddy run --config /etc/caddy/Caddyfile --adapter caddyfile
ExecReload=/usr/bin/caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile
Restart=on-failure
RestartSec=5
LimitNOFILE=1048576

[Install]
WantedBy=multi-user.target
```

- No shell means no PATH: use absolute paths.
- An empty `HOME` makes Caddy store certificates relative to the working
  directory. Set `HOME` or pin `storage file_system /var/lib/caddy`.
- Caddy must run as root, or with `CAP_NET_BIND_SERVICE`, to bind 80/443.

## Runtime routes and their traps

Caddy's admin API can add or replace routes without a reload:

```bash
curl -s http://127.0.0.1:2019/config/ > /tmp/caddy.json
# edit routes in Python, then:
curl -s -X POST http://127.0.0.1:2019/load \
  -H "Content-Type: application/json" \
  --data-binary @/tmp/caddy.json
```

- `POST /load` needs `Content-Type: application/json`. Without it the response is
  `unrecognized config adapter 'x-www-form-urlencoded'`, which reads like a
  malformed config.
- `PUT /config/apps/http/servers/srv0/routes/0` works on some builds and appends
  or replaces unexpectedly on others. Read the live array first and assert every
  original route is still present after the write.
- Changes made through the API are memory only. A restart or reboot reverts to
  the Caddyfile. Either persist them into the file or run a watchdog.
- The wildcard route is terminal. Any exact-host route appended after it will
  never be reached. Insert before it, and fingerprint the failure: `Host`-header
  curl on port 80 returns 308 while the public HTTPS URL returns 404.
- After any change, re-check every existing hostname. A 200 from `POST /load`
  proves parsing, not survival.

## Watchdog pattern

For runtime-only routes, a cron job that checks the live route set and the site
URL, repairs only when broken, and prints nothing when healthy, converts a silent
outage into a self-healing one. Keep it idempotent and silent so it only speaks
when it acted.

## Logs

`journalctl -u caddy --since "10 minutes ago" --no-pager` has the full errors.
`systemctl status` truncates them. The two strings worth grepping first:
`identifier` (which certificate Caddy is trying to obtain) and
`rate limit` (ACME throttling).
