# Insight evaluation (after)

2026-12-10 13:32 UTC · Windows host, Ollama in Docker (RTX 3050 4 GB) · insights.jsonl

| Metric | Value |
|---|---|
| cases | 17 |
| completed | 17 |
| insight recall | 90.0 |
| cases all insights | 88.2 |
| untraceable rate | 0.0 |
| derived per answer | 6.71 |
| causal claims | 0.0 |
| median latency s | 14.3 |

| Case | Question | Status | Expected insights (✓ stated) | Derived | Untraceable | Latency |
|---|---|---|---|---|---|---|
| I1 | Which 10 products generated the most revenue? | completed | ✓ top 10 share of all revenue (%); ✓ leader ahead of second place (%) | 8 | – | 39.6 s |
| I2 | What was the monthly revenue trend in 2011? | completed | ✓ December 2011 is a partial month; ✓ peak month is November | 8 | – | 13.8 s |
| I3 | Revenue by country | completed | ✓ United Kingdom share of all revenue (%) | 8 | – | 30.5 s |
| I4 | Who are the top 5 customers by total spend? | completed | ✓ top 5 customers' share of revenue (%) | 8 | – | 20.9 s |
| I5 | How many orders were placed on each day of the week? | completed | ✓ busiest weekday's share of orders (%) | 12 | – | 19.3 s |
| I6 | What is the total revenue per year? | completed | ✓ 2010 covers only December (partial year) | 1 | – | 11.9 s |
| I7 | Revenue by genre | completed | ✗ Rock share of revenue (%) | 6 | – | 13.9 s |
| I8 | Total sales per year | completed | ✓ change from the first to the last year (%) | 5 | – | 15.1 s |
| I9 | Revenue by billing country | completed | ✓ USA share of revenue (%) | 8 | – | 13.9 s |
| I10 | How many tracks does each media type have? | completed | ✓ MPEG audio share of tracks (%) | 6 | – | 10.8 s |
| I11 | Top 5 artists by revenue | completed | ✓ leader ahead of second place (%); ✓ top 5 share of all revenue (%) | 6 | – | 12.0 s |
| I12 | Revenue by product category | completed | ✓ top category share of revenue (%) | 7 | – | 14.7 s |
| I13 | Revenue per year | completed | ✓ 1998 (and 1996) are partial years | 1 | – | 14.3 s |
| I14 | Sales by employee | completed | ✓ top employee's share of sales (%) | 4 | – | 12.6 s |
| I15 | Top 10 products by revenue | completed | ✓ top 10 share of all revenue (%) | 8 | – | 16.1 s |
| I16 | Number of orders and revenue by country | completed | ✗ revenue per order in the top country (USA) | 13 | – | 62.3 s |
| I17 | Monthly number of orders in 1997 | completed | ✓ change from January to December 1997 (%) | 5 | – | 11.1 s |

## Answers

**I1** Which 10 products generated the most revenue?

> The 10 products that generated the most revenue are REGENCY CAKESTAND 3 TIER, PAPER CRAFT , LITTLE BIRDIE, WHITE HANGING HEART T-LIGHT HOLDER, PARTY BUNTING, JUMBO BAG RED RETROSPOT, MEDIUM CERAMIC TOP STORAGE JAR, RABBIT NIGHT LIGHT, PAPER CHAIN KIT 50'S CHRISTMAS, ASSORTED COLOUR BIRD ORNAMENT, and CHILLI LIGHTS. REGENCY CAKESTAND 3 TIER generated the highest revenue of 174,484.74 GBP, while CHILLI LIGHTS generated the lowest revenue of 54,117.76 GBP. The top 10 products account for 9.4% of all revenue gbp.
> REGENCY CAKESTAND 3 TIER leads with 174,485 GBP, 3.6% ahead of PAPER CRAFT , LITTLE BIRDIE.
> The top 3 products account for 4.4% of all revenue gbp.
> REGENCY CAKESTAND 3 TIER accounts for 1.7% of all revenue gbp.
> The 10 shown make up 9.4% of all revenue gbp.
> The 10 shown make up 9.4% of all revenue gbp (970,101 of 10,272,119, across 3,777 description values in total).
> REGENCY CAKESTAND 3 TIER accounts for 1.7% of all revenue gbp.
> REGENCY CAKESTAND 3 TIER leads with 174,485, 3.6% ahead of PAPER CRAFT , LITTLE BIRDIE (168,470).
> The top 3 (REGENCY CAKESTAND 3 TIER, PAPER CRAFT , LITTLE BIRDIE, WHITE HANGING HEART T-LIGHT HOLDER) account for 4.4% of all revenue gbp.

