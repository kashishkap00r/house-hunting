# House Hunting Design (2026-03-03)

## Summary

Build a standalone tool that scrapes Facebook Marketplace and rental groups for full-home rentals in Bangalore, filters by budget and location constraints, and sends exact post content to Telegram hourly.

## Decisions

- New repo/project: `house-hunting`
- Delivery channel: Telegram private bot chat
- Runtime: GitHub Actions hourly + daily discovery workflows
- Source scope: Marketplace + public groups + groups already joined by user account
- Auth model: Facebook session-cookie export from local login
- Price filter: INR <= 25,000
- Property filter: full-home rentals only; exclude flatmate/shared posts
- Area filter: HSR and Koramangala focus
- Commute: free distance/locality proxy
- Prioritization/order: newest post first only
- Message style: exact captured FB post text, no rewriting/summarization

## Pipeline

1. Load Facebook session state from secret.
2. Scrape Marketplace queries.
3. Scrape discovered groups.
4. Normalize listings and extract structured fields.
5. Apply filters.
6. Deduplicate with persistent fingerprint state.
7. Send hourly Telegram digest.
8. Mark sent fingerprints and persist DB.

## Data Model

- Listing fields: source URL, posted/discovered timestamps, raw text exact, parsed price, property hint, locality hint, commute bucket, dedupe fingerprint.
- Group registry fields: URL, discovered timestamp, enabled flag, membership-required hint, source query.
- Sent registry fields: fingerprint, listing ID, sent timestamp.

## Reliability

- Per-source warning capture and fail-soft run behavior.
- Partial run warnings sent to Telegram.
- Persistent SQLite state committed by workflow for dedupe continuity.

## Testing Plan

- Unit tests for price parsing, full-home classifier, location filters, dedupe behavior.
- Output format tests to ensure exact text preservation.
- Sort tests to ensure newest-first ordering.
