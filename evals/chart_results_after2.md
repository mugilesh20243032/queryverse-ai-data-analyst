# Chart evaluation (after2)

2026-12-10 13:55 UTC · Windows host, Ollama in Docker (RTX 3050 4 GB) · 30 questions

| Metric | Value |
|---|---|
| cases | 30 |
| completed | 30 |
| default fits | 80.0 |
| right offered | 80.0 |
| options mean | 4.3 |
| chart types used | ['bar', 'combo', 'donut', 'hbar', 'heatmap', 'histogram', 'line', 'map', 'metric', 'scatter', 'table'] |
| by intent | {'concentration': '0/1', 'distribution': '2/3', 'distribution_by_group': '0/1', 'geography': '4/4', 'kpi': '1/1', 'ranking': '4/4', 'relationship': '1/3', 'share': '3/3', 'trend': '5/5', 'trend_by_group': '0/1', 'two_dimensions': '2/2', 'two_measures': '2/2'} |

| Case | Question | Intent | Right charts | Shown | Offered | Fits |
|---|---|---|---|---|---|---|
| V1 | Monthly revenue in 2011 | trend | line, area, combo | line | line, area, bar, table | yes |
| V2 | Number of invoices per month in 2011 | trend | line, area | line | line, area, bar, table | yes |
| V3 | Monthly revenue and number of orders in 2011 | two_measures | combo | combo | combo, line, bar, table | yes |
| V4 | Top 10 products by quantity sold | ranking | hbar, bar, pareto | hbar | bar, hbar, treemap, pareto, table | yes |
| V5 | Revenue by country | geography | map, hbar, treemap | map | bar, hbar, map, treemap, pareto, table | yes |
| V6 | What share of revenue does each of the top 5 countries outside the UK have? | share | donut, treemap, pareto | donut | bar, hbar, map, treemap, pareto, donut, table | yes |
| V7 | Distribution of invoice totals | distribution | histogram, box | histogram | histogram, box, table | yes |
| V8 | Revenue by weekday and hour of day | two_dimensions | heatmap | heatmap | heatmap, table | yes |
| V9 | Monthly revenue in 2011 for the top 3 countries outside the UK | trend_by_group | line, area, stacked_bar | bar | bar, hbar, map, treemap, donut, table | no |
| V10 | Total revenue in 2011 | kpi | metric | metric | metric, table | yes |
| V11 | How concentrated is revenue across the top 20 products? | concentration | pareto, hbar | metric | metric, table | no |
| V12 | For the top 50 products, average unit price versus total quantity sold | relationship | scatter, bubble | scatter | bar, hbar, combo, scatter, table | yes |
| V13 | Number of customers per country | geography | map, hbar, treemap | hbar | bar, hbar, treemap, pareto, table | yes |
| V14 | Average order value by month in 2011 | trend | line, area | line | line, area, bar, table | yes |
| V15 | Number of tracks per genre | ranking | hbar, bar, treemap | hbar | bar, hbar, treemap, pareto, table | yes |
| V16 | Revenue per month | trend | line, area | line | line, area, bar, table | yes |
| V17 | Share of revenue by media type | share | donut, treemap | donut | bar, hbar, treemap, pareto, donut, table | yes |
| V18 | Track length versus unit price for all tracks | relationship | scatter, bubble | metric | metric, table | no |
| V19 | Distribution of track lengths in minutes | distribution | histogram, box | table | table | no |
| V20 | Track length distribution by genre | distribution_by_group | box | hbar | bar, hbar, treemap, pareto, table | no |
| V21 | Revenue by billing country | geography | map, hbar, treemap | map | bar, hbar, map, treemap, pareto, table | yes |
| V22 | Number of invoices and total revenue per year | two_measures | combo | combo | line, area, bar, combo, table | yes |
| V23 | Number of customers per sales support agent | ranking | bar, hbar, donut | bar | bar, hbar, treemap, donut, table | yes |
| V24 | Number of orders per month in 1997 | trend | line, area | line | line, area, bar, table | yes |
| V25 | Revenue share by product category | share | donut, treemap | donut | bar, hbar, treemap, pareto, donut, table | yes |
| V26 | Distribution of freight costs | distribution | histogram, box | histogram | histogram, box, table | yes |
| V27 | Number of orders by ship country | geography | map, hbar | map | bar, hbar, map, treemap, pareto, table | yes |
| V28 | Revenue by category and year | two_dimensions | grouped_bar, stacked_bar, heatmap, line | heatmap | line, area, stacked_bar, grouped_bar, heatmap, table | yes |
| V29 | How many products does each supplier provide? | ranking | hbar, treemap, bar | hbar | bar, hbar, treemap, pareto, table | yes |
| V30 | Freight cost versus order value for each order | relationship | scatter, bubble | table | table | no |
