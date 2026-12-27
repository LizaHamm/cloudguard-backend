"""Regression tests for ML filesystem boundaries and parsing."""
import json
from unittest.mock import Mock

import pytest

from app.ml import inference_pipeline as inference
from app.ml import runner, scheduled_runner
from app.ml.detection_policy import classify_scores
from app.ml.parser import parse_log
from app.ml.priority_classifier import build_models, RANDOM_STATE
from app.ml.safe_paths import approved_file, model_directory, model_file


def test_csv_allowed_and_traversal(tmp_path, monkeypatch):
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setattr(runner, "DATA_ROOT", root)
    csv = root / "logs.csv"
    csv.write_text("raw_log,source,service_id,is_synthetic\nmessage,BACKEND,1,true\n",
                   encoding="utf-8-sig")
    assert runner.load_records(csv)[0]["is_synthetic"] is True
    outside = tmp_path / "secret.csv"
    outside.write_text("secret")
    for path in (outside, root / ".." / "secret.csv"):
        with pytest.raises(ValueError):
            runner.load_records(path)
    with pytest.raises(ValueError):
        runner.load_records(root / "file.json")
    with pytest.raises(FileNotFoundError):
        runner.load_records(root / "missing.csv")


def test_csv_link_cannot_escape(tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    outside = tmp_path / "secret.csv"
    outside.write_text("secret")
    link = root / "link.csv"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("Symlink creation unavailable on this system")
    with pytest.raises(ValueError):
        approved_file(link, root=root, suffix=".csv")


def test_config_root(tmp_path, monkeypatch):
    root = tmp_path / "config"
    root.mkdir()
    monkeypatch.setattr(scheduled_runner, "CONFIG_ROOT", root)
    config = {"namespace": "cloudguard", "targets": [
        {"source": "BACKEND", "service_name": "CloudGuard Backend",
         "selector": "app=backend", "container": "backend"}]}
    path = root / "targets.json"
    path.write_text(json.dumps(config), encoding="utf-8-sig")
    assert scheduled_runner.load_config(path) == config
    outside = tmp_path / "targets.json"
    outside.write_text(json.dumps(config))
    with pytest.raises(ValueError):
        scheduled_runner.load_config(root / ".." / "targets.json")


def test_configmap_internal_symlink(tmp_path):
    root = tmp_path / "config"
    root.mkdir()
    revision = root / "..revision"
    revision.mkdir()
    data = revision / "targets.json"
    data.write_text("{}")
    try:
        (root / "..data").symlink_to(revision, target_is_directory=True)
        (root / "targets.json").symlink_to(root / "..data" / "targets.json")
    except OSError:
        pytest.skip("Symlink creation unavailable on this system")
    assert approved_file(root / "targets.json", root=root, suffix=".json") == data


def test_model_path_rejected_before_deserialization(tmp_path, monkeypatch):
    root = tmp_path / "models"
    root.mkdir()
    monkeypatch.setattr(inference, "MODEL_ROOT", root)
    loader = Mock()
    monkeypatch.setattr(inference.joblib, "load", loader)
    with pytest.raises(ValueError):
        inference.InferencePipeline(tmp_path)
    loader.assert_not_called()
    assert model_directory(root, root=root) == root
    with pytest.raises(ValueError):
        model_file(root, "../other.joblib")


def test_model_symlink_rejected(tmp_path):
    root = tmp_path / "models"
    root.mkdir()
    target = tmp_path / "outside.joblib"
    target.write_bytes(b"not a model")
    try:
        (root / "isolation_forest.joblib").symlink_to(target)
    except OSError:
        pytest.skip("Symlink creation unavailable on this system")
    with pytest.raises(ValueError):
        model_file(root, "isolation_forest.joblib")


def test_symlink_root_rejected(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "models"
    try:
        link.symlink_to(real, target_is_directory=True)
    except OSError:
        pytest.skip("Symlink creation unavailable on this system")
    with pytest.raises(ValueError):
        model_directory(real, root=link)


def test_seed():
    assert build_models()["DummyClassifier"].random_state == RANDOM_STATE


@pytest.mark.parametrize("thresholds", [(float("nan"), .7), (.5, float("inf")), (.5, .5)])
def test_bad_thresholds(thresholds):
    with pytest.raises(ValueError):
        classify_scores([.5], *thresholds)


def test_scores_and_long_timestamp_whitespace():
    assert classify_scores([0, .6, .7, 1], .6, .7).tolist() == [
        "NORMAL", "SUSPECT", "ANOMALY", "ANOMALY"]
    assert classify_scores([], .6, .7).size == 0
    record = parse_log("2026-12-27T09:00:00.123456789Z" + " " * 20000 +
                       "INFO: test", "BACKEND")
    assert record["logged_at"].microsecond == 123456
    assert record["message"] == "INFO: test"
    with pytest.raises(ValueError):
        parse_log("2026-12-27T09:00:00Z" + " " * 20000, "BACKEND")
