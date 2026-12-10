# Insight evaluation (phaseA)

2026-12-10 12:56 UTC · Windows host, Ollama in Docker (RTX 3050 4 GB) · insights.jsonl

| Metric | Value |
|---|---|
| cases | 17 |
| completed | 17 |
| insight recall | 85.0 |
| cases all insights | 82.4 |
| untraceable rate | 47.1 |
| derived per answer | 5.94 |
| causal claims | 0.0 |
| median latency s | 7.2 |

| Case | Question | Status | Expected insights (✓ stated) | Derived | Untraceable | Latency |
|---|---|---|---|---|---|---|
| I1 | Which 10 products generated the most revenue? | completed | ✓ top 10 share of all revenue (%); ✓ leader ahead of second place (%) | 7 | 4.4, 4.4, 1.02721e+07, 3777, 4.4 | 24.0 s |
| I2 | What was the monthly revenue trend in 2011? | completed | ✓ December 2011 is a partial month; ✓ peak month is November | 7 | – | 7.2 s |
| I3 | Revenue by country | completed | ✓ United Kingdom share of all revenue (%) | 9 | – | 13.3 s |
| I4 | Who are the top 5 customers by total spend? | completed | ✓ top 5 customers' share of revenue (%) | 9 | 8.76107e+06, 4334 | 10.2 s |
| I5 | How many orders were placed on each day of the week? | completed | ✓ busiest weekday's share of orders (%) | 12 | – | 10.2 s |
| I6 | What is the total revenue per year? | completed | ✓ 2010 covers only December (partial year) | 1 | 343, 343 | 7.1 s |
| I7 | Revenue by genre | completed | ✗ Rock share of revenue (%) | 6 | 41, 41, 2329, 1888 | 7.2 s |
| I8 | Total sales per year | completed | ✓ change from the first to the last year (%) | 4 | -96.2 | 8.2 s |
| I9 | Revenue by billing country | completed | ✓ USA share of revenue (%) | 6 | – | 6.2 s |
| I10 | How many tracks does each media type have? | completed | ✓ MPEG audio share of tracks (%) | 5 | – | 6.1 s |
| I11 | Top 5 artists by revenue | completed | ✓ leader ahead of second place (%); ✓ top 5 share of all revenue (%) | 6 | 2329, 165 | 7.2 s |
| I12 | Revenue by product category | completed | ✓ top category share of revenue (%) | 7 | – | 7.2 s |
| I13 | Revenue per year | completed | ✓ 1998 (and 1996) are partial years | 1 | 126, 126 | 7.1 s |
| I14 | Sales by employee | completed | ✓ top employee's share of sales (%) | 4 | – | 7.2 s |
| I15 | Top 10 products by revenue | completed | ✓ top 10 share of all revenue (%) | 9 | 23.1, 23.1, 1.26579e+06, 23.1 | 8.2 s |
| I16 | Number of orders and revenue by country | completed | ✗ revenue per order in the top country (USA) | 7 | – | 29.5 s |
| I17 | Monthly number of orders in 1997 | completed | ✗ change from January to December 1997 (%) | 1 | – | 5.1 s |

## Answers

**I1** Which 10 products generated the most revenue?

