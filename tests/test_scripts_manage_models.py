"""`manage_models.py activate` leaves a model that the predictor loads."""
import hashlib

import pytest

import backend.manage_models as manage_models
from core.ai import predictor


@pytest.mark.parametrize("source_has_checksum", [True, False])
def test_activate_leaves_no_sidecar_of_the_previous_model(tmp_path, monkeypatch, source_has_checksum):
    active = tmp_path / "model_sniper.pkl"
    active.write_bytes(b"previous model")
    for ext in (".sha256", ".sig"):
        (tmp_path / f"model_sniper.pkl{ext}").write_text(hashlib.sha256(b"previous model").hexdigest())
    source = tmp_path / "model_sniper_20260321_0001.pkl"
    source.write_bytes(b"chosen model")
    if source_has_checksum:
        (tmp_path / f"{source.name}.sha256").write_text(hashlib.sha256(b"chosen model").hexdigest())
    monkeypatch.setattr(manage_models, "MODEL_PATH", str(active))
    monkeypatch.setattr(predictor._cfg, "MODEL_SIGNING_KEY", "test-key")

    manage_models.cmd_activate("v4.20260321_0001")

    assert active.read_bytes() == b"chosen model"
    assert (tmp_path / "model_sniper.pkl.sha256").exists() is source_has_checksum
    assert predictor._verify_checksum(str(active))
    assert predictor._verify_hmac(str(active), active.read_bytes())
