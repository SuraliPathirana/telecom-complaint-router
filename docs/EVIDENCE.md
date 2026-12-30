# Evidence

Hide the AWS account ID in every image. Save the files in `docs/evidence/` with these names.

| Criterion | Evidence |
|---|---|
| Automated ML pipeline | [Successful run](evidence/01-pipeline-success.png) |
| Gate and failure test | [Local test](evidence/02-local-failure-test.png), [rejected cloud run](evidence/03-pipeline-rejected.png) |
| Registry, versions and approval | [Registry](evidence/04-registry.png) |
| CI/CD deployment | [Successful deployment](evidence/05-deploy-success.png), [refused deployment](evidence/06-deploy-refused.png) |
| Authenticated inference | [Unsigned and signed calls, live version](evidence/07-verify-endpoint.png) |
| Rollback | [Decision note](DECISION_NOTE.md) |
| Foundation model and PII | [Normal run](evidence/08-normal-run.png) |
| Output validation | [Malformed output](evidence/09-malformed-output.png) |
| Guardrails | [Unsafe output blocked](evidence/10-unsafe-output.png), [Bedrock Guardrail block](evidence/14-guardrail-block.png) |
| Failure handling | [Bedrock timeout](evidence/11-bedrock-timeout.png), [endpoint down](evidence/12-endpoint-down.png), [real throttling](evidence/15-real-throttling.png) |
| Clean-up | [Teardown](evidence/13-teardown.png) |
| Demonstration video | TODO: add link |
