# Chat-memory evaluation (before)

2026-12-08 13:25 UTC · Windows host, Ollama in Docker (RTX 3050 4 GB) · 20 conversations, 56 turns

| Metric | Value |
|---|---|
| turns | 56 |
| conversations | 20 |
| follow up detection | 75.0% |
| follow up recall | 76.7% |
| standalone kept standalone | 66.7% |
| follow up answer accuracy | 35.7% |
| standalone answer accuracy | 75.0% |
| not in data honesty | 25.0% |
| turn accuracy | 51.8% |
| conversations all correct | 20.0% |
| median latency s | 5.7 |

| Turn | Question | Follow-up? (expected/treated) | Understood as | Status | Correct |
|---|---|---|---|---|---|
| C1.1 | Which artist has the most albums? | -/False |  | completed | no |
| C1.2 | list out top 5 of them | True/True | What are the top 5 artists with the most albums? | completed | no |
| C1.3 | how many tracks does each of them have? | True/False | how many tracks does each of them have? | completed | no |
| C2.1 | Which genre has the most tracks? | -/False |  | completed | yes |
| C2.2 | and the second most? | True/True | Which genre has the second most tracks? | completed | yes |
| C2.3 | how many albums have tracks in that genre? | True/True | How many albums have tracks in the genre that has the most tracks? | completed | no |
| C3.1 | Which customer spent the most money in total? | -/False |  | completed | no |
| C3.2 | which country is she from? | True/False | which country is she from? | completed | no |
| C3.3 | how many customers are from that country? | True/True | How many customers are from the country where the customer who spent the most money in tot | completed | no |
| C4.1 | What are the 3 longest tracks? | -/False |  | completed | yes |
| C4.2 | which albums are they on? | True/True | Which albums are the 3 longest tracks on? | completed | yes |
| C4.3 | who are the artists of those albums? | True/True | Who are the artists of the albums 'The 3 Longest Tracks' and 'Which Albums Are The 3 Longe | failed | no |
| C5.1 | Which song do most people like? | -/False |  | completed | no |
| C5.2 | then which genre was purchased the most times? | True/True | Which genre was purchased the most times? | completed | yes |
| C6.1 | Which 3 artists have the most tracks? | -/False |  | completed | yes |
| C6.2 | which year were these artists founded? | True/False | which year were these artists founded? | failed | yes |
| C6.3 | how many albums does each of them have? | True/False | how many albums does each of them have? | completed | no |
| C7.1 | Which album has the most tracks? | -/False |  | completed | yes |
| C7.2 | who is the artist? | True/False | who is the artist? | completed | no |
| C7.3 | how many different customers bought tracks from that album? | True/True | How many different customers bought tracks from the album with the most tracks? | completed | yes |
| C8.1 | Which employee supports the most customers? | -/False |  | completed | yes |
| C8.2 | what is her job title? | True/True | What is the job title of the employee who supports the most customers? | failed | no |
| C8.3 | and when was she hired? | True/True | When was the employee who supports the most customers hired? | completed | yes |
| C9.1 | Which 2 countries have the most customers? | -/False |  | completed | no |
| C9.2 | what is the total invoice amount for each of those countries? | True/True | What is the total invoice amount for each of the countries with the most customers? | completed | no |
| C10.1 | How many tracks are there? | -/False |  | completed | yes |
| C10.2 | How many playlists are there? | False/True | How many playlists are there? | completed | yes |
| C10.3 | Which media type is used by the most tracks? | False/True | Which media type is used by the most tracks? | completed | no |
| C11.1 | Which genre has the longest average track length? | -/False |  | completed | yes |
| C11.2 | How many employees are there? | False/False | How many employees are there? | completed | yes |
| N1.1 | Which 3 products have generated the most revenue? | -/False |  | completed | yes |
| N1.2 | which suppliers make them? | True/True | Which suppliers make the products that have generated the most revenue? | completed | no |
| N1.3 | which countries are those suppliers in? | True/True | Which countries are the suppliers of the products that have generated the most revenue? | completed | no |
| N2.1 | Which employee handled the most orders? | -/False |  | completed | yes |
| N2.2 | how many of those orders were shipped after the required date? | True/True | How many orders handled by the employee with the most orders were shipped after the requir | completed | no |
| N2.3 | who is her manager? | True/False | who is her manager? | completed | no |
| N3.1 | Which customer placed the most orders? | -/False |  | completed | yes |
| N3.2 | what city is it in? | True/True | What city is the company that placed the most orders located in? | completed | yes |
| N3.3 | what is the most expensive product they ever ordered? | True/True | What is the most expensive product that the company that placed the most orders ever order | completed | yes |
| N4.1 | How many orders were placed in 1997? | -/False |  | completed | yes |
| N4.2 | and in 1998? | True/True | How many orders were placed in 1998? | completed | yes |
| N4.3 | Which shipper carried the most orders? | False/False | Which shipper carried the most orders? | completed | yes |
| N5.1 | Which category has the most products? | -/False |  | completed | yes |
| N5.2 | list them | True/True | What are the names of the products in the category with the most products? | completed | yes |
| N5.3 | Which product has the best customer reviews? | False/False | Which product has the best customer reviews? | completed | no |
| R1.1 | Which 3 countries outside the United Kingdom generated the most revenue? | -/False |  | completed | yes |
| R1.2 | how many customers does each of them have? | True/False | how many customers does each of them have? | completed | no |
| R2.1 | Which product sold the most units? | -/False |  | completed | no |
| R2.2 | in which country was it bought the most? | True/True | In which country did the product with the highest total quantity sold the most units? | completed | no |
| R2.3 | how much revenue did it make in total? | True/True | How much revenue did the product with the highest total quantity sold the most units make  | completed | no |
| R3.1 | What was the total revenue in 2011? | -/False |  | completed | yes |
| R3.2 | and in 2010? | True/True | What was the total revenue in 2010? | completed | yes |
| R3.3 | How many invoices were there in 2011? | False/False | How many invoices were there in 2011? | completed | yes |
| R4.1 | Which customer spent the most? | -/False |  | completed | no |
| R4.2 | which country is that customer from? | True/True | Which country is the customer from who spent the most? | completed | no |
| R4.3 | what rating did that customer give us? | True/True | What rating did the customer who spent the most give us? | completed | no |
