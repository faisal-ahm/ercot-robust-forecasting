# ERCOT / EIA-930 Domain Background

## What is being measured?
ERCOT is the balancing authority operating most of the Texas interconnection. A balancing authority continuously matches physical electricity supply and demand within its footprint. EIA-930 centralizes hourly operating reports from U.S. balancing authorities.

For this project, the target is **ERCO actual system demand for each reported hour**, not retail sales, wholesale price, plant-level generation, or an estimate of unconstrained economic demand.

## Why demand is forecastable
EIA identifies temperature, time of day and day of week as major drivers of hourly demand. This is physically and behaviorally plausible: human activity follows daily/weekly schedules, while air-conditioning and heating consumption respond to weather. Consequently demand exhibits strong serial correlation and calendar seasonality, while weather contributes a nonlinear load response.

Texas generally has large cooling loads in hot periods. Extreme cold can also sharply increase electricity use. A simple linear temperature coefficient can miss the U-shaped relationship in which moderate temperatures require less space conditioning than very hot or very cold conditions.

## Why February 2021 requires special care
Observed EIA/ ERCOT demand during forced load shedding is not necessarily equal to the amount consumers would have demanded had service remained available. In a scarcity event, customers can be disconnected physically; the measured system load then reflects both underlying need and involuntary curtailment. Forecast error during this period cannot automatically be interpreted as a model's inability to estimate unconstrained demand.

## Reporting latency matters
EIA states that EIA-930 respondents post same-day hourly demand within 60 minutes after the end of the reported hour. This creates a distinction between:
- the physical hour the demand belongs to;
- the timestamp used to label the hour;
- the time at which the value becomes available to a real operator/model.

The project's main retrospective benchmark uses `D_t` to predict `D_(t+1)` because this directly isolates robustness to data-quality failures and is conventional in one-step historical forecasting. A strict operational sensitivity analysis must separately test a reporting-lag scenario in which the newest usable demand is older.

## Variables intentionally excluded from Month 1
Generation by fuel, interchange and price are not needed to establish the central forecasting/robustness question. Including them would expand source availability rules and increase leakage risk. They can be reconsidered only if later evidence shows that the basic load/weather/calendar models are inadequate for the research question.

## Sources consulted
- EIA Form EIA-930 survey description: https://www.eia.gov/Survey/
- EIA Hourly Electric Grid Monitor background: https://www.eia.gov/todayinenergy/detail.php?id=43295
- EIA API documentation: https://www.eia.gov/opendata/documentation.php
