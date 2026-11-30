---
name: persiansecure-rbac
description: Maintain role permissions, audit events, and permission enforcement in PersianSecure.
---

Read permission definitions in `backend/apps/accounts/models.py` and enforcement in `permissions.py`. Check action-level authorization in views and organization scope independently. Treat frontend visibility as presentation and verify the API directly with permitted and denied roles. Preserve existing audit behavior around sensitive mutations.

References: [DRF permissions](https://www.django-rest-framework.org/api-guide/permissions/), [Django authentication](https://docs.djangoproject.com/en/stable/topics/auth/), [OWASP API Security](https://owasp.org/www-project-api-security/).
