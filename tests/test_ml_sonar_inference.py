"""Exercise inference, confidence, recommendation and safety gates."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pandas as pd
import pytest

from app.ml import inference_pipeline as mod
from app.ml.features import FEATURE_COLUMNS


@pytest.fixture
def model_files(tmp_path, monkeypatch):
    root = tmp_path / "models"
    root.mkdir()
    monkeypatch.setattr(mod, "MODEL_ROOT", root)
    for name in ("isolation_forest.joblib", "priority_classifier.joblib"):
        (root / name).write_bytes(b"mock artifact")
    policy = {"suspicion_threshold": .6, "anomaly_threshold": .7,
              "automatic_ticket_creation_enabled": True, "production_validated": True}
    metadata = {"feature_columns": FEATURE_COLUMNS,
                "automatic_ticket_creation_enabled": True, "production_validated": True}

    def write():
        (root / "detection_policy_v2.json").write_text(json.dumps(policy))
        (root / "priority_metadata.json").write_text(json.dumps(metadata))

    detector, classifier = Mock(), Mock()
    monkeypatch.setattr(mod.joblib, "load", Mock(side_effect=[detector, classifier]))
    write()
    return root, policy, metadata, write, classifier


@pytest.mark.parametrize("missing", [None, "policy-auto", "meta-auto", "policy-prod", "meta-prod"])
def test_model_flags(model_files, missing):
    root, policy, metadata, write, _ = model_files
    if missing:
        target = policy if missing.startswith("policy") else metadata
        key = "automatic_ticket_creation_enabled" if missing.endswith("auto") else "production_validated"
        target[key] = False
        write()
    assert mod.InferencePipeline(root).automatic_ticket_creation_enabled is (missing is None)


def test_model_schema(model_files):
    root, _, meta, write, _ = model_files
    meta["feature_columns"] = ["invalid"]
    write()
    with pytest.raises(ValueError, match="Incompatible"):
        mod.InferencePipeline(root)


def test_prediction_mixed(model_files, monkeypatch):
    root, _, _, _, classifier = model_files
    pipeline = mod.InferencePipeline(root)
    data = pd.DataFrame(np.ones((3, len(FEATURE_COLUMNS))), columns=FEATURE_COLUMNS)
    monkeypatch.setattr(mod, "anomaly_scores", Mock(return_value=np.array([.1, .65, .9])))
    classifier.predict.return_value = np.array(["HIGH", "CRITICAL"])
    classifier.predict_proba.return_value = np.array([[.9, .1], [.05, .95]])
    result = pipeline.predict(data)
    assert result["decision"].tolist() == ["NORMAL", "SUSPECT", "ANOMALY"]
    assert result["action"].tolist() == ["NO_ACTION", "MANUAL_REVIEW", "TICKET_CANDIDATE"]
    assert result["predicted_priority"].tolist() == ["NORMAL", "HIGH", "CRITICAL"]
    assert pd.isna(result.loc[0, "confidence"])
    assert "decision" not in data
    assert classifier.predict.call_args.args[0].shape == (2, len(FEATURE_COLUMNS))


def test_prediction_normal_only(model_files, monkeypatch):
    root, _, _, _, classifier = model_files
    pipeline = mod.InferencePipeline(root)
    data = pd.DataFrame(np.ones((1, len(FEATURE_COLUMNS))), columns=FEATURE_COLUMNS)
    monkeypatch.setattr(mod, "anomaly_scores", Mock(return_value=np.array([.1])))
    assert pipeline.predict(data)["action"].tolist() == ["NO_ACTION"]
    classifier.predict.assert_not_called()


def test_prediction_invalid_features(model_files):
    root, _, _, _, _ = model_files
    pipeline = mod.InferencePipeline(root)
    with pytest.raises(ValueError, match="Empty"):
        pipeline.predict(pd.DataFrame())
    frame = pd.DataFrame(np.full((1, len(FEATURE_COLUMNS)), np.nan), columns=FEATURE_COLUMNS)
    with pytest.raises(ValueError, match="Invalid"):
        pipeline.predict(frame)


def test_recommendation_cached_and_missing(model_files, monkeypatch):
    root, _, _, _, _ = model_files
    pipeline = mod.InferencePipeline(root)
    recommendation = SimpleNamespace(technician_id=7, technician_name="Demo", score=.8)
    lookup = Mock(side_effect=[recommendation, None])
    monkeypatch.setattr(mod, "recommend_for_service", lookup)
    data = pd.DataFrame({"service_id": [1, 1, 2, 1],
                         "predicted_priority": ["HIGH", "HIGH", "CRITICAL", "NORMAL"],
                         "action": ["TICKET_CANDIDATE", "TICKET_CANDIDATE",
                                    "TICKET_CANDIDATE", "NO_ACTION"]})
    connection = Mock()
    result = pipeline.recommend(connection, data)
    assert lookup.call_count == 2
    assert result.loc[0, "recommended_technician_id"] == 7
    assert result.loc[1, "recommended_technician_name"] == "Demo"
    assert result.loc[0, "technician_score"] == .8
    assert pd.isna(result.loc[2, "recommended_technician_id"])
    assert pd.isna(result.loc[3, "recommended_technician_id"])
