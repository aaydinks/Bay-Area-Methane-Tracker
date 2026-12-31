"""The insufficient-data rule (PLAN 6.6, ADR 0044)."""

import pandas as pd

from methanewatch.config import InsufficientData, load_model
from methanewatch.model.sufficiency import too_little_data, under_current_rule


def _rows() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "site_id": ["seen", "unseen-inside", "unseen-outside", "few", "wide"],
            "n_usable_overpasses": [28, 18, 18, 5, 30],
            "n_detections": [24, 0, 0, 3, 4],
            # the two unseen sites are one site's range in two fits of the same data: a hair
            # inside the two-orders line, then a hair outside it
            "E_t_yr_lo": [11400.0, 10.122, 8.878, 900.0, 2.0],
            "E_t_yr_hi": [18100.0, 1001.7, 1043.7, 1800.0, 900.0],
            "status": "provisional",
        }
    )


def test_the_shipped_rule_needs_a_detected_plume():
    assert load_model().insufficient_data.min_detections == 1


def test_a_site_with_no_detected_plume_gets_no_number_whichever_side_of_the_line_it_falls():
    rule = load_model().insufficient_data
    flagged = too_little_data(_rows(), rule).set_axis(_rows()["site_id"])
    assert flagged.to_dict() == {
        "seen": False,
        "unseen-inside": True,
        "unseen-outside": True,
        "few": True,
        "wide": True,
    }


def test_without_the_detection_part_the_same_site_flips_with_the_draws():
    # The rule as it was: the status of the site with no plume turns on which side of the line
    # its range happened to land.
    old = InsufficientData(min_usable_overpasses=8, max_interval_orders_of_magnitude=2.0)
    assert old.min_detections == 0
    flagged = too_little_data(_rows(), old).set_axis(_rows()["site_id"])
    assert not flagged["unseen-inside"] and flagged["unseen-outside"]


def test_todays_rule_only_ever_takes_a_number_away():
    rule = load_model().insufficient_data
    stored = _rows().assign(
        status=["provisional", "provisional", "insufficient_data", "estimate", "insufficient_data"]
    )
    out = under_current_rule(stored, rule).set_index("site_id")["status"]
    assert out.to_dict() == {
        "seen": "provisional",
        "unseen-inside": "insufficient_data",
        "unseen-outside": "insufficient_data",
        "few": "insufficient_data",
        "wide": "insufficient_data",
    }
    # a row the fit marked insufficient is never given a number back
    kept = stored.assign(status="insufficient_data")
    assert (under_current_rule(kept, rule)["status"] == "insufficient_data").all()
    assert stored["status"].iloc[1] == "provisional"  # the input is not changed in place


def test_a_detection_with_no_published_rate_counts_as_a_detected_plume():
    """The rule asks whether a plume was seen, not whether its rate was published (ADR 0064)."""
    from methanewatch.config import load_synthetic
    from methanewatch.model import persistence
    from methanewatch.model.grid import LogRateGrid

    syn = load_synthetic()
    det = pd.DataFrame(
        {
            "site_id": ["a"] * 9 + ["b"] * 9,
            "instrument": "tanager1",
            "detected": [True] + [False] * 17,
            "q_obs_kg_hr": float("nan"),
            "q_sigma_log": float("nan"),
        }
    )
    data = persistence.prepare(
        det,
        LogRateGrid.build(syn.q_min_kg_hr, syn.q_max_kg_hr, 96),
        {"tanager1": syn.instruments["tanager1"].pod},
        release={"tanager1": 1.0},
        meas_sigma_log={"tanager1": None},
    )
    est = pd.DataFrame(
        {
            "n_usable_overpasses": data.n_overpasses.sum(axis=1),
            "n_detections": data.n_overpasses.sum(axis=1) - data.n_nondetect.sum(axis=1),
            "E_t_yr_lo": 100.0,
            "E_t_yr_hi": 900.0,
        }
    )
    assert est["n_detections"].tolist() == [1, 0]
    assert too_little_data(est, load_model().insufficient_data).tolist() == [False, True]
