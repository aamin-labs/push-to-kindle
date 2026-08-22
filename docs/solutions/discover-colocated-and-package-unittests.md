---
title: "Discover colocated and package unittest files together"
date: 2026-08-22
tags: [unittest, test-discovery, colocated-tests]
---

# Discover colocated and package unittest files together

## Context

This repository has colocated `test_*.py` files at its root while older workflow tests remain under `tests/`. Running `python3 -m unittest discover -v` initially found only the root tests.

## Cause

Python's standard `unittest` discovery recurses into importable packages. Without `tests/__init__.py`, the nested test directory was not included alongside the root test modules.

## Resolution

Keep `tests/__init__.py` until every workflow test is colocated. The package marker lets one command discover both locations:

```bash
python3 -m unittest discover -v
```

## Verification

The command discovers and passes all 29 current tests, including root modules such as `test_article_extraction.py` and package modules such as `tests.test_gmail_to_kindle`.

## Prevention

When moving tests incrementally, run discovery from the repository root rather than validating the old and new locations separately.