> The 10 products that generated the most revenue are REGENCY CAKESTAND 3 TIER, PAPER CRAFT , LITTLE BIRDIE, WHITE HANGING HEART T-LIGHT HOLDER, PARTY BUNTING, JUMBO BAG RED RETROSPOT, MEDIUM CERAMIC TOP STORAGE JAR, RABBIT NIGHT LIGHT, PAPER CHAIN KIT 50'S CHRISTMAS, ASSORTED COLOUR BIRD ORNAMENT, and CHILLI LIGHTS. REGENCY CAKESTAND 3 TIER generated the highest revenue of 174,484.74 GBP, while CHILLI LIGHTS generated the lowest revenue of 54,117.76 GBP. The top 3 products accounted for 4.4% of all revenue.
> REGENCY CAKESTAND 3 TIER leads with 174,485 GBP, 3.6% ahead of PAPER CRAFT , LITTLE BIRDIE.
> The top 3 products account for 4.4% of all revenue.
> REGENCY CAKESTAND 3 TIER accounts for 1.7% of all revenue.
> The 10 shown make up 9.4% of all revenue gbp.
> The 10 shown make up 9.4% of all revenue gbp (970,101 of 10,272,119, across 3,777 description values in total).
> REGENCY CAKESTAND 3 TIER accounts for 1.7% of all revenue gbp.
> REGENCY CAKESTAND 3 TIER leads with 174,485, 3.6% ahead of PAPER CRAFT , LITTLE BIRDIE (168,470).
> The top 3 (REGENCY CAKESTAND 3 TIER, PAPER CRAFT , LITTLE BIRDIE, WHITE HANGING HEART T-LIGHT HOLDER) account for 4.4% of all revenue gbp.

**I2** What was the monthly revenue trend in 2011?

> The monthly revenue trend in 2011 showed a significant increase from January to November, with the highest revenue of 1,457,746 GBP in November and the lowest of 508,953 GBP in February. The revenue increased by 116.9% from January to November, with the biggest rise occurring from April to May (+43.6%) and the biggest drop from March to April (-25.3%). December 2011 is incomplete, with only 9 days of data, so its revenue is not comparable to a full month.
> Revenue increased by 116.9% from January to November
> November 2011 had the highest revenue
> February 2011 had the lowest revenue
> April 2011 to May 2011 had the biggest rise
> December 2011 is incomplete: the data ends on 2011-12-09 (9 days of the month), so its revenue gbp (615,502) isn't comparable with a full month.
> Revenue gbp went from 671,992 in January 2011 to 1,457,746 in November 2011: +116.9% (complete periods only).
> Peak: November 2011 with 1,457,746; lowest: February 2011 with 508,953 (complete periods only).
> The biggest rise was April 2011 → May 2011 (+43.6%); the biggest drop March 2011 → April 2011 (-25.3%).

**I3** Revenue by country

> The top 5 countries by revenue in GBP are the United Kingdom, Netherlands, EIRE, Germany, and France. The United Kingdom accounts for 85.2% of the total revenue, leading with 8,748,247 GBP, which is 2981.6% ahead of the Netherlands (283,889 GBP). The top 3 countries account for 90.6% of the total revenue.
> United Kingdom leads with 8,748,247 GBP, accounting for 85.2% of total revenue.
> Netherlands is the second highest with 283,889 GBP.
> The top 3 countries account for 90.6% of total revenue.
> United Kingdom's revenue is 2981.6% higher than Netherlands.
> United Kingdom accounts for 85.2% of the total revenue gbp.
> United Kingdom leads with 8,748,247, 2981.6% ahead of Netherlands (283,889).
> The top 3 (United Kingdom, Netherlands, EIRE) account for 90.6% of the total revenue gbp.

**I4** Who are the top 5 customers by total spend?

> The top 5 customers by total spend are 14646, 18102, 17450, 16446, and 14911. Customer 14646 has the highest total spend of 279,138.02, followed by 18102 with 259,657.3. The 5 shown make up 11.8% of all total spend.
> Customer 14646 leads with 279,138, 7.5% ahead of 18102.
> The 5 shown make up 11.8% of all total spend.
> Customer 14646 accounts for 3.2% of all total spend.
> The total spend across all customers is 1,038,094.33.
> The 5 shown make up 11.8% of all total spend (1,038,094 of 8,761,067, across 4,334 customer id values in total).
> 14646 accounts for 3.2% of all total spend.
> 14646 leads with 279,138, 7.5% ahead of 18102 (259,657).

**I5** How many orders were placed on each day of the week?

