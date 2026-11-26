---
name: web-hosting
description: "Use when hosting a site: DNS, HTTPS, subdomains, static or VPS."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos]
metadata:
  hermes:
    tags: [web-hosting, dns, caddy, https, tls, static-sites, vps, subdomains]
    related_skills: [resend-email]
---

# Web Hosting

## Overview

Hosting a website is one chain:

```
domain -> DNS (name -> IP) -> ports 80/443 -> reverse proxy -> app or static directory
```

Every outage is a break in exactly one link. Work the chain in order, verify each
layer with a command before touching the next, and most debugging becomes a
single `curl`.

There are two shapes. Pick one before writing any config:

| Shape | Use when | You own |
|---|---|---|
| Managed static host (Netlify, Cloudflare Pages, GitHub Pages) | static files, no server process, small budget | DNS + a repo |
| Your own VPS (Caddy + systemd) | an app, a database, per-user subdomains, full control | everything below the network |

## When to Use

- Pointing a bought domain at a server.
- Serving a static site, or one subdomain per user or per project.
- HTTPS is broken, or a new subdomain shows a TLS error.
- A site 404s or 502s and you need to find which layer is wrong.
- Choosing between a managed static host and a VPS.

Do not use for: application code, email delivery (see the `resend-email` skill),
or DNS-based ad blocking.

## Facts first

- A server listens on **ports, not names**. DNS only maps a name to an IP. If
  nothing listens on 80/443, the domain resolves and still shows nothing.
- Caddy issues and renews Let's Encrypt certificates automatically over
  HTTP-01, which requires **port 80 reachable from the internet**.
- A wildcard DNS record (`*`) resolves every subdomain to one IP, so one A
  record can serve unlimited per-user sites with no per-site DNS work.
- A wildcard **certificate** (`*.example.com`) is different from a wildcard
  **record** and can only be issued via the DNS-01 challenge, which needs an API
  token for your DNS provider.

## Fast path: static site on a VPS with per-site subdomains

1. **DNS.** `A @ -> SERVER_IP` and `A * -> SERVER_IP`. If Cloudflare, set both to
   DNS-only (grey cloud) so Caddy can answer the HTTP-01 challenge.
   Done when `dig +short example.com` and `dig +short test.example.com` both
   return the server IP.
2. **Proxy.** Caddy owns 80/443 and serves `/srv/sites/<name>/` for
   `<name>.example.com`. Copy the validated config from
   `references/caddy.md`, including the `{labels.N}` root and the TLS block.
   Done when `caddy validate --config Caddyfile` exits 0.
3. **Publish.** Put `index.html` and assets in exactly one clean directory per
   site. Never point a web root at a git clone or a directory holding scripts
   and logs: whatever is in the root becomes downloadable.
   Done when `ls /srv/sites/demo/` lists only files meant to be public.
4. **Verify.** Run `scripts/verify_host.py demo.example.com /srv/sites/demo/index.html`.
   It checks DNS, HTTP status, TLS subject, and the md5 of the served bytes.
   Done when it prints OK for all four.

For one app on the apex, skip the wildcard and use
`example.com { reverse_proxy 127.0.0.1:7000 }`.

## Rules that prevent most outages

1. **Verify the running config, not the file on disk.** After `caddy reload`,
   `curl -s http://127.0.0.1:2019/config/` and grep for the directive you added.
   A failed reload leaves the old config serving while the file looks correct,
   and `systemctl is-active` still says active.
2. **Exact-host routes must come before the wildcard block.** A `*.example.com`
   site block is terminal: it answers first and everything after it never runs.
   If the host is listed but the URL 404s with an empty body while
   `curl -H "Host: sub.example.com" http://127.0.0.1/` returns 308, the cause is
   route order, not TLS, DNS, or the app.
3. **Know where your routes live before restarting Caddy.** Routes added through
   the admin API exist only in memory. `systemctl restart caddy` drops them all
   and the sites 404 until something re-adds them. Persist them into the
   Caddyfile, or install a watchdog.
4. **Check the certificate, not the padlock story.** `openssl s_client` gives
   subject, issuer, and dates. Staging issuers say STAGING in the name.
5. **Never report a site live before its own URL answers 200.** And compare
   `md5sum` of the served bytes with the local build. "I copied the files" is
   not evidence; the hash is.
