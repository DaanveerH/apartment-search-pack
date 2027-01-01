# Claude Duet

[Search workflow](index.md) · [Draft guide](drafts.md) · [Draft skill](../../skills/apartment-drafts/SKILL.md)

**Documented capability.** [Claude Duet's guide](https://support.claude.com/en/articles/17631495-get-started-with-claude-duet) says it uses skills already configured in Claude. [Claude's custom skill guide](https://support.claude.com/en/articles/12512198-how-to-create-custom-skills) describes a ZIP with one top-level skill folder containing the Markdown instructions and required name and description. This is a Claude account workflow. A direct ZIP importer in Duet has not been verified.

Each folder here is a separate skill. If one is already enabled in Claude, name it and specify the output. Otherwise use the **manual fallback** of copying its Markdown body into a one-time message. No ZIP or account change is necessary for this test.

## Try a showing request

> Use apartment-drafts for fictional Pavilion 4B. I enable a text draft for review only. Ask if the laundry is inside the apartment and whether Saturday May 4, 2030 at 14:00 UTC works. The intended recipient is the fictional leasing desk at tours@pavilion.example. Put the proposed subject and body in this chat only. No inbox, email draft creation, calendar change, browser, routine, booking, sharing or sending.

Expected result — an unsent request with the proposed time, a question about laundry and no assertion that the tour is booked. “Looks good” leaves it unsent.

Duet documents that some changes, including saving an email draft, may proceed without a prompt. Keep the instruction **in chat only** even when app permissions exist. Require explicit approval for each contact or disclosure, with exact content and destination. The renter handles delivery. Use a fresh review for changes and follow-ups.
