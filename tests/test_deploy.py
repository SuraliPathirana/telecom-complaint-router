import json
from unittest.mock import MagicMock

import pytest

from scripts import deploy as d

ARN = "arn:aws:sagemaker:us-east-1:000000000000:model-package/telecom-complaint-router-models/2"


def fake_sagemaker(status="Approved", served=ARN):
    sm = MagicMock()
    sm.describe_model_package.return_value = {"ModelApprovalStatus": status}
    sm.describe_endpoint.return_value = {"EndpointStatus": "InService", "EndpointConfigName": "previous"}
    sm.describe_endpoint_config.return_value = {"ProductionVariants": [{"ModelName": "m"}]}
    sm.describe_model.return_value = {"PrimaryContainer": {"ModelPackageName": served}}
    return sm


@pytest.mark.parametrize("status", ["PendingManualApproval", "Rejected"])
def test_unapproved_version_is_refused_before_any_change(status):
    sm = fake_sagemaker(status)
    with pytest.raises(d.DeploymentError, match="refused"):
        d.deploy(sm, MagicMock(), ARN, "role")
    sm.create_model.assert_not_called()
    sm.update_endpoint.assert_not_called()


def runtime(answer=None):
    cases = {c["text"]: c["team"] for c in json.loads((d.s.ROOT / "data" / "golden.json").read_text())}
    r = MagicMock()

    def invoke(Body, **_):
        body = MagicMock()
        body.read.return_value = json.dumps({"team": answer or cases[json.loads(Body)["text"]]})
        return {"Body": body}

    r.invoke_endpoint.side_effect = invoke
    return r


def test_approved_version_is_deployed():
    sm = fake_sagemaker()
    d.deploy(sm, runtime(), ARN, "role")
    sm.update_endpoint.assert_called_once()


def test_failed_golden_test_restores_previous_version():
    sm = fake_sagemaker()
    with pytest.raises(d.DeploymentError, match="Golden"):
        d.deploy(sm, runtime("billing"), ARN, "role")
    assert sm.update_endpoint.call_args.kwargs["EndpointConfigName"] == "previous"


def test_wrong_live_version_is_detected():
    sm = fake_sagemaker(served=ARN[:-1] + "1")
    with pytest.raises(d.DeploymentError, match="requested version"):
        d.deploy(sm, runtime(), ARN, "role")