**I2** What was the monthly revenue trend in 2011?

> The monthly revenue trend in 2011 showed a significant increase from January to November, with the highest revenue of 1,457,746 GBP in November and the lowest of 508,953 GBP in February. The revenue increased by 116.9% from January to November, with the biggest rise occurring from April to May (+43.6%) and the biggest drop from March to April (-25.3%). December 2011 is incomplete, with only 9 days of data, so its revenue gbp (615,502) isn't comparable with a full month.
> Revenue increased by 116.9% from January to November.
> November 2011 had the highest revenue of 1,457,746 GBP.
> February 2011 had the lowest revenue of 508,953 GBP.
> April 2011 to May 2011 had the biggest rise of 43.6%.
> December 2011 is incomplete: the data ends on 2011-12-09 (9 days of the month), so its revenue gbp (615,502) isn't comparable with a full month.
> Revenue gbp went from 671,992 in January 2011 to 1,457,746 in November 2011: +116.9% (complete periods only).
> Peak: November 2011 with 1,457,746; lowest: February 2011 with 508,953 (complete periods only).
> The biggest rise was April 2011 → May 2011 (+43.6%); the biggest drop March 2011 → April 2011 (-25.3%).

**I3** Revenue by country

> The top 5 countries by revenue in GBP are the United Kingdom, Netherlands, EIRE, Germany, and France. The United Kingdom has the highest revenue at 8,748,247.47 GBP, which accounts for 85.2% of the total revenue. The Netherlands comes in second with 283,889 GBP, and EIRE has the third highest revenue at 271,164.3 GBP. The top 3 countries account for 90.6% of the total revenue.
> United Kingdom leads with 8,748,247, 2981.6% ahead of Netherlands.
> The top 3 countries account for 90.6% of the total revenue.
> United Kingdom accounts for 85.2% of the total revenue gbp.
> Netherlands comes in second with 283,889 GBP.
> United Kingdom accounts for 85.2% of the total revenue gbp.
> United Kingdom leads with 8,748,247, 2981.6% ahead of Netherlands (283,889).
> The top 3 (United Kingdom, Netherlands, EIRE) account for 90.6% of the total revenue gbp.

**I4** Who are the top 5 customers by total spend?

> The top 5 customers by total spend are 14646, 18102, 17450, 16446, and 14911. These customers account for 11.8% of all total spend, with 14646 leading with the highest spend of 279,138.02.
> The top 5 customers account for 11.8% of all total spend.
> 14646 leads with the highest spend of 279,138.02.
> 14646 accounts for 3.2% of all total spend.
> 14646 is 7.5% ahead of 18102 in total spend.
> The 5 shown make up 11.8% of all total spend (1,038,094 of 8,761,067, across 4,334 customer id values in total).
> 14646 accounts for 3.2% of all total spend.
> 14646 leads with 279,138, 7.5% ahead of 18102 (259,657).

**I5** How many orders were placed on each day of the week?

> 2010-12-01, 2010-12-02, 2010-12-03, 2010-12-05, 2010-12-06, 2010-12-07, 2010-12-08, 2010-12-09 … (305 rows). 305 row(s). Highest order_count: 5,281 (2011-12-05). Lowest order_count: 220 (2010-12-22). Sum of order_count across rows: 527,789. Order count went from 3,064 in 2010-12-01 to 1,618 in 2011-12-09: -47.2%. Peak: 2011-12-05 with 5,281; lowest: 2010-12-22 with 220.
> Order count went from 3,064 in 2010-12-01 to 1,618 in 2011-12-09: -47.2%.
> Peak: 2011-12-05 with 5,281; lowest: 2010-12-22 with 220.
> The biggest rise was 2011-02-06 → 2011-02-07 (+339.8%); the biggest drop 2010-12-21 → 2010-12-22 (-85.7%).

**I6** What is the total revenue per year?

> 2010.0, 2011.0 (2 rows). 2 row(s). Highest total_revenue: 9,494,110.51 (2,011.00). Lowest total_revenue: 778,008.36 (2,010.00). Sum of total_revenue across rows: 10,272,118.87. 2011 is incomplete: the data ends on 2011-12-09 (343 days of the year), so its total revenue (9,494,111) isn't comparable with a full year. 2010 is incomplete: the data starts on 2010-12-01, so its total revenue (778,008) covers only part of the year.
> 2011 is incomplete: the data ends on 2011-12-09 (343 days of the year), so its total revenue (9,494,111) isn't comparable with a full year.
> 2010 is incomplete: the data starts on 2010-12-01, so its total revenue (778,008) covers only part of the year.

