"""The insufficient-data rule (PLAN 6.6, ADR 0044), kept apart from the model code.

A fit applies it when it writes its estimates. Publishing and the checks apply it again to a
stored fit, so a landfill is shown under today's rule whichever fit its row came from. Nothing
here needs the sampler, so the publishing code can use it without loading one.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from methanewatch.config import InsufficientData


def too_little_data(est: pd.DataFrame, rule: InsufficientData) -> pd.Series:
    """The parts of the insufficient-data rule that are read off a row (PLAN 6.6).

    True where a site has too few usable passes, too few passes with a plume, or a range too
    wide. A fit that failed its diagnostics is the remaining part of the rule and is the caller's.
    """
    width = np.log10(est["E_t_yr_hi"] / est["E_t_yr_lo"].clip(lower=1e-12))
    return (
        (est["n_usable_overpasses"] < rule.min_usable_overpasses)
        | (est["n_detections"] < rule.min_detections)
        | (width > rule.max_interval_orders_of_magnitude)
    )


def under_current_rule(est: pd.DataFrame, rule: InsufficientData) -> pd.DataFrame:
    """A stored fit's estimates with today's rule applied to their status (ADR 0044).

    A fit records the status its rows had under the rule of its day. A row that today's rule
    leaves without a number is marked ``insufficient_data`` here; a row the fit itself marked
    insufficient stays so, since that may rest on diagnostics this table cannot redo.
    """
    out = est.copy()
    out.loc[too_little_data(out, rule).to_numpy(), "status"] = "insufficient_data"
    return out
