---
title: "Avoid undecoded Zstandard article downloads"
date: 2026-10-19
tags: [article-extraction, zstd, trafilatura]
---

# Avoid undecoded Zstandard article downloads

## Context

`https://just-be.dev/blog/code-review-sucks-now/` failed with `Could not extract article content from page.` despite being publicly readable.

## Cause

Trafilatura's downloader returned nonempty compressed data decoded as text, beginning with `(�/�`, rather than HTML. The existing requests fallback never ran because the result was nonempty. A separate requests fetch reported `Content-Encoding: zstd` and returned proper HTML.

## Resolution

Use requests with the existing browser headers, timeout, and HTTP status check in [`_fetch_raw_html`](../../article_extraction.py). Keep Trafilatura for extraction, not downloading. This removes the redundant downloader without adding dependencies.

## Verification

The original URL produced an HTML preview successfully, without sending mail:

```bash
.venv/bin/python3 send_to_kindle.py 'https://just-be.dev/blog/code-review-sucks-now/' --dry-run --output-dir /tmp/kindle-debug
.venv/bin/python3 -m unittest discover -v
```

All 37 tests passed. The regression in [`test_article_extraction.py`](../../test_article_extraction.py) supplies corrupt text from the mocked Trafilatura downloader and asserts that only requests is used and its HTTP status is checked. It failed before the fix and passed afterward.
