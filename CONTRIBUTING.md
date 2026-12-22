# Contributing to IncidentPilot

Bug reports, fixes, integrations and documentation are all welcome. For a large
change, open an issue first so we can agree on the approach.

## Set up

Follow [Getting Started](README.md#getting-started), then install the dashboard:

```bash
cd frontend
npm ci
```

## Check your change

CI runs these on every pull request:

```bash
uv run ruff check .
uv run mypy app
uv run pytest

cd frontend
npm run lint
npm run build
```

The tests use fake models, so you don't need an OpenAI key to run them.

The queue tests need PostgreSQL and are skipped without it. **They delete all
incidents**, so point them at a database made for testing:

```bash
docker compose exec postgres createdb -U incidentpilot incidentpilot_test
TEST_DATABASE_URL=postgresql://incidentpilot:local_dev_password@localhost:5432/incidentpilot_test uv run pytest
```

If you change `app/db/models.py`, add a migration with
`uv run alembic revision --autogenerate -m "what changed"` and review it.

## Ground rules

- **People stay in control.** IncidentPilot records approvals; it doesn't change
  infrastructure. A change to that needs a design discussion first.
- **Telemetry is untrusted input.** Logs can contain text written by an attacker.
  Pass it to a model as data, never as instructions.
- **No secrets or real telemetry** in code, tests, issues or pull requests.
- Add a test for each bug fix or new behavior.

By contributing, you agree that your contribution is licensed under the
[Apache License 2.0](LICENSE).

## Release a version

1. Set the version in `pyproject.toml`, `app/api/main.py` and the chart's
   `appVersion`.
2. Push a matching tag, such as `v0.2.0`. A workflow publishes the image to the
   GitHub Container Registry.
3. After the first release, make the package public in its GitHub settings.
