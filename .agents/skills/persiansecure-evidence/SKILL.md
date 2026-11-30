---
name: persiansecure-evidence
description: Maintain evidence cases, file integrity, verification, and custody logs in PersianSecure.
---

Trace file reads, `_sha256`, and custody mutations in `backend/apps/evidence/views.py` and its models. Keep hash calculation tied to stored bytes and preserve prior custody entries. Verify scope on case and item actions, parent relationship checks, and behavior for missing or altered files. Use synthetic evidence in tests.
