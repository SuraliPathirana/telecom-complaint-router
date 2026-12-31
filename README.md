# Telecom complaint router

A small prototype for customer care agents. A custom ML model recommends the team for a complaint. A managed foundation model writes a case summary and a draft reply. The agent always reviews the result.

Repository: https://github.com/SuraliPathirana/telecom-complaint-router

Applied AI Deployment assessment, MSC in DS and AI, UOM. Platform: AWS (`us-east-1`) for the ML model and guardrail, Google Gemini API for the foundation model.

## Architecture

```mermaid
flowchart TB
  subgraph Train["1. SageMaker pipeline"]
    D[Synthetic complaints] --> P[Preprocess and redact] --> T[Train] --> E[Evaluate] --> G{Evaluation gate}
    G -- fail --> X[Run fails, nothing registered]
  end
  G -- pass --> R[(Model Registry<br/>pending approval)]
  R --> H[Person approves the version]
  subgraph Deploy["2. GitHub Actions, separate workflow"]
    C[Check status is Approved] --> S[Deploy serverless endpoint] --> V[Check live version<br/>and golden test]
    V -- fail --> B[Restore previous configuration]
  end
  H --> C
  subgraph Serve["3. Application"]
    A[Agent submits complaint] --> L[Local PII redaction] --> M[Endpoint call, SigV4 signed]
    M --> I[Bedrock Guardrail<br/>checks input] --> F[Managed foundation model<br/>Gemini 3.5 Flash-Lite] --> O[Schema check, policy check,<br/>Bedrock Guardrail checks output]
    O -- pass --> U[Agent reviews draft]
    O -- fail or timeout --> K[Safe reply template] --> U
    M -- down or low confidence --> Q[Manual triage] --> U
  end
  S -.-> M
```

## Repository

| Path | Purpose |
|---|---|
| `infra/pipeline.py` | SageMaker pipeline definition |
| `infra/setup_aws.py`, `infra/teardown.py` | Create and delete AWS resources |
| `router/preprocess.py`, `train.py`, `evaluate.py`, `gate.py` | Pipeline steps and release criteria |
| `router/inference.py` | Code that runs in the endpoint |
| `router/redaction.py`, `safety.py`, `service.py` | PII protection, output checks, failure handling |
| `router/gemini.py`, `router/clients.py` | Foundation model, endpoint and guardrail clients |
| `scripts/registry.py`, `scripts/deploy.py` | Approval, deployment and rollback |
| `.github/workflows/deploy-model.yml` | CI/CD deployment workflow |
| `data/`, `samples/` | Synthetic data. All names, NICs and numbers are invented |
| `docs/DECISION_NOTE.md`, `docs/EVIDENCE.md` | Decision note and evidence links |

## Run the tests (no AWS needed)

```
conda env create -f environment.yml
conda activate telecom-complaint-router
python -m pytest -v
```

`tests/test_model_gate.py` contains the local failure test for the evaluation gate.

## Run on AWS

1. Sign in with `aws login` and use region `us-east-1`.
2. Push the repository. Run the **Show OIDC subject** workflow and copy the line starting with `repo:`.
3. Create the resources, then add the two secrets that the script prints to GitHub:
   `python -m infra.setup_aws --github-subject "<subject>"`
4. Train version 1 and approve it:
   `python -m scripts.run_pipeline --name v1 --c 4.0`
   `python -m scripts.registry approve --version 1 --note "Passed gate, metrics reviewed"`
5. Train version 2 with `python -m scripts.run_pipeline --name v2` and approve it.
6. Show a rejected model: `python -m scripts.run_pipeline --name reject-fraud --c 4.0 --fraud-weight 1.0`
7. In GitHub Actions, run **Deploy approved model** with version `2`.
8. Verify access and the live version: `python -m scripts.verify_endpoint`
9. Set a Gemini API key for the running window:
   `set /p GEMINI_API_KEY=Paste key: `
10. Run the application:
   `python -m router.cli samples/billing.json`
   `python -m router.cli samples/billing.json --simulate unsafe_output`
   Other faults: `bedrock_timeout` (foundation model timeout), `endpoint_down`, `guardrail_down`, `malformed_output`
   Add `--provider bedrock` to use Amazon Bedrock on an account with enough token quota.
11. To delete everything: `python -m infra.teardown --yes`

## Data and limits

The dataset is fully synthetic: 240 phrasings across 5 teams, with typos, mixed topics and 2% wrong labels. All copies of a phrasing stay in one split, so the test set contains only unseen wordings. The scores show that the release process works. They do not predict accuracy on real customer complaints.

## Security

- No AWS keys are stored. GitHub uses short-lived OIDC credentials limited to this repository's `main` branch.
- The SageMaker and GitHub roles have separate, limited permissions.
- The Gemini key is read from an environment variable and sent in a header, never in a URL or log.
- `config.local.json` is ignored by git. A test fails if a credential or account ID is committed.


## Reused code 

- **Reused:** AWS-managed scikit-learn container and public Python libraries were reused.

