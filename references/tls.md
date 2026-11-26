# TLS and Certificates

## What Caddy does for you

Caddy asks Let's Encrypt for a certificate the first time a site block is
activated, completes an HTTP-01 challenge over port 80, stores the certificate,
and renews it in the background at about two thirds of its 90-day lifetime. No
cron job, no certbot, no reload hook.

Requirements: port 80 reachable from the internet, the hostname resolving to that
machine, and a writable storage directory.

## Reading a certificate

```bash
echo | openssl s_client -connect example.com:443 -servername example.com 2>/dev/null \
  | openssl x509 -noout -subject -issuer -dates -ext subjectAltName
```

- `subjectAltName` lists every name the certificate actually covers. A cert that
  covers the apex but not `www` explains a TLS error on `www` alone.
- `issuer` containing `STAGING` means the staging endpoint is still configured.
  Production issuers are plain Let's Encrypt intermediates.
- `notBefore` close to now means the certificate was just issued, which is normal
  for a new subdomain and for on-demand TLS.

`curl -vI https://host/` shows the handshake error text directly. Useful strings:
`tlsv1 alert internal error` (no certificate was issued), `certificate has
expired`, and `no solvers available` in the Caddy log.

## Let's Encrypt rate limits

From the public documentation, as of 2026:

- 50 new certificates per registered domain per rolling 7 days. All subdomains
  share that pool.
- 5 new certificates per week for one identical set of identifiers. This is the
  one that bites when a crash loop keeps requesting the same name.
- Renewals are exempt from the 50-per-domain cap.
- Failed validation also has limits; repeated failures back off.

Practical consequences:

- On-demand TLS spends one certificate per new subdomain ever visited. Reusing a
  site name is free because the certificate is cached.
- A crash loop with a bad config can burn a week of quota in an hour.
- A wildcard certificate spends one issuance for unlimited subdomains, which is
  why it is worth the DNS-01 setup once you hand out subdomains at scale.

Check the burn rate from public certificate transparency logs:

```bash
curl -s -A "Mozilla/5.0" "https://crt.sh/?q=example.com&output=json" | head -c 500
```

## On-demand vs wildcard

| | On-demand per subdomain | Wildcard via DNS-01 |
|---|---|---|
| Needs DNS API token | no | yes |
| Certificates to manage | one per visited name | one total |
| First visit latency | a few seconds | none |
| Survives restart | not guaranteed on disk | yes |
| Crawler friendly | no, first hit pays | yes |
| Abuse control | ask endpoint | none needed |

Start on-demand for a prototype. Move to wildcard once the subdomain pool is
real, because crawler timeouts and restart amnesia both cost traffic.

## Proxies in front

If a CDN or proxy terminates TLS in front of the origin, the origin still needs
a certificate if the proxy uses Full or Full (strict) mode. Flexible mode
proxies HTTPS to plain HTTP, which is why some setups appear to work while
silently serving unencrypted traffic between proxy and origin.

A TLS error at the browser with a valid origin certificate usually means the
proxy mode is wrong, not that issuance failed. Check both sides before deleting
certificates.

## Renewal failures

Common causes, in order:

1. Port 80 closed, so HTTP-01 cannot complete.
2. The hostname stopped resolving to this server.
3. Another process owns 80/443, so Caddy serves nothing.
4. Storage directory not writable, so the new certificate cannot be saved.
5. Rate limit from repeated failures; check the log, wait, then retry once.

None of these are fixed by restarting in a loop.
