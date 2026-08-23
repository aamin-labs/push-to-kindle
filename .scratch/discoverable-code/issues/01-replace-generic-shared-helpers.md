# 01 — Replace generic shared helpers with domain adapters

**What to build:** Give JSON state storage and Bear callback operations separate, clearly named homes with typed Bear note IDs, keyword-only operations, colocated tests, and no legacy wrapper aliases.

**Blocked by:** None — can start immediately.

**Status:** completed

- [x] JSON state and Bear callbacks each have one domain-named module.
- [x] Bear note operations use typed IDs and keyword-only semantic arguments.
- [x] Legacy helper wrappers are removed and all callers use the new APIs.
- [x] Colocated adapter tests pass.
