# Run an apartment search with an assistant

Start with one decision. For example, “Is this apartment worth a visit if the ferry stops running?” A useful answer names the home, shows the evidence and tells you which uncertainty could change the decision.

## Start in a private conversation

Choose the instructions for your assistant. The product guides link to public documentation checked on December 30, 2026. These are format and capability checks. No product account or integration was tested.

| Assistant | Starting point |
| --- | --- |
| [Grok Bot](grok-bot.md) | Give a one-time procedure in chat. Named skills are documented. A direct folder import is unverified. |
| [Hermes Agent](hermes.md) | Use the documented skill folder layout and invoke a registered skill by name, or paste its instructions. |
| [Meta Muse](muse.md) | Request a short interview by message. Use the manual handoff for these files. |
| [Claude Duet](duet.md) | Refer to a skill already configured in Claude or give the procedure in chat. Keep drafts out of connected apps. |
| [ChatGPT Dot](dot.md) | Assign one bounded comparison by message. Use the manual handoff for these files. |

Use this opening with **any** assistant, including one without files or tools. Try fictional data first.

> Use only the material I provide in this conversation. Interview me in short rounds, then show the proposed criteria and unresolved questions. Keep personal details out of reusable instructions. Don't use connected accounts, look up addresses, contact anyone, submit forms, schedule work or send data to other services. Ask for explicit permission for each specific external disclosure. If I enable drafting, show me the exact text here and stop. I handle sending.

Sharing real information with a hosted assistant is itself a disclosure. Before moving data between tools, identify the recipient or service, purpose and exact fields, show a minimal preview and wait for explicit approval. If that permission is absent, use synthetic inputs or keep the work local. Renter approval to research public information, record preferences, draft a message and share information are separate decisions.

## Choose a step

| Decision | Guide | Reusable instructions | Output |
| --- | --- | --- | --- |
| What would rule a home out? | [Intake interview](intake.md) | [apartment-intake](../../skills/apartment-intake/SKILL.md) | Confirmed preferences and open questions |
| What did a source actually say? | [Discovery and freshness](sources.md) | [apartment-sources](../../skills/apartment-sources/SKILL.md) | Source entries and timestamped observations |
| Is this the same unit? What changed? | [Shortlist maintenance](shortlist.md) | [apartment-shortlist](../../skills/apartment-shortlist/SKILL.md) | Merged homes, verdicts and changes |
| Can each traveler get there on time? | [Commutes](commutes.md) | [apartment-commute](../../skills/apartment-commute/SKILL.md) | Options, fallback and weak points per destination |
| What should the map show? | [3D map handoff](map-handoff.md) | [apartment-map](../../skills/apartment-map/SKILL.md) | Private scene or a map brief |
| What still needs asking? | [Drafts and follow-up](drafts.md) | [apartment-drafts](../../skills/apartment-drafts/SKILL.md) | Review copy and a local next step |

Merge before routing so two listings in one building can share the same comparison. Recheck the shortlist when commute evidence arrives. Keep past decisions, including passes, separate from source updates.

The six skill folders contain instruction-only [Agent Skills](https://agentskills.io/specification). Each folder stands alone. A folder in this repository does not register a skill with any product. For example, [Codex documents](https://learn.chatgpt.com/docs/build-skills) repository discovery under `.agents/skills`. The folders here live under `skills/`.

In a plain chat, paste the body below the second `---` plus a sanitized input. Ask for a table if the assistant cannot read the project contracts. A person can then map the reviewed answer to the files. Do not add private examples to a skill.

## Hand off one decision

Use the smallest packet that lets the next assistant answer the question. Show it to the renter before it leaves the current tool. Wait for explicit authorization naming the destination and content. A new assistant should never inherit permission to contact someone or share data.

The following example works as plain text without access to the project.

> **Decision** — Can fictional Pavilion 4B stay on the shortlist?
>
> **Evidence** — On May 1, 2030 the unit sheet quoted $2,400 monthly, one base-rent month free over twelve and $35 mandatory every month. A second quote for the same unit lists $2,200 net. The sheet mentions laundry facilities.
>
> **Limits** — Gross plus fees must be at most $2,500. In-unit laundry is required.
>
> **Return** — Show the paid-month cost, lease average, price-change verdict and next question. Use only this text. No contact, sharing, lookups or drafts.

The recipient should return $2,435 in a normal paid month, $2,235 averaged over the lease, no evidence of a price cut and one open question about in-unit laundry.

## Try the fictional case

All dates, places, quotes, contacts and trips in [Lumen Bay](examples/) are invented. No account, listing lookup, map service or delivery is needed.

1. Read the [household](examples/preferences.json) and [two observations](examples/source-records.json). Ask whether the two prices describe a rent cut.
2. Check the [merged home](examples/listings.json) and [travel options](examples/commutes.json). Ask which route still works if the ferry closes.
3. Compare the [shortlist](examples/shortlist.json), [scene](examples/map-scene.json) and [draft history](examples/drafts.json). Ask what still blocks a visit.

Expected answer — **Pavilion 4B costs $2,435 on the chosen monthly basis.** The $2,200 figure averages the rent concession before fees. Both travelers have an acceptable trip on the sample day, but the second loses that option without the ferry. In-unit laundry remains unverified. Keep the home under review. The follow-up is unsent.

For a local check from the repository root, run the following on the fictional bundle only.

```sh
python3 -B -m aptsearch validate docs/agents/examples
```

The [architecture](../architecture.md#contracts) and [contracts](../../contracts/) define the exchange format. The check catches structural and cross-file mistakes in recognized JSON documents. Review the [separate footprint](examples/footprints.geojson) for the correct location and geometry. Validation cannot establish that a listing is current, a route runs, a recipient is genuine or a renter approved a disclosure.
