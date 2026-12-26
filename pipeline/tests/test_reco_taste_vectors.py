import numpy as np
import pytest

from tools import reco_taste_vectors as R


def test_join_gives_length_one_vectors_and_keeps_buildings_without_photographs():
    rng = np.random.default_rng(1)
    text = rng.normal(size=(600, R.DIM)).astype(np.float32) + 3      # a shared direction, as in the real text vectors
    photo = rng.normal(size=(600, 1152)).astype(np.float32)
    photo[7] = 0
    out = R.join(text, photo)
    assert out["taste"].shape == (600, R.DIM)
    assert np.allclose(np.linalg.norm(out["taste"], axis=1), 1, atol=1e-5)
    # The stored averages and projection place a building again where it was.
    again = np.hstack([R.unit(text[7:8] - out["text_mean"]), np.zeros((1, 1152), np.float32)]) @ out["projection"]
    assert np.allclose(R.unit(again), out["taste"][7], atol=1e-4)


def test_writing_needs_the_second_flag(monkeypatch, tmp_path):
    monkeypatch.setattr("sys.argv", ["x", "apply", "--vectors", str(tmp_path), "--dsn-env", "NOT_SET", "--apply"])
    with pytest.raises(SystemExit, match="confirm-db-write"):
        R.main()
