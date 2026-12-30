# Evidence

Save screenshots or text output in this folder and replace each "TO ADD" with a link.
Hide the AWS account number in screenshots.

## A. Model deployment and inference (50)

| Criterion | Marks | What to capture | Link |
|---|---|---|---|
| Automated cloud ML pipeline | 10 | Step Functions graph of a successful run, and the workflow 2 run | TO ADD |
| Evaluation gate and failure test | 10 | `local_gate_test.py` output. Extra: a cloud run with label noise 1 that ends at RejectModel in the Step Functions graph | TO ADD |
| Registry, versioning and approval | 10 | `approve_model.py` output, or the model group with versions 1 and 2, metrics, Pending then Approved with a reason | TO ADD |
| Separate CI/CD deployment | 10 | Workflow 3 run and `deployment_record.json`. Extra: refusal of an unapproved version | TO ADD |
| Authenticated inference and verification | 7 | `call_api.py` unsigned (403) and signed (200) showing `model_version`, plus `--verify-only` | TO ADD |
| Rollback strategy | 3 | Section 5 of the decision note. A live rollback is not required | [Decision note](../Technical_Decision_Note.pdf) |

## B. Foundation model integration (40)

| Criterion | Marks | What to capture | Link |
|---|---|---|---|
| Foundation model integration | 10 | API reply with `"summary_source": "foundation_model"` | TO ADD |
| Output validation | 8 | Results of `test_bad_answers_are_replaced` | TO ADD |
| Sensitive data and PII | 8 | API reply showing `redactions`, results of the redaction tests, Lambda log without personal data | TO ADD |
| Output safety and guardrails | 8 | `check_guardrail.py` output, and the `prompt_attack` reply | TO ADD |
| Dependency failure | 6 | `fm_outage.py on`, then the API reply with `"summary_source": "template"` | TO ADD |

## C. Documentation (10)

| Criterion | Marks | Where |
|---|---|---|
| Architecture diagram | 3 | [architecture.png](../architecture.png) |
| Repository and instructions | 3 | [README](../../README.md) |
| Demonstration | 4 | Video link: TO ADD |
