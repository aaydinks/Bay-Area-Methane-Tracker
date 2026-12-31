import pandas as pd
import pandera.errors
import pytest

from methanewatch import schemas


def test_a_rate_needs_a_detection_but_a_detection_needs_no_rate():
    good = pd.DataFrame(
        {
            "overpass_id": ["a:emit:2025-01-01", "a:emit:2025-02-01"],
            "site_id": ["a", "a"],
            "instrument": ["emit", "emit"],
            "detected": [True, False],
            "q_obs_kg_hr": [450.0, None],
            "q_sigma_log": [0.3, None],
        }
    )
    schemas.detections.validate(good)
    # Detected, rate not published
    schemas.detections.validate(good.assign(q_obs_kg_hr=None, q_sigma_log=None))
    # A rate on a pass that saw nothing
    with pytest.raises(pandera.errors.SchemaError, match="detected is False"):
        schemas.detections.validate(good.assign(q_obs_kg_hr=[450.0, 100.0]))
    # An error with no rate to go with it
    with pytest.raises(pandera.errors.SchemaError, match="q_sigma_log must be missing"):
        schemas.detections.validate(good.assign(q_obs_kg_hr=None))


def _check_row(**kw) -> dict:
    return {
        "check_id": "c1",
        "site_id": "sonoma-central",
        "check_type": "air-district-notice",
        "repair_kind": None,
        "date_start": "2023-06-15",
        "date_end": None,
        "date_confidence": "exact",
        "description": "surface monitoring round with leaks above the limit",
        "source_doc": "air-district-notice-2023-06.pdf",
        "source_doc_title": "Notice of Violation A12345",
        "source_url": None,
        "source_page": None,
    } | kw


def test_checks_need_a_source_document():
    with pytest.raises(pandera.errors.SchemaError):
        schemas.checks.validate(pd.DataFrame([_check_row(source_doc="")]))
    schemas.checks.validate(pd.DataFrame([_check_row()]))


@pytest.mark.parametrize("check_type", schemas.CHECK_TYPES)
def test_every_check_type_is_accepted(check_type):
    kind = "cover" if check_type == "operator-repair" else None
    schemas.checks.validate(pd.DataFrame([_check_row(check_type=check_type, repair_kind=kind)]))


def test_unknown_check_type_and_repair_without_kind_are_rejected():
    with pytest.raises(pandera.errors.SchemaError):
        schemas.checks.validate(pd.DataFrame([_check_row(check_type="epa-inspection")]))
    with pytest.raises(pandera.errors.SchemaError):
        schemas.checks.validate(pd.DataFrame([_check_row(check_type="operator-repair")]))
    schemas.checks.validate(
        pd.DataFrame([_check_row(check_type="operator-repair", repair_kind="leak-repair")])
    )
