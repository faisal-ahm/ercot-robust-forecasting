# NOAA LCDv2 Source and Station Validation

## Source

Weather data come from NOAA/NCEI Local Climatological Data Version 2 (LCDv2).

| Metro | Station | GHCN ID |
|---|---|---|
| Dallas-Fort Worth | Dallas/Fort Worth International Airport | `USW00003927` |
| Houston | Houston Intercontinental Airport | `USW00012960` |
| Austin | Austin Camp Mabry | `USW00013958` |
| San Antonio | San Antonio International Airport | `USW00012921` |

The project retains hourly temperature, dew point, relative humidity, and wind speed when available.

## Timestamp handling

LCDv2 hourly observations used here are treated as UTC. Demand and weather are merged on UTC timestamps. `America/Chicago` time is derived afterward for calendar analysis.

## Coverage checks

All four stations were audited by year and variable. Missing observations are kept visible in Dataset v1.0 so later robustness experiments can handle them explicitly. Austin has the most missing weather data, especially wind speed.

## Source links

- https://www.ncei.noaa.gov/products/land-based-station/local-climatological-data
- https://www.ncei.noaa.gov/products/global-historical-climatology-network-hourly
