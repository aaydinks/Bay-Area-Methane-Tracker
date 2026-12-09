"""Model code is compiled with exact arithmetic, so a fit repeats exactly whatever the state
of the compile cache (decision record 0043)."""

import os
import subprocess
import sys

import pytensor
import pytest

from methanewatch.model import numerics, persistence
from methanewatch.provenance import run_manifest


def test_importing_the_model_turns_fast_math_off():
    assert persistence.numerics is numerics
    assert pytensor.config.numba__fastmath is False


def test_a_fit_turns_fast_math_off_again_if_something_turned_it_on(monkeypatch):
    class Stop(Exception):
        pass

    def fake_sample(**kwargs):
        raise Stop

    monkeypatch.setattr(pytensor.config, "numba__fastmath", True)
    monkeypatch.setattr(persistence.pm, "sample", fake_sample)
    import pymc as pm

    from methanewatch.config import load_model

    with pytest.raises(Stop):
        persistence.fit(pm.Model(), load_model().sampler)
    assert pytensor.config.numba__fastmath is False


def test_a_run_manifest_records_how_model_code_was_compiled():
    manifest = run_manifest("fit-test")
    assert manifest["numba_fastmath"] is False
    assert manifest["versions"]["nutpie"] and manifest["versions"]["numba"]


_FIT = """
import hashlib
import numpy as np
from methanewatch.config import load_model, load_synthetic
from methanewatch.model import persistence, simulate
from methanewatch.model.grid import LogRateGrid

cfg, syn = load_model(), load_synthetic()
rng = np.random.default_rng(5)
sites, _ = simulate.sites_from_prior(6, cfg.priors, syn, rng)
det = simulate.simulate_detections(
    sites, simulate.poisson_schedule(sites["site_id"].tolist(), syn, rng), syn, rng
)
data = persistence.prepare(
    det,
    LogRateGrid.build(syn.q_min_kg_hr, syn.q_max_kg_hr, cfg.grid.n_points),
    {k: v.pod for k, v in syn.instruments.items()},
    release={k: v.release_prob for k, v in syn.instruments.items()},
    meas_sigma_log={k: v.meas_sigma_log for k, v in syn.instruments.items()},
)
sampler = cfg.sampler.model_copy(update={"chains": 2, "draws": 300, "tune": 300})
idata = persistence.fit(persistence.build_model(data, cfg.priors), sampler)
draws = persistence.posterior_draws(idata, "E_t_yr")
print("DRAWS", hashlib.sha1(np.ascontiguousarray(draws).tobytes()).hexdigest())
"""


def _fit_in_a_new_process(compile_dir) -> str:
    env = {**os.environ, "PYTENSOR_FLAGS": f"base_compiledir={compile_dir}"}
    out = subprocess.run(
        [sys.executable, "-c", _FIT], env=env, capture_output=True, text=True, check=True
    )
    return next(line for line in out.stdout.splitlines() if line.startswith("DRAWS"))


@pytest.mark.slow
def test_a_fit_gives_the_same_draws_from_an_empty_compile_cache_and_a_full_one(tmp_path):
    cache = tmp_path / "compiled"
    cache.mkdir()
    fresh = _fit_in_a_new_process(cache)  # nothing compiled yet
    assert any(cache.rglob("*")), "the first fit should have filled the cache"
    cached = _fit_in_a_new_process(cache)  # everything loaded from the cache
    assert fresh == cached
