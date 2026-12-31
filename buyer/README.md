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

## Cloud Intelligence and Decision Engine

The deterministic decision engine evaluates AWS EC2 hosting
optimization offers using shared infrastructure assessment contracts.

### Decision rules

- Apply a 20% safety margin to observed peak resource utilization.
- Respect minimum CPU, memory and storage requirements.
- Restrict recommendations to the same provider, category and service.
- Reject incompatible or unavailable offers.
- Select the lowest-cost eligible offer with positive monthly savings.
- Calculate monthly and annual gross savings using integer BRL cents.
- Return explicit decision reasons and individual offer evaluations.
- Never authorize payments or modify cloud infrastructure.

### Reference scenarios

| Scenario | Expected decision |
| --- | --- |
| Peak memory usage of 13 GiB | Optimize to 16 GiB |
| Peak memory usage of 18 GiB | Maintain 32 GiB |
| Peak memory usage of 30 GiB | Manual capacity review |
| Invalid or duplicate catalog entries | Insufficient data |
| No compatible cost-saving offer | Maintain if current capacity is sufficient |

The reference optimization reduces simulated monthly infrastructure
costs from BRL 900 to BRL 720, representing BRL 180 in monthly
gross savings and BRL 2160 in annual projected gross savings.

### Limitations

The current MVP supports AWS EC2 hosting only. Prices and utilization
data are simulated. Capacity compatibility does not guarantee application
performance. Textual constraints, migration costs, operational risks and
technical requirements must be independently validated before purchase.

Financial authorization, payment execution and cloud resource changes
are outside the decision engine's responsibilities.

## Intelligent Buyer Agent

The Buyer integrates Strands Agents with Amazon Bedrock using Claude
Haiku 4.5 in us-east-1.

The agent retrieves the Seller catalog through a read-only HTTP adapter.
Offers are validated against the shared contract before evaluation.

The deterministic decision engine remains authoritative. The language
model explains the decision without controlling financial authorization,
payment execution or infrastructure changes.

If Bedrock fails or does not invoke the required tool, the service
returns a deterministic explanation.

### Local analysis API

- POST /analysis
- Available in development only.
- Production access remains disabled until authenticated integration.
- Invalid assessments return HTTP 422.
- Seller catalog failures return HTTP 503.

### Real-model evaluation

Start the Seller locally with its testnet recipient configured.
Authenticate an AWS CLI profile with Bedrock invocation permissions.

From the repository root, run:

    python -m buyer.scripts.evaluate_agent

The evaluation uses real Bedrock inference and the local Seller API,
with simulated infrastructure metrics and costs.

| Scenario | Peak memory | Decision | Estimated monthly savings |
| --- | --- | --- | --- |
| Optimization | 13 GiB | Optimize to 16 GiB | BRL 180 |
| Maintain | 18 GiB | Maintain 32 GiB | BRL 0 |

Both scenarios require a Bedrock explanation and verify that no
purchase or payment is authorized or executed.

### Validation checkpoint

- 62 automated tests passed.
- 97.22% combined statement and branch coverage.
- Ruff and Mypy passed.
- Both real-model evaluation scenarios passed.

### Limitations

Infrastructure costs and utilization are simulated.
Estimated savings do not guarantee application performance.
Generated explanations may contain inaccuracies.
Structured deterministic decisions remain authoritative.
Technical validation is required before infrastructure changes.
Authenticated task ownership and financial integration are pending.
