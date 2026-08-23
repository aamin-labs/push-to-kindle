# 07 — Consolidate CLI bootstrapping and searchable failures

**What to build:** Give every Kindle command one shared environment-loading definition and unique command-specific failures while preserving current arguments and exit behavior.

**Blocked by:** 04 — Make highlight synchronization discoverable; 05 — Clarify Kindle delivery and rendering; 06 — Clarify Gmail-to-Kindle polling.

**Status:** completed

- [x] Environment loading has one definition used by all Kindle commands.
- [x] Remaining compatibility aliases and duplicate bootstrapping functions are removed.
- [x] Each command emits a stable, unique literal error prefix.
- [x] Existing command arguments, successful behavior, and failure exit codes remain unchanged.
