# Data Extraction Service

A Django REST Framework backend that implements the extraction-job workflow described in the public `TEST-GUIDELINES-V1.md` document. It exposes job lifecycle endpoints, seeded-data friendly APIs, a Swagger UI page, and an optional dashboard for lightweight data visualization.

## Features

- Extraction jobs with lifecycle states: `pending`, `in_progress`, `completed`, `cancelled`, `failed`
- Result storage for extracted contact-style records
- Endpoints for start, status, results, cancel, remove, job listing, statistics, and health
- Deterministic mock provider for local and test-friendly "real extraction" flows
- Swagger UI at `/api/docs/` backed by a live OpenAPI schema at `/api/schema/`
- Optional reviewer dashboard at `/dashboard/`
- Automated API tests aligned with the testing guideline

## Assumption

The SharePoint task document linked in the brief required Microsoft sign-in from this environment, so the implementation follows the publicly accessible extraction-service guideline and models the upstream system as a mock CRM/contact source.

## Tech Stack

- Python 3.10+
- Django 5.2
- Django REST Framework 3.16
- SQLite for zero-config local setup

## Quick Start

1. Create and activate a virtual environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Copy the example environment file and adjust values if needed:

```bash
copy .env.example .env
```

4. Run migrations:

```bash
python manage.py migrate
```

5. Start the development server:

```bash
python manage.py runserver
```

## Default Demo Tokens

- `demo-token`
- `qa-token`

Simulation tokens for testing failure paths:

- `downstream-down` -> marks the job as `failed`
- `rate-limit-demo` -> marks the job as `failed` with a rate-limit message

## API Documentation

- Swagger UI: `http://127.0.0.1:8000/api/docs/`
- OpenAPI schema: `http://127.0.0.1:8000/api/schema/`

The Swagger UI template uses the official Swagger UI CDN while the raw schema is always served locally by Django.

## Optional Visualization

- Dashboard: `http://127.0.0.1:8000/dashboard/`

## Main Endpoints

- `POST /api/v1/scan/start`
- `GET /api/v1/scan/status/<job_id>`
- `GET /api/v1/scan/result/<job_id>`
- `POST /api/v1/scan/cancel/<job_id>`
- `DELETE /api/v1/scan/remove/<job_id>`
- `GET /api/v1/jobs/jobs`
- `GET /api/v1/jobs/statistics`
- `GET /api/v1/health`

## Sample Request

```bash
curl -X POST http://127.0.0.1:8000/api/v1/scan/start ^
  -H "Content-Type: application/json" ^
  -d "{\"api_token\":\"demo-token\",\"source\":\"mock_crm\",\"requested_limit\":5}"
```

## Running Tests

```bash
python manage.py test
```

## Design Notes

- The API still preserves the asynchronous job contract expected by the guideline, including status polling, cancellation rules, and cleanup behavior.
- The external provider is intentionally mocked so you can run the full project without extra credentials.
- Tokens are hashed before persistence; raw tokens are never stored in the database.
