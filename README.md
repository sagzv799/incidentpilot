# IncidentPilot

**An AI-powered incident investigation and response platform built with LangChain, LangGraph, and the Model Context Protocol (MCP).**

IncidentPilot explores how autonomous AI agents can investigate production incidents, analyze telemetry, identify potential root causes, and recommend remediation actions while keeping humans in control of operational decisions.

The project is being developed incrementally, with an emphasis on scalable architecture, reliability, observability, and production engineering practices.

## Features

### Multi-Agent Incident Investigation
- Supervisor agent dynamically delegates investigation tasks.
- Specialized agents analyze application metrics and logs.
- Parallel agent execution using LangGraph's `Send` API.
- Iterative investigation with configurable execution limits.
- Root-cause analysis based on collected evidence.

### Alerts
- Prometheus Alertmanager can start investigations automatically.
- Repeated alerts are grouped into one incident, with an hourly limit on new ones.

### MCP Integration
- Independent MCP server exposing operational tools.
- Tool discovery and invocation through LangChain MCP adapters.
- Metrics from Prometheus and logs from Loki, with simulated data for trying it out.

### Persistent Agent Workflows
- PostgreSQL-backed LangGraph checkpointing.
- Durable execution state associated with incident IDs.
- Support for resuming investigations across application restarts.
- Inspection of saved workflow state.

### Human-in-the-Loop
- AI-generated remediation proposals.
- Approval gates implemented using LangGraph interrupts.
- Approval and rejection through resumable workflows.
- Structured remediation proposals and decisions using Pydantic.
- No automatic infrastructure modifications.

## Technology Stack

| Component | Technology |
|---|---|
| Language | Python |
| LLM orchestration | LangChain |
| Stateful workflows | LangGraph |
| Tool integration | MCP |
| API | FastAPI |
| Dashboard | React, TypeScript, Vite |
| Data validation | Pydantic |
| Persistence | PostgreSQL |
| Dependency management | uv |
| Deployment | Docker Compose, Helm |
| Testing | pytest |

## Architecture

```text
Incident Request
       |
       v
LangGraph Supervisor
       |
       +----> Metrics Specialist ----> MCP Metrics Tool
       |
       +----> Logs Specialist ------> MCP Logs Tool
       |
       v
Evidence Aggregation
       |
       v
Root-Cause Analysis
       |
       v
Remediation Planner
       |
       v
Human Approval Gate
       |
       +----> Approved
       |
       +----> Rejected
       |
       v
Persistent Workflow State
       |
       v
PostgreSQL
```

The supervisor controls delegation and routing. Specialized LangChain agents perform investigation tasks using MCP tools, while LangGraph manages execution state, synchronization, and resumability.

## Project Structure

```text
incidentpilot/
├── app/
│   ├── agents/      # Metrics and logs specialists
│   ├── api/         # FastAPI routes and schemas
│   ├── auth/        # Single sign-on, API keys and roles
│   ├── db/          # SQLAlchemy models and sessions
│   ├── graphs/      # LangGraph workflows and command-line runners
│   ├── mcp/         # MCP server and simulated data
│   ├── services/    # Incident lifecycle
│   └── telemetry/   # Prometheus, Loki and simulated sources
├── frontend/        # React dashboard
├── migrations/      # Database changes
├── tests/
├── deploy/helm/     # Kubernetes chart
├── compose.yaml     # PostgreSQL for development
├── compose.deploy.yaml
├── Dockerfile
├── config.example.yaml
└── .env.example
```

## Deploy it

One container runs the dashboard, the API and the investigation worker. It needs
PostgreSQL and access to a model.

### On one server, with Docker Compose

```bash
git clone https://github.com/sagzv799/incidentpilot.git
cd incidentpilot
cp deploy.env.example deploy.env          # add your passwords and keys
cp config.example.yaml config.yaml        # choose models, telemetry and sign-in
docker compose --env-file deploy.env -f compose.deploy.yaml up -d --build --wait app
```

Open `http://localhost:8000` and sign in with your `API_KEY`. Only this computer can
connect. To share it, put an HTTPS proxy in front and set `public_url`.

