"""A model version asked for by name is the version used (data-freshness-and-failures.md, rule 18)."""
import json

import joblib
import numpy as np
import pandas as pd
import pytest

from core.ai import predictor


class _ConstantModel:
    """A picklable stand-in for a fitted estimator that always answers `buy`."""

    def __init__(self, buy):
        self.classes_ = np.array([0, 1, 2])
        self.buy = buy

    def predict_proba(self, X):
        return np.array([[1 - self.buy, self.buy, 0.0]] * len(X))


def _frame(rows=400):
    rng = np.random.default_rng(0)
    close = 100 + np.cumsum(rng.normal(0.15, 1.0, rows))
    return pd.DataFrame({
        "date": pd.bdate_range("2023-01-02", periods=rows),
        "open": close, "high": close * 1.01, "low": close * 0.99, "close": close,
        "volume": rng.integers(1_000, 5_000, rows).astype(float),
    })


ACTIVE = "v4.20260201_0900"
OLD = "v4.20250101_0900"
MISSING = "v4.20240101_0900"


@pytest.fixture
def models(tmp_path, monkeypatch):
    """An active model (0.7) and the file of an older version (0.3)."""
    active_path = tmp_path / "model.pkl"
    joblib.dump({"ensemble": {"gb": _ConstantModel(0.7)}, "version": ACTIVE}, active_path)
    joblib.dump({"ensemble": {"gb": _ConstantModel(0.3)}, "version": OLD}, tmp_path / "model_20250101_0900.pkl")
    monkeypatch.setattr(predictor, "MODEL_PATH", str(active_path))
    monkeypatch.setattr(predictor, "_model_cache", type(predictor._model_cache)())
    monkeypatch.setattr(predictor, "_current_model_version", "unknown")
    return tmp_path


def test_a_named_version_answers_and_the_active_one_stays(models):
    assert predictor.predict_prob(_frame())["prob"] == pytest.approx(0.7)
    assert predictor.predict_prob(_frame(), version=OLD)["prob"] == pytest.approx(0.3)
    assert predictor._current_model_version == ACTIVE


@pytest.mark.parametrize("version", [None, "", "latest", ACTIVE])
def test_the_active_model_answers_for_itself(models, version):
    # The active version has no file of its own here, only the copy at MODEL_PATH.
    assert predictor.predict_prob(_frame(), version=version)["prob"] == pytest.approx(0.7)
    assert predictor.is_model_available(version) is True


def test_no_other_model_answers_for_a_missing_version(models):
    assert predictor.predict_prob(_frame(), version=MISSING) is None
    assert predictor.is_model_available(MISSING) is False


def test_a_file_that_holds_another_version_is_not_used(models):
    # The file name carries only the timestamp, so this path is also that of v3.20250101_0900.
    assert predictor.predict_prob(_frame(), version="v3.20250101_0900") is None


def test_a_named_version_still_has_to_pass_the_checksum(models):
    (models / "model_20250101_0900.pkl.sha256").write_text("0" * 64)
    assert predictor.predict_prob(_frame(), version=OLD) is None


def test_no_model_at_all(tmp_path, monkeypatch):
    monkeypatch.setattr(predictor, "MODEL_PATH", str(tmp_path / "none.pkl"))
    assert predictor.is_model_available() is False
    assert predictor.is_model_available(OLD) is False


def test_non_finite_metrics_are_null(models):
    """json.load accepts NaN, a JSON reply does not: /api/models answered with a 500."""
    (models / "models_history.json").write_text(
        '[{"version": "v4.20260201_0900", "oos_metrics": {"lift_strong": NaN, "f1": [Infinity, 0.5]}}]'
    )
    history = predictor.list_available_models()
    assert history == [{"version": ACTIVE, "oos_metrics": {"lift_strong": None, "f1": [None, 0.5]}}]
    json.dumps(history, allow_nan=False)
