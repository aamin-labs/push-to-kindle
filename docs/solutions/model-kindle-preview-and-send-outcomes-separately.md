---
title: "Model Kindle preview and send outcomes separately"
date: 2026-08-22
tags: [kindle-delivery, discriminated-union, dry-run, python-dataclass]
---

# Model Kindle preview and send outcomes separately

## Context

Kindle delivery previously returned one result with a format string plus nullable output and Bear fields. Callers had to compare `delivered_format == "dry-run"` before they could safely use `output_path`.

## Cause

One dataclass represented two incompatible states: a completed send and a dry-run preview. Nullable fields and string conventions carried constraints that the type did not express.

## Resolution

`kindle_delivery.py` defines separate `KindleSentDelivery` and `KindlePreviewDelivery` dataclasses under the `KindleDeliveryOutcome` union. Every preview requires a `preview_path` and `preview_format`; completed sends instead carry their `kindle_format` and optional send side effects.

Callers branch on the state type:

```python
if isinstance(result, KindlePreviewDelivery):
    print(result.preview_path)
else:
    print(result.kindle_format)
```

## Verification

`test_kindle_delivery.py` covers URL, local file, HTML preview, EPUB, metadata, and Bear workflows against the explicit states. `.venv/bin/python -m unittest discover` passes all 33 tests.

## Prevention

When fields are required only in one operational mode, introduce a state-specific dataclass instead of adding another nullable field or magic format value.
