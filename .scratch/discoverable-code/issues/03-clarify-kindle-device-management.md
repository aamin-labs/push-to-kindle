# 03 — Clarify Kindle device management

**What to build:** Make mounted-device documents and manager routes searchable through Kindle-specific names while preserving document listing and manager behavior.

**Blocked by:** None — can start immediately.

**Status:** historical. The checklist below records the original implementation, not current behavior.

Kindle Manager, USB document listing, snippet storage, and their tests were removed on 2026-10-17. See [the current feature map](../../../docs/feature-map.md).

- [x] The device document model and listing APIs use Kindle-specific names and contracts.
- [x] Manager route and launch functions use descriptive names.
- [x] Device filtering, snippets, and the documents API are covered by colocated tests.
- [x] The manager still launches through its existing command.