> 2010-12-01, 2010-12-02, 2010-12-03, 2010-12-05, 2010-12-06, 2010-12-07, 2010-12-08, 2010-12-09 … (305 rows). 305 row(s). Highest order_count: 5,281 (2011-12-05). Lowest order_count: 220 (2010-12-22). Sum of order_count across rows: 527,789. Order count went from 3,064 in 2010-12-01 to 1,618 in 2011-12-09: -47.2%. Peak: 2011-12-05 with 5,281; lowest: 2010-12-22 with 220.
> Order count went from 3,064 in 2010-12-01 to 1,618 in 2011-12-09: -47.2%.
> Peak: 2011-12-05 with 5,281; lowest: 2010-12-22 with 220.
> The biggest rise was 2011-02-06 → 2011-02-07 (+339.8%); the biggest drop 2010-12-21 → 2010-12-22 (-85.7%).

**I6** What is the total revenue per year?

> 2,010.00, 2,011.00 (2 rows). 2 row(s). Highest year: 2,011.00. Lowest year: 2,010.00. Sum of year across rows: 4,021.00. 2011 is incomplete: the data ends on 2011-12-09 (343 days of the year), so its total revenue (9,494,111) isn't comparable with a full year. 2010 is incomplete: the data starts on 2010-12-01, so its total revenue (778,008) covers only part of the year.
> 2011 is incomplete: the data ends on 2011-12-09 (343 days of the year), so its total revenue (9,494,111) isn't comparable with a full year.
> 2010 is incomplete: the data starts on 2010-12-01, so its total revenue (778,008) covers only part of the year.

**I7** Revenue by genre

> The top 500 genres by revenue are: The Trooper, Pilot, How to Stop an Exploding Man, The Fix, and Walkabout. The Trooper leads with the highest revenue of $4.95, followed by Pilot with $3.98. The top 3 genres account for 0.6% of all total revenue.
> The Trooper leads with 4.95, 24.4% ahead of Pilot (3.98).
> The top 3 genres account for 0.6% of all total revenue.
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

> The top 5 billing countries by revenue are USA, Canada, France, Brazil, and Germany. USA accounts for the highest revenue, with $523.06, followed by Canada with $303.96. The USA leads with 523.72% of the total revenue compared to Canada.
> USA accounts for 22.5% of the total total revenue.
> USA leads with 523, 72.1% ahead of Canada (304).
> The top 3 (USA, Canada, France) account for 43.9% of the total total revenue.
> Argentina has the lowest revenue, with $46.62.
> USA accounts for 22.5% of the total total revenue.
> USA leads with 523, 72.1% ahead of Canada (304).
> The top 3 (USA, Canada, France) account for 43.9% of the total total revenue.

**I10** How many tracks does each media type have?

> The query shows that there are 5 media types in the Chinook database. The most popular media type is MPEG audio file, which has 3,034 tracks. The least popular is Purchased AAC audio file, which has 7 tracks. MPEG audio file accounts for 86.6% of the total track count.
> MPEG audio file is the most popular media type with 3,034 tracks.
> Purchased AAC audio file is the least popular media type with 7 tracks.
> MPEG audio file leads with 3,034 tracks, 1180.2% ahead of Protected AAC audio file (237).
> MPEG audio file accounts for 86.6% of the total track count.
> MPEG audio file accounts for 86.6% of the total track count.
> MPEG audio file leads with 3,034, 1180.2% ahead of Protected AAC audio file (237).

**I11** Top 5 artists by revenue

> The top 5 artists by revenue are Iron Maiden, U2, Metallica, Led Zeppelin, and Lost. Iron Maiden has the highest revenue of $138.60, while Lost has the lowest revenue of $81.59. The 5 shown make up 21.6% of all total revenue.
> Iron Maiden accounts for 6.0% of all total revenue.
> Iron Maiden leads with 139, 30.8% ahead of U2 (106).
> The 5 shown make up 21.6% of all total revenue.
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
> Beverages accounts for 21.2% of the total total revenue.
> Beverages leads with 267,868, 14.2% ahead of Dairy Products (234,507).
> The top 3 (Beverages, Dairy Products, Confections) account for 52.9% of the total total revenue.

