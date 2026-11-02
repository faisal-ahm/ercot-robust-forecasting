from pathlib import Path

import numpy as np
import pandas as pd

from ercot_robust.acquisition.noaa import station_year_url
from ercot_robust.preprocessing.noaa import parse_numeric, load_station_csv, aggregate_station_to_hour


def test_lcdv2_station_year_url_uses_ghcn_id():
    url = station_year_url("USW00003927", 2020)
    assert "LCD_USW00003927_2020.csv" in url


def test_parse_numeric_handles_qualifiers_and_missing():
    assert parse_numeric(" 25.6") == 25.6
    assert parse_numeric("25.6s") == 25.6
    assert parse_numeric("-2.1*") == -2.1
    assert np.isnan(parse_numeric(""))
    assert np.isnan(parse_numeric("T"))


def test_noaa_timestamp_is_interpreted_as_utc(tmp_path: Path):
    p = tmp_path / "LCD_USW00003927_2020.csv"
    p.write_text(
        "STATION,DATE,HourlyDryBulbTemperature,HourlyDewPointTemperature,HourlyRelativeHumidity,HourlyWindSpeed\n"
        "USW00003927,2020-06-01T12:53:00,30.0,20.0,55,4.1\n"
        "USW00003927,2020-06-01T13:53:00,31.0,20.5,52,4.5\n",
        encoding="utf-8",
    )
    out = load_station_csv(p, station_key="dfw")
    assert pd.api.types.is_datetime64_any_dtype(out["datetime_utc"])
    assert str(out["datetime_utc"].dt.tz) == "UTC"
    assert out.loc[0, "dfw_temp_c"] == 30.0


def test_hourly_aggregation_uses_last_valid_report(tmp_path: Path):
    p = tmp_path / "x.csv"
    p.write_text(
        "STATION,DATE,HourlyDryBulbTemperature\n"
        "USW00003927,2020-06-01T12:10:00,29.0\n"
        "USW00003927,2020-06-01T12:53:00,30.0\n",
        encoding="utf-8",
    )
    raw = load_station_csv(p, station_key="dfw")
    out = aggregate_station_to_hour(raw, station_key="dfw")
    assert len(out) == 1
    assert out.loc[0, "dfw_temp_c"] == 30.0
