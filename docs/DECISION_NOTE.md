# Technical decision note

**Use case.** Complaints must reach one of five teams. The ML model recommends the team. The foundation model writes a summary and draft reply. An agent reviews everything, so neither model acts alone.

**Architecture.** The ML pipeline, registry, endpoint and guardrail run on AWS under one access system. TF-IDF with logistic regression is cheap and quick to retrain. The endpoint is serverless because demo traffic is low and the trade-off is a slower first call. All data is synthetic, so `us-east-1` is acceptable. Production would need a region chosen for PDPA compliance.

**Foundation model choice.** Amazon Nova Lite on Bedrock was the first choice. The free AWS account was throttled with "Too many tokens per day" on every Nova model tested in `us-east-1`, so the application uses Gemini 3.5 Flash-Lite, another managed model. Only one client changed while redaction, validation and the guardrail stayed the same. The trade-off is a second provider and one API key, which is kept outside the repository for safety reasons.

**Registration criteria.**  A failing model stops the pipeline and is not registered.

| Rule | Reason |
|---|---|
| Macro F1 at least 0.85 | Every team matters, whatever its volume |
| Fraud recall at least 0.90 | A missed fraud case is the most costly mistake |
| Recall per team at least 0.75 | No team may be ignored |
| Macro F1 at most 0.01 below the approved model | Prevents a silent step backwards |

Version 2 passed with 0.931 macro F1. A model without extra weight on fraud reaches 0.915 but has only 0.883 fraud recall, so it is rejected.

**Release criteria.** Each version that passes through the gate has to go through manual verification. A separate GitHub workflow refuses any other status, deploys, checks which version is live and runs a ten-case golden test. If a check fails, it restores the previous configuration.

**Safety controls.** PII is redacted inside the application before any cloud call. The Bedrock Guardrail then masks remaining names and contact details. Output must match a strict schema, pass rules against links, credential requests, compensation promises and PII, and pass the guardrail again. One repair attempt is allowed. Logs contain no complaint text.

**Failure handling.** If the foundation model or guardrail is unavailable, or the output is unsafe, a fixed template is used (the unsafe output does not pass through). If the endpoint is down or confidence is below 0.60, the complaint goes to manual processing.

**Rollback.** Runs the deployment workflow with the earlier approved version (ex:1). It is verified when the endpoint is `InService`, the live model package is version 1, the golden test passes and a signed request succeeds. The faulty version is then marked Rejected so that it cannot be deployed again.