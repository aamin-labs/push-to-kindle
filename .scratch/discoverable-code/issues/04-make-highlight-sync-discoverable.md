# 04 — Make highlight synchronization discoverable

**What to build:** Give Kindle clipping parsing, Bear title matching, highlight application, and synchronization results domain-specific APIs and searchable contracts without changing sync behavior.

**Blocked by:** 01 — Replace generic shared helpers with domain adapters.

**Status:** historical. The checklist below records the original implementation, not current behavior.

Highlight synchronization, Bear integration, and their tests were removed on 2026-10-17. See [the current feature map](../../../docs/feature-map.md).

- [x] Public highlight types, functions, and methods have domain-specific names and one-line searchable contracts.
- [x] Bear note IDs remain typed across title matching and note updates.
- [x] Highlight sync errors start with stable, domain-specific literal prefixes.
- [x] Existing update, fallback-note, and dry-run workflows pass through colocated tests.
