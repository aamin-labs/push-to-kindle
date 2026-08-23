# 06 — Clarify Gmail-to-Kindle polling

**What to build:** Make Gmail message parsing, IMAP polling, Kindle delivery, and processed-message tracking discoverable through domain-specific APIs and typed message identifiers.

**Blocked by:** 05 — Clarify Kindle delivery and rendering.

**Status:** completed

- [x] Public Gmail polling types, functions, and methods have domain-specific names and searchable contracts.
- [x] IMAP UIDs and email message IDs use distinct types where they cross module boundaries.
- [x] IMAP failures start with stable, operation-specific literal prefixes.
- [x] Existing send and dry-run behavior remains covered by colocated tests.
