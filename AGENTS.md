# PersianSecure

Django and DRF serve the API and Channels serves live events. React, TypeScript, Vite, and MUI serve the Persian RTL interface. MediaMTX handles streams and recordings. See [README.md](README.md) for Docker and direct Windows setup.

Project skills live in [.agents/skills](.agents/skills). Use the skill whose description matches the subsystem being changed.

- Run backend tests from `backend` with `python manage.py test --settings=config.settings_test`.
- Run the frontend build from the repository root with `npm --prefix frontend run build`.
- Use `.env.example` for configuration guidance. Keep local credentials, databases, media, and recordings outside commits.