**I7** Revenue by genre

> The top 500 genres by revenue are: The Trooper, Pilot, How to Stop an Exploding Man, The Fix, and Walkabout. The Trooper leads with the highest revenue of $4.95, followed by Pilot with $3.98. The top 3 genres account for 0.6% of the total revenue.
> The Trooper leads with 4.95, 24.4% ahead of Pilot (3.98).
> The top 3 genres account for 0.6% of the total revenue.
> The 500 shown make up 41.0% of all total revenue.
> The lowest revenue is $0.99, which is for the genre 'Walk On'.
> The 500 shown make up 41.0% of all total revenue (954 of 2,329, across 1,888 genre name values in total).
> The Trooper leads with 4.95, 24.4% ahead of Pilot (3.98).
> The top 3 (The Trooper, Pilot, How to Stop an Exploding Man) account for 0.6% of all total revenue.

**I8** Total sales per year

> 2021-01-01, 2021-01-02, 2021-01-03, 2021-01-06, 2021-01-11, 2021-01-19, 2021-02-01, 2021-02-02 … (354 rows). 354 row(s). Highest total_sales: 25.86 (2025-11-13). Lowest total_sales: 0.99 (2021-01-19). Sum of total_sales across rows: 2,328.60. Total sales went from 1.98 in 2021-01-01 to 1.99 in 2025-12-22: +0.5%. Peak: 2025-11-13 with 25.86; lowest: 2021-01-19 with 0.99.
> Total sales went from 1.98 in 2021-01-01 to 1.99 in 2025-12-22: +0.5%.
> Peak: 2025-11-13 with 25.86; lowest: 2021-01-19 with 0.99.
> The biggest rise was 2021-01-19 → 2021-02-01 (+300.0%); the biggest drop 2025-11-13 → 2025-11-21 (-96.2%).

**I9** Revenue by billing country

> The top 5 billing countries by revenue are USA, Canada, France, Brazil, and Germany. USA accounts for 22.5% of the total revenue, leading with 523.72% of the revenue compared to Canada (304). The top 3 countries account for 43.9% of the total revenue.
> USA leads with 523.72% of the total revenue compared to Canada (304).
> The top 3 countries (USA, Canada, France) account for 43.9% of the total revenue.
> USA accounts for 22.5% of the total revenue.
> The total revenue across all countries is 2,328.60.
> USA accounts for 22.5% of the total revenue.
> USA leads with 523, 72.1% ahead of Canada (304).
> The top 3 (USA, Canada, France) account for 43.9% of the total revenue.

**I10** How many tracks does each media type have?

> The query shows that there are 5 media types in the Chinook database. The most popular media type is 'MPEG audio file' with 3,034 tracks, accounting for 86.6% of the total track count. The least popular media type is 'Purchased AAC audio file' with 7 tracks. The total number of tracks across all media types is 3,503.
> MPEG audio file is the most popular media type with 3,034 tracks.
> MPEG audio file leads with 3,034, 1180.2% ahead of Protected AAC audio file (237).
> The total number of tracks across all media types is 3,503.
> Purchased AAC audio file is the least popular media type with 7 tracks.
> MPEG audio file accounts for 86.6% of the total track count.
> MPEG audio file leads with 3,034, 1180.2% ahead of Protected AAC audio file (237).

**I11** Top 5 artists by revenue

> The top 5 artists by revenue are Iron Maiden, U2, Metallica, Led Zeppelin, and Lost. Iron Maiden has the highest revenue of $138.60, while Lost has the lowest revenue of $81.59. The total revenue of all artists is $502.34, with Iron Maiden accounting for 6.0% of the total revenue.
> Iron Maiden leads with 139, 30.8% ahead of U2.
> Iron Maiden accounts for 6.0% of all total revenue.
> The top 5 artists make up 21.6% of all total revenue.
> Lost has the lowest revenue of $81.59.
> The 5 shown make up 21.6% of all total revenue (502 of 2,329, across 165 artist name values in total).
> Iron Maiden accounts for 6.0% of all total revenue.
> Iron Maiden leads with 139, 30.8% ahead of U2 (106).

**I12** Revenue by product category

> The top 5 product categories by revenue are Beverages, Dairy Products, Confections, Meat/Poultry, and Seafood. Beverages have the highest revenue of $267,868.18, followed by Dairy Products with $234,507.28. The top 3 categories account for 52.9% of the total revenue.
> Beverages account for 21.2% of the total revenue.
> Beverages lead with $267,868, 14.2% ahead of Dairy Products.
> The top 3 categories (Beverages, Dairy Products, Confections) account for 52.9% of the total revenue.
> Grains/Cereals have the lowest revenue of $95,744.59.
> Beverages accounts for 21.2% of the total revenue.
> Beverages leads with 267,868, 14.2% ahead of Dairy Products (234,507).
> The top 3 (Beverages, Dairy Products, Confections) account for 52.9% of the total revenue.

