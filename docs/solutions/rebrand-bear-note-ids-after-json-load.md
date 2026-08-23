---
title: "Rebrand Bear note IDs after loading JSON"
date: 2026-08-22
tags: [python-newtype, bear-note-id, json-boundary, highlight-sync]
---

# Rebrand Bear note IDs after loading JSON

## Context

Kindle title mappings persist Bear note IDs in JSON, but highlight synchronization must keep those IDs distinct from ordinary strings through title matching and note updates.

## Cause

Python `NewType` branding is static only: JSON decoding returns untyped runtime values, so a stored `BearNoteId` becomes an `object` at the persistence boundary.

## Resolution

Validate and rebrand IDs immediately after loading the mapping, before passing it to domain operations:

```python
bear_note_ids_by_title = {
    title: BearNoteId(note_id)
    for title, note_id in stored_bear_map.items()
    if isinstance(note_id, str)
}
```

`match_bear_note_id_for_kindle_title` then accepts and returns `BearNoteId`, and the returned value flows directly into `open_bear_note` and `replace_bear_note_text` in `kindle_highlight_sync.py`.

## Verification

`test_kindle_highlight_sync.py` covers persisted title-map loading, Bear note matching, opening, and replacement. Running `.venv/bin/python -m unittest test_kindle_highlight_sync -v` passes all six tests.

## Prevention

Treat deserialization as a trust boundary: validate primitive values and reconstruct domain types there rather than repeatedly casting at each caller.
