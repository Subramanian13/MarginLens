# Local development

## Start and stop

Run `./scripts/start-demo.sh` from the repository root. Docker Compose starts the frontend, FastAPI and PostgreSQL. The script applies migrations, generates and validates the default synthetic dataset, seeds Meridian alongside the reference dataset, and checks the running endpoints. The dashboard is at [localhost:5173](http://localhost:5173) and the API schema at [localhost:8000/docs](http://localhost:8000/docs).

The defaults bind the browser-facing services to loopback and use local development credentials for the internal database. PostgreSQL applies its initial credentials when the named volume is first created. Copy [the example environment](../.env.example) to an ignored local `.env` only if you need configuration. If credentials contain URL-reserved characters, supply a percent-encoded `DATABASE_URL`.

To use alternate ports, set these variables when starting the stack.

```sh
COMPOSE_PROJECT_NAME=marginlens-review BACKEND_PORT=8036 FRONTEND_PORT=5186 \
  BACKEND_URL=http://localhost:8036 FRONTEND_URL=http://localhost:5186 \
  ./scripts/start-demo.sh
```

`BACKEND_URL` and `FRONTEND_URL` tell the smoke check which endpoints to contact. If you use a custom hostname, also set `VITE_API_BASE_URL` and `CORS_ORIGINS` accordingly. `docker compose down` keeps the database volume. Use the same project name when stopping an alternate stack.

If Docker has exhausted its default address pools, create an ignored `compose.override.yaml` with a locally unused subnet. Both startup modes use the override when present.

```yaml
networks:
  default:
    ipam:
      config:
        - subnet: 10.255.245.0/24
```

## Optional AI and developer view

Set `OPENAI_API_KEY` securely in the ignored root `.env` or export it from a secret manager. Set the generation and review model aliases if your OpenAI project requires different compatible models. Start the AI-enabled stack.

```sh
AI_ENABLED=true ./scripts/start-demo.sh --ai
```

Check [the availability endpoint](http://localhost:8000/api/v1/demo/ai/availability). It reports whether the local integration is configured, while model availability and permission are confirmed when a real request runs. The dashboard continues to serve deterministic data if the provider is unavailable. Switch back to the deterministic configuration with `./scripts/start-demo.sh`.

Set a dedicated `DEVELOPER_ACCESS_TOKEN` of at least 32 characters in the ignored environment to use the developer page. This command enables observability without making paid requests.

```sh
AI_ENABLED=false OBSERVABILITY_ENABLED=true ./scripts/start-demo.sh --ai
```

Open [the developer page](http://localhost:5173/developer) and enter the token there. You can set `AI_ENABLED=true` with a configured provider to also collect AI metrics. [Access and metrics](OBSERVABILITY.md)

## Generate and seed the financial dataset

The startup script handles database migration and seeding. Inspect or regenerate the default data after startup with:

```sh
docker compose exec -T backend .venv/bin/alembic current
docker compose exec -T backend .venv/bin/alembic check
docker compose exec -T backend .venv/bin/python -m app.financial.cli generate --seed 620 > data/synthetic.json
docker compose exec -T backend .venv/bin/python -m app.financial.cli validate - < data/synthetic.json
docker compose exec -T backend .venv/bin/python -m app.financial.cli summary - < data/synthetic.json
docker compose exec -T backend .venv/bin/python -m app.benchmarking.cli
```

Identical seeds are safe to repeat. Use a fresh database for a different seed because generated IDs are stable and conflicting records abort insertion. The generated JSON is ignored. [Reference manifest](../data/synthetic-manifest.json) · [Data methodology](DATA_METHODOLOGY.md)

## Tests and build

Start the Compose database before running the complete backend suite from the repository root. The integration tests create isolated PostgreSQL schemas.

```sh
docker compose run --rm --no-deps \
  --volume "$PWD/backend/tests:/app/tests:ro" \
  -e MARGINLENS_TEST_DATABASE=1 backend \
  sh -c 'uv sync --locked && uv run --locked pytest -q'

docker compose run --rm --no-deps frontend sh -c 'npm test && npm run build'
./scripts/verify-local.sh
```

For native development use Python 3.12–3.14 and uv, and Node 22.12 or newer with npm. The Docker image uses Node 24. Run `uv sync --locked && uv run --locked pytest` under `backend/` for the service tests that do not require PostgreSQL. Under `frontend/` run `npm ci`, `npm test` and `npm run build`.

The routine suites use mocked AI and do not make paid requests. You can validate the evaluation case inventory or replay a prior capture offline from `backend/`.

```sh
uv run --locked python -m app.ai.evaluation
uv run --locked python -m app.ai.evaluation --replay ../docs/AI_EVALUATION_INITIAL.json
```

Live evaluation uses an explicit opt-in, available models and a configured key. Use the [evaluation report](AI_EVALUATION.md) for the supported commands, budget and results.

## Demo maintenance

Ordinary editing uses the Business profile and preserves history. The development reset permanently clears one selected demo company's customer revisions and proposals. Close that company’s active workspace first.

```sh
docker compose exec -T backend .venv/bin/python -m app.memory.reset_demo --company SME-004 --confirm SME-004
```

For API exploration, use the local [OpenAPI UI](http://localhost:8000/docs). Responses are scoped by demo company and statement. Expense and benchmark APIs expose eligible aggregates. Requests for unrecognised or mismatched scopes return 404.
