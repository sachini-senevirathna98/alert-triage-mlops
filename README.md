# Alert Triage Assistant

A small prototype for bank application support teams. A custom ML model decides whether an alert
needs an engineer. A managed foundation model then explains the real ones in plain language.

**All data is synthetic. All personal details in the samples are made up. No bank data is used.**

![Architecture](docs/architecture.png)

| Part | Service |
|---|---|
| ML pipeline | AWS Step Functions, with the step code in AWS Lambda |
| Model registry | Amazon DynamoDB (versions, metrics, file hash, approval record), model files in Amazon S3 |
| Model serving | AWS Lambda, one fixed function version per model version, with a `live` alias |
| Foundation model | Google Gemini API (`gemini-3.1-flash-lite`). Amazon Bedrock Nova 2 Lite is also supported in the code |
| Extra safety filter | Amazon Bedrock Guardrails, applied before and after the Gemini call |
| API | API Gateway with IAM sign-in, AWS Lambda |
| CI/CD | GitHub Actions with short-lived AWS credentials (OIDC, no stored keys) |

- [Technical decision note](docs/Technical_Decision_Note.pdf)
- [Evidence for each marking criterion](docs/evidence/README.md)
- [Proposal](docs/proposal.md)
- Demonstration video: TO ADD

## 1. Run locally (no cloud account needed)

Needs Python 3.11 or 3.12.

```bash
python3.11 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python data/generate_data.py         # makes data/alerts.csv
python -m pytest                     # unit tests
python scripts/local_gate_test.py    # good model passes, bad model is rejected
```

## 2. Set up AWS (once)

You need the AWS CLI (2.32 or later), Python and this repository on GitHub. Run these in the repository folder:

```bash
pip install "boto3[crt]"
aws login                                       # region us-east-1
python scripts/setup_aws.py OWNER/REPOSITORY    # the repository must be public while this runs
```

The script creates a bucket, the registry table, an image repository, the roles and the Bedrock guardrail.
Then add one repository variable in GitHub, `AWS_ACCOUNT_ID`, as the script explains. No keys are stored.

**Foundation model.** Create a free key at aistudio.google.com, then run the command below. It tests the key with
the real prompt, stores it encrypted in AWS Parameter Store and writes `config/foundation_model.json`. The key is
never written to a file or to GitHub.

```bash
python scripts/use_gemini.py
```

**Why Gemini.** The first design used Bedrock Nova 2 Lite. AWS then blocked Bedrock models on this new account
("Operation not allowed" for every request), so the project switched to Gemini. The redaction, guardrail and
answer checks did not change.

The project does not use SageMaker, because new AWS accounts can have limits of 0 for its training jobs and
model registry. The model is small, so Lambda is enough for training and serving.

## 3. Train, approve, deploy

1. **Train.** GitHub > Actions > *2 - Train and register model* > Run workflow. Run it twice so that there are two versions.
   Run it once more with label noise `1` to see the gate reject a bad model.
2. **Approve.** A person checks the metrics, then approves. CI/CD has no permission to do this.

   ```bash
   python scripts/approve_model.py
   python scripts/approve_model.py --version 1 --reason "Metrics checked against the gate"
   ```
3. **Deploy the model.** Actions > *3 - Deploy approved model*.
4. **Deploy the API.** Actions > *4 - Deploy API*.

## 4. Use it

Run these in the repository folder. If the sign-in has expired, run `aws login` again.

```bash
python scripts/call_api.py actionable --unsigned   # 403, the caller is not signed in
python scripts/call_api.py actionable              # 200, ML result and summary
python scripts/call_api.py noise                   # 200, log only, foundation model not called
python scripts/call_api.py invalid                 # 400, bad input
python scripts/call_api.py prompt_attack           # attack text inside a log line
python scripts/check_guardrail.py                  # tests the guardrail directly
python scripts/fm_outage.py on                     # simulate a foundation model outage
python scripts/call_api.py actionable              # still pages, with the template summary
python scripts/fm_outage.py off
```

The first call after a quiet period can be slow while Lambda loads the model. If `ml_status`
is `unavailable`, call again.

## 5. Roll back

Run workflow 3 with the number of an older approved version, then check it:

```bash
python scripts/deploy_model.py --verify-only
```

## 6. Clean up

Lambda costs nothing while idle, but delete everything after you save the evidence:

```bash
python scripts/cleanup.py
```

This does not remove the GitHub identity provider if it existed before.

## Repository map

| Folder | Content |
|---|---|
| `config/gate.json` | The release limits. The local test and the cloud pipeline both use this file |
| `data/` | Data generator, synthetic data and sample requests |
| `ml/` | Pipeline steps: training, evaluation, registration, and the model server |
| `app/` | API code: redaction, foundation model call, validation, fallback |
| `infra/` | Pipeline definition, bucket, registry, roles and guardrail |
| `scripts/` | Setup, deploy, verify, demo and cleanup scripts |
| `tests/` | Unit tests. AWS services are faked here |
| `.github/workflows/` | The four CI/CD workflows |

## Reused code and my own contributions

- **Workshop code:** TO COMPLETE (name the files that use it, or write "None")
- **Public documentation:** AWS, Google Gemini API and GitHub documentation. Open-source libraries are in `requirements.txt`
- **AI assistance:** Claude (Anthropic) was used to draft the code, tests and documents, and to help fix errors
- **My contributions:** TO CHECK (keep only what is true)
  - Chose the use case from my work in application support, and AWS as the platform
  - Set up the AWS account, permissions, GitHub repository and Gemini access
  - Ran the pipeline in the cloud, for a good model and for a model that must fail
  - Checked the metrics against the gate and approved the model versions
  - Deployed the model and the API, and tested sign-in, redaction, guardrail and outage behaviour
  - Found the account limits and errors during deployment, and tested each fix on AWS
