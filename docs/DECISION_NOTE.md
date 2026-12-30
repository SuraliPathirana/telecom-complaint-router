# Technical decision note

**Use case.** Customer care agents receive complaints that must reach one of five teams. The ML model recommends the team. The foundation model writes a summary and a draft reply. An agent reviews everything, so neither model acts alone.

**Architecture.** AWS was chosen because the pipeline, registry, endpoint, foundation model and guardrail share one access system. TF-IDF with logistic regression is cheap and quick to retrain. The endpoint is serverless because demo traffic is low; the trade-off is a slower first call. Training runs as a processing job because the new account had no training instance quota. The region is `us-east-1` for model availability, as all data is synthetic. Production would need a region chosen for PDPA compliance and latency.

**Registration criteria.** These were fixed before training.

| Rule | Reason |
|---|---|
| Macro F1 at least 0.85 | Every team matters, whatever its volume |
| Fraud recall at least 0.90 | A missed fraud case is the most costly mistake |
| Recall per team at least 0.75 | No team may be ignored |
| Macro F1 at most 0.01 below the approved model | Prevents a silent step backwards |

A failing model stops the pipeline and is not registered. For example, a model without extra weight on fraud reaches 0.915 macro F1 but only 0.883 fraud recall, so it is rejected.

**Release criteria.** A person reviews the metrics and approves the version. A separate GitHub workflow refuses any other status, deploys the version, checks which version is live and runs a ten-case golden test. If a check fails, it restores the previous configuration.

**Foundation model safety.** PII is redacted inside the application before any AWS call. The guardrail then masks remaining names and contact details. A name written only in the free text can therefore reach the guardrail, but should be masked before the model. Output must match a strict schema, pass rules against links, credential requests, compensation promises and PII, and pass the output guardrail. One repair attempt is allowed. Logs contain no complaint text.

**Failure handling.**

| Failure | Result |
|---|---|
| Foundation model or guardrail unavailable | Team is kept, fixed reply template is used |
| Unsafe or invalid output | Output is discarded, template is used |
| Endpoint unavailable | Manual triage |
| Confidence below 0.60 | Manual triage, suggested team is shown |

**Rollback.** Run the deployment workflow with the earlier approved version, for example 1. It is verified when (1) the endpoint is `InService`, (2) the live model package is version 1, (3) the golden test passes, and (4) a signed request succeeds. The faulty version is then marked Rejected so that it cannot be deployed again.
