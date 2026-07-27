# Azure Streaming GenAI Underwriting Service

A production-shaped FastAPI service that streams a validated, structured
insurance underwriting note from Azure OpenAI.

> Demonstration only. The generated note is decision support, not an automated
> insurance decision. Do not use protected-class attributes or real customer
> data in this sample.

## Included engineering controls

- stateless request lifecycle and Server-Sent Events (SSE);
- prompt templates, versions, deterministic A/B assignment and regression tests;
- Pydantic JSON-schema validation and bounded repair retries;
- exact TTL caching plus an optional semantic-cache adapter;
- complexity-based routing between economical and capable deployments;
- environment configuration, Entra ID/managed identity and Key Vault support;
- Docker and Azure Container Apps deployment;
- structured logs, Application Insights integration, token/cost capture and evals.

## Local quick start

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --port 8000
```

The default provider is `mock`, so the service works before Azure resources are
created.

```powershell
curl.exe http://localhost:8000/health
curl.exe -N -X POST http://localhost:8000/v1/underwriting/stream `
  -H "Content-Type: application/json" `
  --data-binary "@examples/request.json"
```

Interactive API documentation: <http://localhost:8000/docs>

See `Azure_Underwriting_Service_Execution_Guide.docx` for complete Azure resource
creation, VS Code execution, model deployment, managed identity, Key Vault,
Application Insights, Container Apps deployment, testing and cleanup.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness and configuration status |
| GET | `/ready` | Dependency readiness |
| GET | `/v1/prompts` | Active prompt versions and A/B allocation |
| POST | `/v1/underwriting` | Validated non-streaming note |
| POST | `/v1/underwriting/stream` | SSE stream ending in a validated final event |
| GET | `/metrics` | Prometheus-format service metrics |

## SSE contract

Events are `meta`, `delta`, `repair`, `final`, `error`, and `done`. A client must
use the `final` event as the authoritative result; `delta` events are an
unvalidated preview.

## Test

```powershell
pytest -q
python scripts/evaluate.py
```

## Security

- Prefer Microsoft Entra ID locally and managed identity in Azure.
- Never place secrets in source code, Docker images or Git.
- The Container Apps deployment is internal by default in the supplied Bicep.
- Do not log application inputs or model outputs in production without an
  approved data-handling policy.

