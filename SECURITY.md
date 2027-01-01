# Security

## Reporting a vulnerability

Please report security problems privately. Use GitHub's private vulnerability reporting on this repository (the **Security** tab, then **Report a vulnerability**). Do not open a public issue for a vulnerability.

Do not include real personal data in a report: no addresses, budgets, saved listings, exports, portal pages or keys. Use invented examples and describe where the problem is.

Include the affected commit or version, the component, steps to reproduce and the impact. We aim to acknowledge reports within a reasonable time and will coordinate a fix and disclosure with you.

## Security model

The app is designed to run on one computer and to keep personal data there.

- **Loopback only.** The local server listens on `127.0.0.1` and refuses every request whose `Host` header is not `127.0.0.1:<port>` or `localhost:<port>`. It also refuses requests whose `Origin` header is present and not one of its own local origins. This blocks DNS rebinding and cross-site requests from other pages in the browser.
- **No outbound requests.** The server makes no network request, and the page's Content Security Policy (`default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`) stops the browser from loading or sending anything elsewhere. Responses also set `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cross-Origin-Resource-Policy: same-origin` and `Cache-Control: no-store`. Request bodies are capped at 5 MB.
- **Personal data stays in the workspace.** Searches, preferences, decisions, drafts and keys live only in the ignored `workspace/` folder (or the folder given by `APTSEARCH_WORKSPACE`). Nothing in the repository should contain personal data; see [CONTRIBUTING.md](CONTRIBUTING.md).
- **Secret hygiene.** Source keys are read only from the environment variable names listed in a source's `requires_env`. They are never written to the workspace, stored in notes or errors, placed in URLs, or printed by the setup check. A source with no valid `source` entry cannot run.
- **Drafts are off by default.** No contract has a state meaning "the system sent it"; the person edits and sends every message.
- **Fetch areas, match locally.** A shortlist, home address or workplace leaves the computer only when the person approves that specific disclosure.

## Out of scope

- Someone with local access to the machine or the `workspace/` folder, or a compromised browser, extension or operating system.
- Data in city packs and source adapters, which is governed by each source's terms and permissions; see [docs/sources/index.md](docs/sources/index.md).
- Vulnerabilities in optional tools the project does not ship, such as `playwright-core`, `axe-core` or Chrome. Report those to their maintainers.
