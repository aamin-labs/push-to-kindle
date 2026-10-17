---
title: "Discover colocated and package unittest files together"
date: 2026-08-22
tags: [unittest, test-discovery, colocated-tests]
---

# Discover colocated and package unittest files together

## Context

At the time of this fix, the repository had colocated `test_*.py` files at its root while older workflow tests remained under `tests/`. Running `python3 -m unittest discover -v` initially found only the root tests.

## Cause

Python's standard `unittest` discovery recurses into importable packages. Without `tests/__init__.py`, the nested test directory was not included alongside the root test modules.

## Resolution

During that migration, `tests/__init__.py` kept the nested workflow tests discoverable. The package marker lets one command discover both locations:

```bash
python3 -m unittest discover -v
```

## Verification

At the time of the fix, the command discovered and passed all 29 tests, including root modules such as `test_article_extraction.py` and package modules such as `tests.test_gmail_to_kindle`.

## Prevention

When moving tests incrementally, run discovery from the repository root rather than validating the old and new locations separately.

## Current layout

The workflow tests are now colocated at the root. Use `.venv/bin/python3 -m unittest discover -v` for the current suite. See [the feature map](../feature-map.md) for current coverage and integration boundaries. The counts and package paths above describe the historical fix.
