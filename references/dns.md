# DNS and Domains

## What DNS does and does not do

DNS maps a name to an address. It does not serve anything. A domain with a
correct A record and no listener on 80/443 behaves exactly like a domain with no
A record from a user's point of view: the page does not load.

The lookup order for a browser request:

1. resolver returns the A/AAAA record for the hostname
2. the browser opens TCP to that IP on port 80 or 443
3. TLS is negotiated on 443
4. the request carries a `Host` header; the proxy uses that header to pick a site

Step 4 is why one IP can host unlimited sites and subdomains. The proxy routes
on the name, not the address.

## Record types

| Type | Maps | Use when |
|---|---|---|
| A | name -> IPv4 | the normal case for a VPS |
| AAAA | name -> IPv6 | only if the server has a global IPv6 address |
| CNAME | name -> another name | managed hosts (Netlify, Pages), never for a bare IP |
| MX | mail routing | only when the domain receives mail |
| TXT | verification, SPF, DMARC | provider asks, or email authentication |
| NS | delegated nameservers | set by the registrar or DNS host |

`@` means the root domain. `*` means every subdomain that has no more specific
record.

## Wildcard records

```
A    @    203.0.113.10
A    *    203.0.113.10
```

With this pair, `anything.example.com` resolves to the server forever, with no
per-site DNS work. This is the cheapest way to offer per-user or per-project
subdomains. The proxy still has to know how to serve each name; DNS only gets
the visitor to the machine.

A wildcard record does not cover the apex, and it does not cover two-level names
like `a.b.example.com` (that needs `*.*` or an explicit record).

## Proxied vs DNS-only

On Cloudflare, each record has a proxy toggle:

- **DNS-only (grey cloud):** Cloudflare answers the lookup and traffic goes
  straight to your server. Caddy completes HTTP-01 challenges normally. This is
  the simple, predictable choice.
- **Proxied (orange cloud):** Cloudflare terminates TLS in front of you. You
  then own an SSL mode decision (Flexible, Full, Full strict) and the origin
  certificate story, and HTTP-01 must still work through the proxy. It is a
  different architecture, not an upgrade. Choose it deliberately.

Verification records for third-party services must stay DNS-only. A proxied
CNAME breaks ownership checks for email and hosting providers.

## Propagation and verification

- `dig +short example.com A` is the ground truth. Do not trust a dashboard
  "saved" state, and do not trust a note from a previous session.
- `dig +short test.example.com` proves the wildcard is live, not just the apex.
- NXDOMAIN means the record was never created. An empty answer with NOERROR
  usually means the record type is wrong.
- TTL only affects caching after a change. New records are usually visible
  within a minute; allow up to an hour before assuming a mistake.
- Check from outside the server when possible (`check-host.net`, a phone on
  mobile data). A local `curl` proves the listener, not the DNS.

## Apex, www, and canonical host

Pick one canonical host and redirect the other:

```caddyfile
example.com {
    redir https://www.example.com{uri} permanent
}

www.example.com {
    reverse_proxy 127.0.0.1:7000
}
```

Two hosts serving identical content without a redirect splits search signals and
doubles cache and certificate work. Decide once and encode it in config.

## Common mistakes

- Adding only the apex record and assuming subdomains work.
- Adding a wildcard but leaving the proxy orange, so the challenge fails.
- Pointing a CNAME at an IP address. CNAME targets are names.
- Changing nameservers at the registrar while records still live at the old DNS
  host, which silently empties the zone.
- Forgetting that mail needs MX plus SPF, DKIM, and DMARC. A domain that only
  hosts a website does not need any of them.
