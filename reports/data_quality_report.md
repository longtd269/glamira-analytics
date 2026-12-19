# Data Quality Report — Sample (100,000 rows)

Sample: `sample.jsonl`

## Summary

| Check | Result | Action Needed |
|-------|--------|---------------|
| Columns with NULL > 50% | 17/32 | No — field theo loại event |
| Duplicate event ids (`_id`) | 0 (0.00%) | No |
| Duplicate (ip, time_stamp) | 3 (0.00%) | Investigate |
| Date range (UTC) | 2020-04-01 → 2020-06-04 | No |
| Future dates | 0 rows | No |
| checkout_success orders / cart lines | 56 / 80 | No |
| Duplicate order_id | 0 | No |
| Unparsable price | 0 lines | No |
| Non-standard price format | 6+ values | Yes — locale-aware parsing |
| Zero price lines | 18 / 80 | Investigate |
| Negative revenue | 0 lines | No |
| Line total > 50,000 (local currency) | 2 lines | Investigate |
| Currencies | 30 distinct: €, £, $, kr, CAD $, CHF, AU $, CLP… | Yes — need FX conversion (Project 07) |
| NULL ip rate | 0.00% | No |
| IP not public / invalid | 10 rows (IPv6: 12) | Minor — skip khi geolocate |

## Key Findings

- ...

## Risks for Full Dataset (41M rows)

- ...

## Appendix — Non-standard price formats

`1.517,00`, `2,771.00`, `1'075.00`, `1.606,00`, `80.965,00`, `1.311,00`

## Appendix — Currencies

| currency   |   count |
|:-----------|--------:|
| €          |     263 |
| £          |      54 |
| $          |      47 |
| kr         |      39 |
| CAD $      |      23 |
| CHF        |      19 |
| AU $       |      15 |
| CLP        |       9 |
| MXN $      |       9 |
| Kč         |       8 |
| zł         |       7 |
| Ft         |       7 |
| SGD $      |       6 |
| RON        |       6 |
| ₺          |       6 |
| AED        |       5 |
| CHF '      |       4 |
| PEN S/     |       3 |
| NZD $      |       3 |
| PEN S/.    |       1 |
| R$         |       1 |
| ￥         |       1 |
| ZAR        |       1 |
| kn         |       1 |
| UYU        |       1 |
| COP $      |       1 |
| лв         |       1 |
| ₫          |       1 |
| NT$        |       1 |
| HKD $      |       1 |