6. **One command per sudo handoff.** Multi-line pastes with quotes, pipes, or
   `$(...)` get mangled in chat. Stage the file yourself, then hand over a
   single short command such as
   `sudo install -m 644 /tmp/Caddyfile.new /etc/caddy/Caddyfile`.

## Common Pitfalls

1. **Wildcard site block without on-demand TLS or DNS-01.** Caddy tries to buy
   a literal `*.example.com` certificate, has no solver, and retries forever.
   Logs show `identifier":"*.example.com"` and `offered=[dns-01]`. Fix by
   forcing per-subdomain HTTP-01 via `tls { on_demand }` plus an ask endpoint,
   or by moving to a DNS-01 wildcard.
2. **`{labels.0}` instead of `{labels.2}`.** Labels are indexed from the right:
   for `site.example.com`, `labels.0` is `com`, `labels.2` is `site`. The wrong
   index serves 404s with an empty body while TLS works fine.
3. **On-demand TLS without a permission module.** Caddy refuses to provision:
   `on-demand TLS cannot be enabled without a permission module`. Add the global
   `{ on_demand_tls { ask ... } }` block and run something that answers it.
   The ask request carries the hostname as a `domain` query parameter.
4. **First visit to a new on-demand subdomain fails for a few seconds.** That is
   issuance happening inline, not a bug. A persistent TLS error is the wildcard
   trap above. On-demand certificates may be memory-only, in which case a Caddy
   restart makes every site cold again.
5. **Certificate covers the apex but not `www`.** `systemctl restart` does not
   reliably re-trigger issuance. Check the certificate SANs and the stored cert
   JSON before blaming DNS.
6. **Systemd unit with no `User=` or `HOME`.** Caddy falls back to a
   cwd-relative storage path (`./caddy`), logs `$HOME environment variable is
   empty`, and re-issues certificates it already had. Set `User=` or
   `Environment=HOME=/root` or pin `storage file_system /var/lib/caddy`.
7. **Port 80 closed in the firewall.** Certificate issuance and HTTP traffic
   both fail, often silently. `ufw allow 80,443/tcp`.
8. **Serving a directory that contains scripts, logs, or `.git`.** Python's
   `http.server`, `file_server`, and every static host publish every file in the
   root. Split into `site/` (public) and everything else one level up.
9. **A download directory with no `index.html`.** `/file.zip` works, `/` 404s,
   and any uptime checker pointed at `/` calls the site broken. Add a small
   index page.
10. **Trusting a managed host's free tier without checking its meter.** Netlify's
    free plan is credit-based: roughly 2 credits per 10,000 requests and 20
    credits per GB of outbound bandwidth, shared by the whole team. A single
    uncompressed 1 MB image re-fetched on every view drains it. Verify current
    rates against the provider's docs before quoting numbers.

## Verification Checklist

- [ ] `dig +short <name>` returns the expected IP for apex and for one subdomain
- [ ] `caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile` exits 0
- [ ] `curl -s http://127.0.0.1:2019/config/` shows the directive you just added
- [ ] `curl -o /dev/null -w "%{http_code}" https://<host>/` returns 200, and 404
      only where a 404 is intended
- [ ] `scripts/verify_host.py` prints OK for DNS, status, TLS, and md5
- [ ] every other hostname on the box still returns its previous status code
- [ ] `ss -tlnp` shows the proxy on 0.0.0.0:80 and 0.0.0.0:443, not 127.0.0.1

## References

- `references/dns.md`: record types, wildcard records, proxied vs DNS-only,
  propagation and verification.
- `references/caddy.md`: reverse proxy, static roots, wildcard subdomains,
  on-demand TLS with an ask endpoint, DNS-01 wildcard certificates, systemd,
  runtime routes and watchdogs.
- `references/static-hosting.md`: Netlify and similar hosts, publish directory
  rules, edge functions, deploy verification, telling 404 faces apart.
- `references/tls.md`: Let's Encrypt rate limits, staging vs production, reading
  certificate fields, renewal behavior.
- `scripts/ask_server.py`: minimal on-demand TLS permission endpoint.
- `scripts/verify_host.py`: DNS + HTTP + TLS + md5 verifier, stdlib only.