To upgrade, run `git pull` and the last command again. Database changes are applied
first. Back up the `postgres_data` volume before you upgrade.

### On Kubernetes, with Helm

Create a Secret with your database address and keys, then install the chart:

```bash
kubectl create secret generic incidentpilot-secrets \
  --from-literal=DATABASE_URL='postgresql://user:password@host:5432/incidentpilot' \
  --from-literal=OPENAI_API_KEY='...' \
  --from-literal=API_KEY="$(openssl rand -hex 32)"

helm install incidentpilot deploy/helm/incidentpilot \
  --set existingSecret=incidentpilot-secrets \
  --set image.repository=registry.example.com/incidentpilot \
  --set image.tag=0.2.0
```

Until the first release is published, build the image with `docker build .` and push
it to your own registry. Put the contents of your configuration file under `config`
in a values file. See [values.yaml](deploy/helm/incidentpilot/values.yaml) for the
ingress, replicas and other options.

## Getting Started

These steps are for development.

### Prerequisites

- Python 3.14+ (`uv sync` downloads it if needed)
- [uv](https://docs.astral.sh/uv/)
- Docker and Docker Compose
- An OpenAI API key

### 1. Clone the repository

```bash
git clone https://github.com/sagzv799/incidentpilot.git
cd incidentpilot
```

### 2. Install dependencies

```bash
uv sync --locked
```

### 3. Configure environment variables

```bash
cp .env.example .env
```

Then edit `.env`:

```dotenv
OPENAI_API_KEY=your_openai_api_key
OPENAI_MODEL=gpt-4.1-mini
DATABASE_URL=postgresql://incidentpilot:local_dev_password@localhost:5432/incidentpilot
API_KEY=change_me_to_a_long_random_string
```

`OPENAI_API_KEY` is required for the agents. `API_KEY` is only needed for the REST API, which expects it in the `X-API-Key` header. Generate one with `openssl rand -hex 32`; the API refuses to start with the placeholder.

The database credentials shown are intended only for local development and must match your Docker Compose configuration.

Never commit `.env` or API credentials.

#### Customize it

Copy `config.example.yaml`, edit it, and set `INCIDENTPILOT_CONFIG` to its path.
You can change:

- the model, including any server with an OpenAI-compatible API (Ollama, vLLM)
- the actions IncidentPilot may propose
- how many investigation rounds it may run
- where metrics and logs come from

Environment variables override the file. Use `__` for nested settings, such as
`INVESTIGATION__MAX_ROUNDS=3`.

#### Connect your telemetry

IncidentPilot starts with simulated services. To use real data, fill in the
`telemetry` section of your configuration file:

- **Prometheus**, or anything with its query API, such as Mimir or Thanos
- **Loki** for logs

Access is read-only. The default queries expect a `service` label and common HTTP
metric names, so check them against your own metrics.

Metrics and log lines go to your model provider. Common secrets are removed from
log lines first, but pattern matching can miss some.

#### Set up sign-in

`API_KEY` is a single admin key, meant for trying the app. For an organization,
fill in the `auth` section of your configuration file to use single sign-on with any
OpenID Connect provider (Okta, Entra ID, Google Workspace, Keycloak).

Your provider's groups decide each person's role:

| Role | Can also |
|---|---|
| `viewer` | Read incidents and reports |
| `responder` | Start and retry investigations |
| `approver` | Approve or reject proposals |
| `admin` | Read the audit log |

- People who sign in are recorded under their own name. They can't type another one.
- With an API key, the reviewer name is marked as unverified.
- A role is set at sign-in. Removing someone from a group takes effect when their
  session ends, after 8 hours by default. To end every session at once, change
  `AUTH__OIDC__SESSION_SECRET`.
- Creating, deciding and retrying are saved to an audit log, at `GET /api/v1/audit`.

#### Start investigations from alerts

Add IncidentPilot as an Alertmanager receiver, with an API key that has the
`responder` role:

```yaml
receivers:
  - name: incidentpilot
    webhook_configs:
      - url: https://incidentpilot.example.com/api/v1/webhooks/alertmanager
        send_resolved: true
        http_config:
          authorization:
            credentials_file: /etc/alertmanager/incidentpilot-key
```

Each service with a firing alert gets one incident. Repeats of the same alert are
ignored until it's resolved, so keep `send_resolved` on. Alerts need a `service`
label; change `alerts.service_label` if yours has another name.

### 4. Start PostgreSQL

```bash
docker compose up -d --wait postgres
uv run python -m app.db.migrate
```

The second command creates or updates the tables. Run it again after each upgrade.

### 5. Run the supervisor investigation

```bash
uv run python -m app.graphs.run_supervisor
```

This runs the multi-agent investigation without the human approval workflow.

### 6. Run a persistent investigation

```bash
uv run python -m app.graphs.run_persistent start INC-2001 checkout-api
```

The investigation gathers evidence, generates a remediation proposal, and pauses for human approval.

### 7. Check investigation status

```bash
uv run python -m app.graphs.run_persistent status INC-2001
```

### 8. Approve or reject a proposal

Approve:

```bash
uv run python -m app.graphs.run_persistent resume INC-2001 \
  --approve \
  --reviewer engineer@example.com \
  --reason "Approved for further investigation"
```

Reject:

```bash
uv run python -m app.graphs.run_persistent resume INC-2001 \
  --reject \
  --reviewer engineer@example.com \
  --reason "Additional evidence required"
```

Approval records a decision; it does not execute infrastructure changes.

## Running Tests

```bash
uv run pytest tests/ -v
```

To check code quality:

```bash
uv run ruff check .
```

## Planned Enhancements

- More telemetry sources, such as Datadog and CloudWatch.
- Historical incident analysis using retrieval-augmented generation.
- Structured incident reports and evidence citations.
- LangSmith tracing and agent evaluation datasets.
- Metrics about IncidentPilot itself.

## Security Considerations

IncidentPilot is pre-1.0. See [SECURITY.md](SECURITY.md) before you deploy it.

- AI-generated remediation is not automatically executed.
- The command-line runners don't check who the reviewer is. Limit who can run them.
- There is no separation between teams: everyone with access sees every incident.
- Serve it over HTTPS.

## REST API

IncidentPilot exposes a FastAPI backend for creating, investigating, and reviewing production incidents.

### Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/v1/incidents` | Create an incident and schedule investigation |
| GET | `/api/v1/incidents` | List recent incidents |
| POST | `/api/v1/webhooks/alertmanager` | Start investigations from alerts |
| GET | `/api/v1/services` | List known services |
| GET | `/api/v1/audit` | Read the audit log |
| GET | `/api/v1/incidents/{id}` | Retrieve incident details |
| GET | `/api/v1/incidents/{id}/state` | Retrieve LangGraph execution state |
| POST | `/api/v1/incidents/{id}/decision` | Approve or reject a remediation proposal |
| POST | `/api/v1/incidents/{id}/retry` | Try a failed investigation again |
| GET | `/health` | The process is running |
| GET | `/ready` | The database and worker are available |

### Running the API

Start PostgreSQL:

```bash
docker compose up -d --wait postgres
uv run python -m app.db.migrate
```

Start FastAPI:

```bash
uv run uvicorn app.api.main:app --host 127.0.0.1 --port 8000
```

Access the interactive API documentation at `http://localhost:8000/docs`.

### Running the dashboard

With the API running, start the dashboard in a second terminal (Node.js 24+):

```bash
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173` and enter the `API_KEY` value from your `.env`.

Scripts send their key in the `X-API-Key` header, or as a bearer token.

### How investigations run

The API process also runs a worker that takes incidents from a queue in
PostgreSQL. You can run several copies of the API: each incident has one worker at
a time. If a worker stops, another one continues from the last saved step. Errors
are retried up to `worker.max_attempts` times.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Report vulnerabilities privately, as
described in [SECURITY.md](SECURITY.md).

## License

[Apache License 2.0](LICENSE)
