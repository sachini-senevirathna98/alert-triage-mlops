# Evidence

All screenshots are in this folder. The AWS account number is hidden.

## A. Model deployment and inference (50)

| Criterion | Marks | Evidence |
|---|---|---|
| Automated cloud ML pipeline | 10 | [Successful run in Step Functions](01-pipeline-success.png), [pipeline definition](../../infra/pipeline.asl.json), [workflow](../../.github/workflows/train.yml) |
| Evaluation gate and failure test | 10 | [Bad model rejected in the cloud](02-bad-model-rejected.png), [local tests passing](00-tests.png), [gate limits](../../config/gate.json) |
| Registry, versioning and approval | 10 | [Two versions pending with metrics](03-pending.png), [approved with who, when and why](04-approved.png) |
| Separate CI/CD deployment | 10 | [Approved version tested, then made live](05-deploy.png), [workflow](../../.github/workflows/deploy-model.yml) |
| Authenticated inference and verification | 7 | [Unsigned call refused, signed call answered by version 2](06-api-signed-unsigned.png) |
| Rollback strategy | 3 | [Decision note, section 5](../Technical_Decision_Note.pdf) |

## B. Foundation model integration (40)

| Criterion | Marks | Evidence |
|---|---|---|
| Foundation model integration | 10 | [Summary written by the foundation model](06-api-signed-unsigned.png), [only used for real alerts](07-noise.png) |
| Output validation | 8 | [Validation code](../../app/validation.py), [tests with eight kinds of bad answer](../../tests/test_app.py), [test results](00-tests.png) |
| Sensitive data and PII | 8 | [Redaction counts in the reply](06-api-signed-unsigned.png), [redaction code](../../app/redaction.py) |
| Output safety and guardrails | 8 | [Guardrail test](09-guardrail.png), [attack inside a log line](08-prompt-attack.png) |
| Dependency failure | 6 | [Outage: the engineer is still paged with a template](10-outage.png) |

## C. Documentation (10)

| Criterion | Marks | Where |
|---|---|---|
| Architecture diagram | 3 | [architecture.png](../architecture.png) |
| Repository and instructions | 3 | [README](../../README.md) |
| Demonstration | 4 | Video: TO ADD |
