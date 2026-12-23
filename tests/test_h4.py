import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from symsub.firm_size import baseline_assets

spec = importlib.util.spec_from_file_location(
    "h4_peers", Path(__file__).parents[1] / "analysis" / "h4_peers.py")
h4 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h4)


def test_peer_share_leaves_the_firm_out():
    share = h4.peer_share(pd.Series(["a", "a", "a", "b", "b"]), pd.Series([True, False, False, True, True]))
    assert share.tolist() == [0.0, 0.5, 0.5, 1.0, 1.0]


def firms(first_symbolic, first_substantive):
    n = len(first_symbolic)
    return pd.DataFrame({"cik": [str(i) for i in range(n)], "sic": "2834", "ring": "2", "form": "10-K",
                         "symbolic": first_symbolic, "substantive": first_substantive, "keyword": 2020})


def test_risk_set_drops_earlier_disclosers_and_non_filers():
    f = firms([2022, 2023, 2024, 9999, 9999, 9999], [2022, 9999, 9999, 9999, 9999, 9999])
    reports = pd.DataFrame({"cik": ["0", "1", "2", "3", "4"], "fy": 2023})  # firm 5 did not file
    d = h4.risk_set(f, reports, "symbolic", [2023], 2, None).set_index("cik")
    assert list(d.index) == ["1", "2", "3", "4"]
    assert d["event"].to_dict() == {"1": 1.0, "2": 0.0, "3": 0.0, "4": 0.0}
    assert np.allclose(d["peers"], 10 * 1 / 5)  # only firm 0 had disclosed by FY2022


def test_risk_set_leaves_out_small_industries():
    f = firms([9999] * 5, [9999] * 5)
    reports = pd.DataFrame({"cik": f["cik"], "fy": 2023})
    assert h4.risk_set(f, reports, "symbolic", [2023], 2, None).empty


def assets(rows):
    return pd.DataFrame(rows, columns=["adsh", "ddate", "uom", "value"])


COHORT = pd.DataFrame({"adsh": ["x"], "cik": ["1"], "period": ["20211231"]})


def test_baseline_assets_prefers_us_dollars_and_the_period_end():
    out = baseline_assets(assets([("x", "20201231", "USD", "5"), ("x", "20211231", "CNY", "70"),
                                  ("x", "20211231", "USD", "11")]), COHORT)
    assert out["total_assets_usd"].tolist() == [11.0]


def test_baseline_assets_converts_and_rejects_unknown_currency():
    out = baseline_assets(assets([("x", "20211231", "EUR", "0.845494")]), COHORT)
    assert out["total_assets_usd"].iloc[0] == pytest.approx(1.0)
    with pytest.raises(ValueError, match="exchange rate"):
        baseline_assets(assets([("x", "20211231", "XXX", "1")]), COHORT)