**I13** Revenue per year

> 1,996.00, 1,997.00, 1,998.00 (3 rows). 3 row(s). Highest year: 1,998.00. Lowest year: 1,996.00. Sum of year across rows: 5,991.00. 1998 is incomplete: the data ends on 1998-05-06 (126 days of the year), so its total revenue (440,624) isn't comparable with a full year. 1996 is incomplete: the data starts on 1996-07-04, so its total revenue (208,084) covers only part of the year.
> 1998 is incomplete: the data ends on 1998-05-06 (126 days of the year), so its total revenue (440,624) isn't comparable with a full year.
> 1996 is incomplete: the data starts on 1996-07-04, so its total revenue (208,084) covers only part of the year.

**I14** Sales by employee

> The top 5 employees with the highest sales are Margaret Peacock, Janet Leverling, Nancy Davolio, Andrew Fuller, and Laura Callahan. Margaret Peacock has the highest total sales of $232,890.85, which is 18.4% of the total sales shown. The lowest sales were by Steven Buchanan with $68,792.28.
> Margaret Peacock has the highest sales
> Janet Leverling and Nancy Davolio are the second and third highest sales
> Steven Buchanan has the lowest sales
> Peacock accounts for 18.4% of the total sales
> Peacock accounts for 18.4% of the total sales shown (232,891 of 1,265,793).

**I15** Top 10 products by revenue

> The top 10 products by revenue are Côte de Blaye, Thüringer Rostbratwurst, Raclette Courdavault, Tarte au sucre, Camembert Pierrot, Gnocchi di nonna Alice, Manjimup Dried Apples, Alice Mutton, Carnarvon Tigers, and Rössle Sauerkraut. Côte de Blaye leads with the highest revenue of 141,397, accounting for 11.2% of all total revenue. The top 3 products account for 23.1% of all total revenue.
> Côte de Blaye is the top product by revenue, accounting for 11.2% of total revenue.
> The top 3 products (Côte de Blaye, Thüringer Rostbratwurst, Raclette Courdavault) account for 23.1% of total revenue.
> Côte de Blaye leads with 141,397, 75.9% ahead of Thüringer Rostbratwurst.
> The 10 shown make up 44.2% of all total revenue.
> The 10 shown make up 44.2% of all total revenue (558,961 of 1,265,793, across 77 product name values in total).
> Côte de Blaye accounts for 11.2% of all total revenue.
> Côte de Blaye leads with 141,397, 75.9% ahead of Thüringer Rostbratwurst (80,369).
> The top 3 (Côte de Blaye, Thüringer Rostbratwurst, Raclette Courdavault) account for 23.1% of all total revenue.

**I16** Number of orders and revenue by country

> The query provides the number of orders and revenue by country. The top 5 countries by order count are USA, Germany, Brazil, France, and Italy. The USA has the highest order count with 352 orders, accounting for 16.3% of the total order count. The USA leads with 352 orders, 7.3% ahead of Germany (328 orders). The top 3 countries account for 41.0% of the total order count. Overall, the order count and total revenue move together strongly across country values.
> USA accounts for 16.3% of the total order count.
> USA leads with 352, 7.3% ahead of Germany (328).
> The top 3 (USA, Germany, Brazil) account for 41.0% of the total order count.
> Order count and total revenue move together strongly across country values.
> USA accounts for 16.3% of the total order count.
> USA leads with 352, 7.3% ahead of Germany (328).
> The top 3 (USA, Germany, Brazil) account for 41.0% of the total order count.
> Overall order count per revenue: 0; USA: 0.
> Order count and total revenue move together strongly across country values (correlation 0.96); that is a pattern, not a cause.

**I17** Monthly number of orders in 1997

> 1.00, 2.00, 3.00, 4.00, 5.00, 6.00, 7.00, 8.00 … (12 rows). 12 row(s). Highest month: 12.00. Lowest month: 1.00. Sum of month across rows: 78.00.

