# 05 — Clarify Kindle delivery and rendering

**What to build:** Give SMTP sending, metadata persistence, Kindle HTML rendering, Markdown rendering, and delivery orchestration clear domain homes and explicit delivery outcomes.

**Blocked by:** 01 — Replace generic shared helpers with domain adapters; 02 — Deepen the article extraction module.

**Status:** historical. The checklist below records the original implementation, not current behavior.

Bear integration and snippet metadata persistence were removed on 2026-10-17. SMTP, rendering, and sent/preview outcomes remain in use. See [the current feature map](../../../docs/feature-map.md).

- [x] Public delivery and rendering APIs have domain-specific names and searchable one-line contracts.
- [x] Sent and preview outcomes are explicit states rather than nullable-field combinations.
- [x] String-heavy SMTP and delivery operations use keyword-only semantic arguments.
- [x] URL, file, dry-run, EPUB, metadata, and Bear workflows remain covered by colocated tests.
