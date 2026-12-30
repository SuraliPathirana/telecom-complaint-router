"""Entry point used by the SageMaker scikit-learn serving container."""
import json
import os

import joblib


def model_fn(model_dir):
    return joblib.load(os.path.join(model_dir, "model.joblib"))


def input_fn(body, content_type):
    if content_type.split(";")[0].strip() != "application/json":
        raise ValueError("Only application/json is supported")
    if isinstance(body, (bytes, bytearray)):
        body = body.decode("utf-8")
    text = json.loads(body)["text"]
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text must be a non-empty string")
    return text


def predict_fn(text, model):
    probabilities = model.predict_proba([text])[0]
    scores = {str(k): round(float(v), 4) for k, v in zip(model.classes_, probabilities)}
    team = max(scores, key=scores.get)
    return {"team": team, "confidence": scores[team], "scores": scores}


def output_fn(prediction, accept):
    return json.dumps(prediction), "application/json"
