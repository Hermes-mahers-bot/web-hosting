# Managed Static Hosting

For static files, a managed host removes TLS, uptime, and servers entirely. The
trade is that you inherit its deploy rules, its quota model, and its limits on
what a "static" site may run.

## Choosing a host

| Host | Free shape | Watch out for |
|---|---|---|
| Netlify | credit-based, git or CLI deploys | credits are per team, bandwidth dominates |
| Cloudflare Pages | unlimited requests, 500 builds/mo | build minutes, workers limits |
| GitHub Pages | public repos free | no server-side logic, one site per repo |
| Any object store + CDN | pay per GB | cache invalidation and headers are yours |

Decide on three questions: does the site need server-side code, how much
bandwidth per month, and must the repo stay private.

## Netlify deploy shapes

- **Drag and drop:** static files only. No edge functions.
- **CLI:** `npx netlify deploy --prod` from the publish directory. Supports edge
  functions on recent versions.
- **Git:** link a repo, push, build. This is the documented path for edge
  functions and the easiest to reproduce.

Linking to an existing site keeps its URL. Creating a new site creates a new
hostname, so when a CLI asks "create or link", link.

## Publish directory rules

| Repo layout | Base directory | Build command | Publish directory |
|---|---|---|---|
| `index.html` at root | blank | empty | `.` |
| site files in `site/` | blank | empty | `site` |
| site files in `level2/`, base set to it | `level2` | empty | `.` |

The publish directory is relative to the base directory. Base `level2` plus
publish `level2` makes the host look for `level2/level2`, which publishes
nothing and 404s every path.

Put the site in a subdirectory, never the repo root, when the repo also holds
config, notes, or a build script. Everything inside the publish tree is
downloadable, including notes you did not mean to ship.

## Edge functions

- Deploy through git or CLI, not drag and drop.
- Limits on the free plan: 50 ms CPU per request, 512 MB memory, 20 MB bundle,
  and the response must start within 40 s. Network waits do not count as CPU,
  but a chain of upstream calls still has to fit in 40 s.
- Environment variables must be scoped to Functions. A Builds-only variable is
  invisible at runtime and the function silently sees `undefined`.
- Fail loudly on a missing variable: return a 500 that names it.
- Custom `_headers` do not apply to function responses. Set headers in code.
- Test the real function file locally by stubbing the one global it uses, rather
  than re-implementing it. Node 22 has `fetch`, `Request`, and `Response`
  natively.

## Verifying a deploy

```bash
curl -sI https://site.example.com/ | head -1        # 200
curl -s https://site.example.com/robots.txt         # expected content
curl -s https://site.example.com/ | md5sum          # equal to local build
```

- Served bytes equal to the local build is the only proof that the deploy is the
  build you tested.
- A host can show a successful deploy for the latest commit while every path
  404s. Check the URL, not the dashboard badge.

## Telling 404 pages apart

| Response | Meaning |
|---|---|
| plain `Not Found` text, ~50 bytes | hostname not attached to a site, or zero published files |
| branded "Site not found" page | same condition, browser Accept header |
| branded "Page not found" page | site exists, path is missing |

The first two are indistinguishable from outside, so never conclude "nothing is
deployed" from them alone. Ask for the deploy log state.

## Free-tier economics

Netlify's free plan is credit based: roughly 2 credits per 10,000 web requests
and 20 credits per GB of outbound bandwidth, with 300 credits per month, shared
by the whole team. One project can exhaust the pool for every site on the
account. Check the current rates in the provider's docs before quoting numbers,
and remember that bandwidth, not request count, is what a static site spends.

Cheap wins, in order: compress images, scope cache headers to hashed asset paths,
remove `no-store` from `/*`, and cap any rate-limited endpoint.

## Deploy identity pitfalls

Some hosts judge the identity that pushed, not the commit author. A commit
written with the owner's name on both author and committer can still be blocked
if a bot token delivered the push. When a build is blocked for "unrecognized
contributor", the fixes are: have the owner push a trivial commit through the
web UI, trigger a manual deploy, remove the stale contributor entry, or make the
repo public if the plan allows unlimited contributors there.

## Private repo, public site

Repo privacy and site visibility are separate settings. A private repo can serve
a fully public site, and a public repo can serve a password-gated one. Change the
setting the user actually asked about.
