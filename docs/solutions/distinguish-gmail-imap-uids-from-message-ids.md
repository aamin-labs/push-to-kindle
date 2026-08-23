---
title: "Distinguish Gmail IMAP UIDs from email Message-IDs"
date: 2026-08-22
tags: [gmail, imap-uid, message-id, processed-message-tracking]
---

# Distinguish Gmail IMAP UIDs from email Message-IDs

## Context

Gmail-to-Kindle polling needs both the IMAP UID used to fetch and relabel a mailbox message and the `Message-ID` header used to prevent duplicate delivery.

## Cause

Both identifiers arrive as strings, but they have different scope and stability. An IMAP UID belongs to one mailbox, while an email `Message-ID` normally remains stable when the message moves or appears elsewhere. Treating them as interchangeable strings makes accidental swaps invisible.

## Resolution

`gmail_message_parsing.py` defines separate `GmailImapUid` and `GmailEmailMessageId` types. `GmailKindleMessage` carries both across parsing and polling boundaries. `GmailProcessedMessageStore` tracks by `Message-ID` when present and falls back to the IMAP UID only for messages without that header.

## Verification

`test_gmail_to_kindle.py` verifies both typed identifiers after parsing and confirms a delivered message is skipped on the next poll. `.venv/bin/python -m unittest discover` passes all 35 tests.

## Prevention

Brand identifiers that share a primitive representation but differ in scope, and choose any fallback between them once inside the domain-specific persistence adapter.
