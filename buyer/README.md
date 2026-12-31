# CloudWise Buyer

Intelligent cloud procurement and FinOps optimization agent.

## Requirements

- Python 3.12
- Shared contracts available in the repository root

## Local setup

Run from the repository root:

    py -3.12 -m venv buyer/.venv
    .\buyer\.venv\Scripts\python.exe -m pip install -r buyer/requirements-dev.txt

## Run the API

    .\buyer\.venv\Scripts\python.exe -m uvicorn buyer.main:app --host 127.0.0.1 --port 8001

- Health: http://127.0.0.1:8001/health
- API documentation: http://127.0.0.1:8001/docs

## Quality checks

    .\buyer\.venv\Scripts\python.exe -m ruff format --check buyer
    .\buyer\.venv\Scripts\python.exe -m ruff check buyer
    .\buyer\.venv\Scripts\python.exe -m mypy --config-file buyer/pyproject.toml buyer
    .\buyer\.venv\Scripts\python.exe -m pytest buyer/tests

## Architecture

- api: HTTP endpoints
- core: configuration and security
- models: shared contract validation
- services: business logic and orchestration
- adapters: external service integrations
- agent: intelligent agent
- tools: agent capabilities
- tests: automated validation

## Current implementation

- FastAPI application and health endpoint
- Environment-based configuration
- Restricted CORS
- Shared JSON Schema validation
- Automated tests and strict static typing

Authentication, decision-making, payment orchestration,
persistence and AWS deployment are planned for subsequent stages.

Schema validation does not grant purchase authorization.
