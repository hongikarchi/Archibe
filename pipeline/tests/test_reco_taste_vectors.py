import numpy as np
import pytest

from tools import reco_taste_vectors as R


def test_join_gives_length_one_vectors_and_keeps_buildings_without_photographs():
    rng = np.random.default_rng(1)
    text = rng.normal(size=(600, R.DIM)).astype(np.float32) + 3      # a shared direction, as in the real text vectors
    photo = rng.normal(size=(600, 1152)).astype(np.float32)
    photo[7] = 0
    country = np.array(["A", "B"] * 300)
    cities = ["Tokyo", ""] * 300
    out = R.join(text, photo, country, cities)
    assert out["taste"].shape == (600, R.DIM + R.CITY_DIM)
    assert np.allclose(np.linalg.norm(out["taste"], axis=1), 1, atol=1e-5)
    # The stored averages and projection place a building again where it was.
    own = R.unit(R.unit(text[7:8] - out["text_mean"]) - out["text_place"][list(out["countries"]).index("B")])
    again = np.hstack([own, np.zeros((1, 1152), np.float32)]) @ out["projection"]
    assert np.allclose(R.unit(again), R.unit(out["taste"][7:8, :R.DIM]), atol=1e-4)
    assert not out["taste"][7, R.DIM:].any()                         # no city, no code


def test_buildings_of_one_city_share_a_code():
    tokyo, ward, milan, milano, none = R.city_codes(["Tokyo", "Shibuya-ku, T\u014dky\u014d", "Milan", "Milano", ""])
    assert np.isclose(np.linalg.norm(tokyo), 1) and tokyo @ ward > 0.5
    assert np.array_equal(milan, milano) and abs(tokyo @ milano) < 0.4
    assert not none.any()


def test_buildings_of_one_country_are_less_alike_afterwards():
    rng = np.random.default_rng(2)
    country = np.array(["A"] * 200 + ["B"] * 200)
    x = R.centred(rng.normal(size=(400, 50)) + (country == "A")[:, None] * 0.5)[0]
    between = lambda v: float(v[:200].mean(0) @ v[:200].mean(0))  # noqa: E731
    assert between(R.less_place(x, country)[0]) < 0.4 * between(x)


def test_writing_needs_the_second_flag(monkeypatch, tmp_path):
    monkeypatch.setattr("sys.argv", ["x", "apply", "--vectors", str(tmp_path), "--dsn-env", "NOT_SET", "--apply"])
    with pytest.raises(SystemExit, match="confirm-db-write"):
        R.main()
