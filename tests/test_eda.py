import numpy as np
import pandas as pd

from ercot_robust.analysis.eda import basic_demand_summary, autocorrelation_table


def test_eda_functions_return_expected_shapes():
    ts = pd.date_range("2020-01-01", periods=200, freq="h", tz="UTC")
    demand = 50000 + 5000 * np.sin(np.arange(200) * 2 * np.pi / 24)
    df = pd.DataFrame({"datetime_utc": ts, "demand_mwh": demand})
    annual = basic_demand_summary(df)
    ac = autocorrelation_table(df)
    assert 2020 in annual.index
    assert set(ac["lag_hours"]) == {1, 2, 24, 48, 168}
    assert ac.loc[ac["lag_hours"] == 24, "autocorrelation"].iloc[0] > 0.99
