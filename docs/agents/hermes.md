# Hermes Agent

[Search workflow](index.md) · [Shortlist guide](shortlist.md) · [Shortlist skill](../../skills/apartment-shortlist/SKILL.md)

**Documented file format.** The [Hermes skills guide](https://hermesagent.com/docs/user-guide/features/skills) describes skill directories, YAML frontmatter and slash commands. A skill in this collection has the same basic structure.

```text
apartment-shortlist/
└── SKILL.md
```

In a default local Hermes profile, an example category path is `~/.hermes/skills/housing/apartment-shortlist/SKILL.md`. This repository does not configure a profile. Verify the active skill list before using a slash command. A hosted instance may have different access to files.

## Try one comparison

If the skill is already available, use this fictional request.

> /apartment-shortlist Use only the supplied text. Building P lists 4B at $2,400 gross plus $35 required monthly. A second sheet for the same 4B quotes $2,200 net. The cap is $2,500 gross including fees. In-unit laundry is mandatory but absent from both sheets. Show the cost, budget and laundry tests and overall verdict. Do not open apps, write files, share data or contact anyone.

Expected result — one candidate, $2,435 monthly, budget passes, laundry unknown, verdict `check`. Two price bases give no evidence of a price change.

**Manual fallback.** Paste the [skill body](../../skills/apartment-shortlist/SKILL.md) and the request without the slash command. Return the comparison in chat. No provider, file access or automation is implied by a skill. Keep real inputs in approved private storage, obtain explicit authorization before each contact or disclosure and leave all messages as review copies.
