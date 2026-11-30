---
name: persiansecure-multi-tenancy
description: Review and preserve organization isolation in PersianSecure APIs, events, and background jobs.
---

Start with `OrgScopedQuerysetMixin` in `backend/apps/accounts/permissions.py` and inspect existing app-specific filters. Scope both list and object actions and validate related IDs on writes. Verify cross-organization access with two organizations and include recording downloads, exports, and WebSocket subscriptions when touched. Preserve explicit superuser behavior.

Reference: [OWASP Cheat Sheet Series](https://cheatsheetseries.owasp.org/).
