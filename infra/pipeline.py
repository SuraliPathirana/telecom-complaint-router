"""SageMaker pipeline definition, kept in version control.

preprocess -> train -> evaluate -> gate -> register (pending approval)
                                      \\-> fail (nothing is registered)
"""
from __future__ import annotations

from router import gate, settings as s

BASE = "/opt/ml/processing"


def _get(name: str) -> dict:
    return {"Get": name}


def _join(on: str, *values) -> dict:
    return {"Std:Join": {"On": on, "Values": list(values)}}


def _metric(name: str) -> dict:
    return {"Std:JsonGet": {"PropertyFile": _get("Steps.Evaluate.PropertyFiles.EvaluationReport"),
                            "Path": f"metrics.{name}"}}


def _output(step: str, name: str) -> dict:
    return _get(f"Steps.{step}.ProcessingOutputConfig.Outputs['{name}'].S3Output.S3Uri")


def _processing(name, module, bucket, code_uri, role, inputs, outputs, args=(), env=None) -> dict:
    """Each step is a processing job on ml.t3.medium (new accounts have no training quota)."""
    def source(input_name, uri, path):
        return {"InputName": input_name, "AppManaged": False, "S3Input": {
            "S3Uri": uri, "LocalPath": path, "S3DataType": "S3Prefix", "S3InputMode": "File",
            "S3DataDistributionType": "FullyReplicated", "S3CompressionType": "None"}}

    app = {"ImageUri": s.SKLEARN_IMAGE, "ContainerEntrypoint": ["python3", "-m", module]}
    if args:
        app["ContainerArguments"] = list(args)
    return {"Name": name, "Type": "Processing", "Arguments": {
        "ProcessingResources": {"ClusterConfig": {
            "InstanceType": "ml.t3.medium", "InstanceCount": 1, "VolumeSizeInGB": 10}},
        "AppSpecification": app, "RoleArn": role,
        "StoppingCondition": {"MaxRuntimeInSeconds": 1200},
        "ProcessingInputs": [source("code", code_uri, f"{BASE}/input/code")]
        + [source(n, uri, path) for n, uri, path in inputs],
        "ProcessingOutputConfig": {"Outputs": [{"OutputName": n, "AppManaged": False, "S3Output": {
            "S3Uri": _join("/", f"s3://{bucket}/runs", _get("Execution.PipelineExecutionId"), n),
            "LocalPath": path, "S3UploadMode": "EndOfJob"}} for n, path in outputs]},
        "Environment": {"PYTHONPATH": f"{BASE}/input/code", "AWS_DEFAULT_REGION": s.REGION, **(env or {})}}}


def definition(bucket: str, role: str, code_uri: str) -> dict:
    t = gate.THRESHOLDS

    def param(name, kind, default):
        return {"Name": name, "Type": kind, "DefaultValue": default}

    preprocess = _processing("Preprocess", "router.preprocess", bucket, code_uri, role,
                             [("data", _get("Parameters.InputData"), f"{BASE}/input/data")],
                             [("dataset", f"{BASE}/output")])
    # ContainerArguments must be strings, so the training settings are string parameters.
    train = _processing("Train", "router.train", bucket, code_uri, role,
                        [("data", _output("Preprocess", "dataset"), f"{BASE}/input/data")],
                        [("model", f"{BASE}/model")],
                        ["--c", _get("Parameters.RegularisationC"), "--fraud-weight", _get("Parameters.FraudWeight"),
                         "--label-noise", _get("Parameters.LabelNoise")])
    evaluate = _processing("Evaluate", "router.evaluate", bucket, code_uri, role,
                           [("data", _output("Preprocess", "dataset"), f"{BASE}/input/data"),
                            ("model", _output("Train", "model"), f"{BASE}/input/model")],
                           [("evaluation", f"{BASE}/evaluation")], env={"MODEL_PACKAGE_GROUP": s.PACKAGE_GROUP})
    evaluate["PropertyFiles"] = [{"PropertyFileName": "EvaluationReport", "OutputName": "evaluation",
                                  "FilePath": "evaluation.json"}]

    def at_least(metric, parameter):
        return {"Type": "GreaterThanOrEqualTo", "LeftValue": _metric(metric), "RightValue": _get(f"Parameters.{parameter}")}

    register = {"Name": "RegisterModel", "Type": "RegisterModel", "Arguments": {
        "ModelPackageGroupName": s.PACKAGE_GROUP,
        "ModelPackageDescription": "Complaint routing model that passed the evaluation gate",
        "ModelApprovalStatus": "PendingManualApproval",
        "ModelMetrics": {"ModelQuality": {"Statistics": {
            "ContentType": "application/json",
            "S3Uri": _join("/", _output("Evaluate", "evaluation"), "evaluation.json")}}},
        "InferenceSpecification": {
            "Containers": [{"Image": s.SKLEARN_IMAGE,
                            "ModelDataUrl": _join("/", _output("Train", "model"), "model.tar.gz"),
                            "Environment": {"SAGEMAKER_PROGRAM": "inference.py",
                                            "SAGEMAKER_SUBMIT_DIRECTORY": "/opt/ml/model/code",
                                            "SAGEMAKER_CONTAINER_LOG_LEVEL": "20",
                                            "SAGEMAKER_REGION": s.REGION}}],
            "SupportedContentTypes": ["application/json"],
            "SupportedResponseMIMETypes": ["application/json"],
            "SupportedRealtimeInferenceInstanceTypes": ["ml.m5.large"]}}}
    fail = {"Name": "RejectModel", "Type": "Fail", "Arguments": {"ErrorMessage": _join(
        "", "Model rejected by the evaluation gate, nothing was registered. See ",
        _output("Evaluate", "evaluation"), "/evaluation.json")}}
    condition = {"Name": "EvaluationGate", "Type": "Condition", "Arguments": {
        "Conditions": [at_least("macro_f1", "MinMacroF1"), at_least("fraud_recall", "MinFraudRecall"),
                       at_least("min_class_recall", "MinClassRecall"),
                       {"Type": "LessThanOrEqualTo", "LeftValue": _metric("regression"),
                        "RightValue": _get("Parameters.MaxRegression")}],
        "IfSteps": [register], "ElseSteps": [fail]}}

    return {"Version": "2020-12-01", "Metadata": {}, "PipelineExperimentConfig": None,
            "Parameters": [
                param("InputData", "String", f"s3://{bucket}/data"),
                param("RegularisationC", "String", "2.0"), param("FraudWeight", "String", "2.0"),
                param("LabelNoise", "String", "0.0"),
                param("MinMacroF1", "Float", t["macro_f1"]), param("MinFraudRecall", "Float", t["fraud_recall"]),
                param("MinClassRecall", "Float", t["min_class_recall"]),
                param("MaxRegression", "Float", gate.MAX_REGRESSION)],
            "Steps": [preprocess, train, evaluate, condition]}