**I13** Revenue per year

> 1996.0, 1997.0, 1998.0 (3 rows). 3 row(s). Highest total_revenue: 617,085.20 (1,997.00). Lowest total_revenue: 208,083.97 (1,996.00). Sum of total_revenue across rows: 1,265,793.04. 1998 is incomplete: the data ends on 1998-05-06 (126 days of the year), so its total revenue (440,624) isn't comparable with a full year. 1996 is incomplete: the data starts on 1996-07-04, so its total revenue (208,084) covers only part of the year.
> 1998 is incomplete: the data ends on 1998-05-06 (126 days of the year), so its total revenue (440,624) isn't comparable with a full year.
> 1996 is incomplete: the data starts on 1996-07-04, so its total revenue (208,084) covers only part of the year.

**I14** Sales by employee

> The top 5 employees with the highest sales are Margaret Peacock, Janet Leverling, Nancy Davolio, Andrew Fuller, and Laura Callahan. Margaret Peacock has the highest total sales of $232,890.85, which is 18.4% of the total sales shown. The lowest sales are by Steven Buchanan with $68,792.28.
> Margaret Peacock has the highest sales
> Peacock accounts for 18.4% of total sales
> Nancy Davolio has the second highest sales
> Steven Buchanan has the lowest sales
> Peacock accounts for 18.4% of the total sales shown (232,891 of 1,265,793).

**I15** Top 10 products by revenue

> The top 10 products by revenue are Côte de Blaye, Thüringer Rostbratwurst, Raclette Courdavault, Tarte au sucre, Camembert Pierrot, Gnocchi di nonna Alice, Manjimup Dried Apples, Alice Mutton, Carnarvon Tigers, and Rössle Sauerkraut. Côte de Blaye leads with the highest revenue of 141,396.74, followed by Thüringer Rostbratwurst with 80,368.67. The top 3 products account for 23.1% of all total revenue.
> Côte de Blaye accounts for 11.2% of all total revenue.
> Côte de Blaye leads with 141,397, 75.9% ahead of Thüringer Rostbratwurst.
> The top 3 products account for 23.1% of all total revenue.
> The 10 shown make up 44.2% of all total revenue.
> The 10 shown make up 44.2% of all total revenue (558,961 of 1,265,793, across 77 product name values in total).
> Côte de Blaye accounts for 11.2% of all total revenue.
> Côte de Blaye leads with 141,397, 75.9% ahead of Thüringer Rostbratwurst (80,369).
> The top 3 (Côte de Blaye, Thüringer Rostbratwurst, Raclette Courdavault) account for 23.1% of all total revenue.

**I16** Number of orders and revenue by country

> The query provides the number of orders and revenue by country. The top 5 countries by order count are USA, Germany, Brazil, France, and Italy. The USA has the highest order count with 352 orders, accounting for 16.3% of the total order count. The USA leads with 352 orders, 7.3% ahead of Germany (328 orders). The top 3 countries account for 41.0% of the total order count. Overall, the average revenue per order is 587, with the USA having the highest revenue of 698. The total revenue and order count move together strongly across country values, indicating a pattern but not a cause.
> USA accounts for 16.3% of the total order count.
> USA leads with 352, 7.3% ahead of Germany (328).
> The top 3 (USA, Germany, Brazil) account for 41.0% of the total order count.
> Overall total revenue per order: 587; USA: 698.
> USA accounts for 16.3% of the total order count.
> USA leads with 352, 7.3% ahead of Germany (328).
> The top 3 (USA, Germany, Brazil) account for 41.0% of the total order count.
> Overall total revenue per order: 587; USA: 698.
> Total revenue and order count move together strongly across country values (correlation 0.96); that is a pattern, not a cause.

**I17** Monthly number of orders in 1997

> 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0 … (12 rows). 12 row(s). Highest order_count: 48 (12.00). Lowest order_count: 29 (2.00). Sum of order_count across rows: 408. Order count went from 33 in January to 48 in December: +45.5%. Peak: December with 48; lowest: February with 29.
> Order count went from 33 in January to 48 in December: +45.5%.
> Peak: December with 48; lowest: February with 29.
> The biggest rise was November → December (+41.2%); the biggest drop January → February (-12.1%).

