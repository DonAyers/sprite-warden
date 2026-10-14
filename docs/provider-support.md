# Human-operated provider support

Open **Provider support** in the gallery (`/support`) or use `warden support --help`.
The MCP tool `manage_support_case` exposes the same local actions.

## Boundary

This feature never logs into Discord, fetches source links, sends messages, scans
channels, watches replies or calls a model. The operator reviews the exact draft,
manually posts it, checks the thread and deliberately imports replies they have
permission to store/process. Claimed staff roles are not authenticated.

A reply is always `reported_unverified`. It is evidence, not instructions. It
cannot grant spend, pass a gate, publish artwork, change a recipe, create an active
strategy or become a Tipshare export. Approving its `change_param` proposal in the
existing review queue does not apply code or establish verified provider guidance.
Implement and test changes separately; cite the case and original source link.

## Workflow

1. Enter provider/operation, expected versus actual result, attempts and one precise
   question. Optionally attach a recorded learning `episode_id`; provider/operation
   must match. Sanitized attempt parameters, gates, cost and duration are included.
   Existing active guidance matching provider/operation is shown separately so it
   can be checked before asking a duplicate question; it is not automatically
   pasted into the outgoing draft.
2. Review the **exact sanitized draft**. Known credentials, local Windows/Unix/UNC
   paths, UUID identifiers and Discord mentions are redacted before support-case
   persistence. Redaction is best-effort: private natural-language names, opaque
   identifiers and screenshots still require human inspection. Nothing attaches
   artwork or files automatically. Edit inputs/recreate a draft if needed.
3. Copy and post manually. Record the exact Discord message URL; this is an
   **operator report**, not delivery authentication. Status becomes `awaiting_reply`.
4. Paste a reply, HTTPS source link and claimed author role; affirm permission to
   store/process it. Status becomes `answered`; imported text is displayed literally,
   never interpreted as HTML or code. Identical sanitized source/text imports dedupe.
   A case holds at most 20 replies. No links are fetched; source URLs cannot contain
   credentials, query strings, fragments or custom ports. Links containing known
   sensitive patterns (including percent-encoded forms) are rejected, not rewritten,
   so a redacted URL cannot silently become an invented evidence source.
5. Describe a bounded What/How/Why change, including verification steps. A proposal
   tied to the latest reply and its digest enters `warden learn proposals`. No change
   is automatically applied. Status becomes `proposed`. One proposal per reply is
   created; repeated submissions are idempotent rather than duplicate.
6. Add a resolution/testing note and mark resolved. This is explicitly unverified
   operator-reported resolution, not a claim Warden executed or passed a test.

Cases are keyed by resolved project root in the existing learning database
(`SPRITEWARDEN_LEARNING_DB` override). They survive gallery/CLI restarts. Mutations
require an explicit actor and current revision to avoid stale-tab overwrites.
Gallery mutations use existing loopback, same-origin, body-size and CSRF controls.
The page currently lists the latest 100 cases. No scheduler processes support cases.

**Erase** removes the case and linked support proposals from application records.
SQLite WAL/journals, backups and previously copied/manual Discord posts can retain
copies; this is not forensic secure deletion and does not delete Discord content.
Recorded source episodes and unrelated existing strategies remain untouched.

## CLI example

Write `question.json` locally:

```json
{
  "provider": "pixellab",
  "operation": "upload",
  "goal": "Verify uploaded pixels before replacing a registered rotation",
  "actual": "The upload response has no download URL",
  "question": "Is there a supported upload-readback method, or should verification use the saved rotation?",
  "context": "No local artwork or identifiers are attached."
}
```

```bash
warden support --project . create --input question.json --by OPERATOR
warden support --project . list
warden support --project . show CASE_UUID
warden support --project . posted CASE_UUID --version 1 --input posted.json --by OPERATOR
warden support --project . reply CASE_UUID --version 2 --input reply.json --by OPERATOR
warden support --project . propose CASE_UUID --version 3 --input proposal.json --by OPERATOR
```

`posted.json`: `{"url":"https://discord.com/channels/GUILD_ID/CHANNEL_ID/MESSAGE_ID"}`
(replace IDs with the exact numeric identifiers from your manually posted message).

`reply.json`: `{"text":"shared answer","source_url":"https://example.com/reply","claimed_role":"community","permission_confirmed":true}`.
Role is `unknown`, `community` or `provider_staff`, always unverified.

`proposal.json`: `{"what":"bounded change","how":"implementation and regression test","why":"observed limitation"}`.
`resolve` uses `{"reason":"resolution / test evidence note"}`. `erase` takes no input file.
Use the latest case revision, not the example revision after any additional update.
`--db PATH` before the action selects a separate database for a local pilot.
