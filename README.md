# spa-bulk-prefill

An agent skill for bulk-prefilling form drafts in a logged-in SPA / legacy web platform through its own REST API — no public API needed.

## What it does

- Scans a Vue/React SPA's JS bundles to recover its REST endpoints and request conventions.
- Reuses the user's live browser session (SSO ticket / cookie) to obtain an API token.
- Reads each form's server-side config to map required fields, dictionaries, cascades, subforms, and attachments.
- Writes **draft** records through the platform's own save endpoint, verifies them, and hands a ledger to a human for final review and submission.

Built from a real engagement: 9 contracts × 4 forms = 36 drafts, including attachments, batch-updated names, and read-back verification.

## Install

Copy `spa-bulk-prefill/` into your agent's skills directory:

```bash
cp -r spa-bulk-prefill ~/.workbuddy/skills/
```

Then ask the agent to batch-prefill records in a web platform; the skill fires from its description.

## Contents

| File | Purpose |
|---|---|
| `SKILL.md` | Main flow, hard boundaries, pitfalls |
| `references/recon-and-auth.md` | Bundle scanning, session token recovery, SSO exchange |
| `references/form-config-and-save.md` | Form config schema, save payload, subforms, attachments |
| `references/case-study.md` | Sanitized run with concrete failure modes |
| `scripts/scan_spa_endpoints.py` | Download bundles and list API paths |

## Safety

The skill is deliberately draft-only and human-in-the-loop: it never starts approval workflows or clicks final submit, never prints credentials, and requires reporting every created record ID and placeholder for review.

## License

MIT
