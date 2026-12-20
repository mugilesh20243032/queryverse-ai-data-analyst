# Chat-memory evaluation (descriptions)

2026-12-20 14:43 UTC · Windows host, Ollama in Docker (RTX 3050 4 GB) · 22 conversations, 60 turns

| Metric | Value |
|---|---|
| turns | 60 |
| conversations | 22 |
| follow up detection | 94.7% |
| follow up recall | 96.9% |
| standalone kept standalone | 83.3% |
| follow up answer accuracy | 90.0% |
| standalone answer accuracy | 100.0% |
| not in data honesty | 100.0% |
| turn accuracy | 95.0% |
| conversations all correct | 86.4% |
| asked on clear turns | 1.7% |
| asked on ambiguous turns | None |
| median latency s | 6.2 |

| Turn | Question | Follow-up? (expected/treated) | Understood as | Status | Correct |
|---|---|---|---|---|---|
| C1.1 | Which artist has the most albums? | -/False |  | completed | yes |
| C1.2 | list out top 5 of them | True/True | Which 5 artists have the most albums? | completed | yes |
| C1.3 | how many tracks does each of them have? | True/True | How many tracks does each of Iron Maiden, Led Zeppelin, Deep Purple, Metallica, and U2 hav | completed | no |
| C2.1 | Which genre has the most tracks? | -/False |  | completed | yes |
| C2.2 | and the second most? | True/True | Which genre has the second most tracks? | completed | yes |
| C2.3 | how many albums have tracks in that genre? | True/True | How many albums have tracks in the Rock genre? | completed | no |
| C3.1 | Which customer spent the most money in total? | -/False |  | completed | yes |
| C3.2 | which country is she from? | True/True | Which country is Helena Holý from? | completed | yes |
| C3.3 | how many customers are from that country? | True/True | How many customers are from the Czech Republic? | completed | yes |
| C4.1 | What are the 3 longest tracks? | -/False |  | completed | yes |
| C4.2 | which albums are they on? | True/True | Which albums are 'Occupation / Precipice', 'Through a Looking Glass', and 'Greetings from  | completed | yes |
| C4.3 | who are the artists of those albums? | True/True | Which artists are the artists of the albums 'Battlestar Galactica, Season 3', 'Lost, Seaso | completed | yes |
| C5.1 | Which song do most people like? | -/False |  | needs_clarification | yes |
| C5.2 | then which genre was purchased the most times? | True/False | then which genre was purchased the most times? | completed | yes |
| C6.1 | Which 3 artists have the most tracks? | -/False |  | completed | yes |
| C6.2 | which year were these artists founded? | True/True | Which year were Iron Maiden, U2, and Led Zeppelin founded? | needs_clarification | yes |
| C6.3 | how many albums does each of them have? | True/True | How many albums does each of Iron Maiden, U2, and Led Zeppelin have? | completed | yes |
| C7.1 | Which album has the most tracks? | -/False |  | completed | yes |
| C7.2 | who is the artist? | True/True | Who is the artist of the album 'Greatest Hits'? | completed | yes |
| C7.3 | how many different customers bought tracks from that album? | True/True | How many different customers bought tracks from the album 'Greatest Hits'? | completed | yes |
| C8.1 | Which employee supports the most customers? | -/False |  | completed | yes |
| C8.2 | what is her job title? | True/True | What is Jane Peacock's job title? | completed | yes |
| C8.3 | and when was she hired? | True/True | When was Jane Peacock hired? | completed | yes |
| C9.1 | Which 2 countries have the most customers? | -/False |  | completed | yes |
| C9.2 | what is the total invoice amount for each of those countries? | True/True | What is the total invoice amount for each of the USA and Canada? | completed | yes |
| C10.1 | How many tracks are there? | -/False |  | completed | yes |
| C10.2 | How many playlists are there? | False/False | How many playlists are there? | completed | yes |
| C10.3 | Which media type is used by the most tracks? | False/False | Which media type is used by the most tracks? | completed | yes |
| C11.1 | Which genre has the longest average track length? | -/False |  | completed | yes |
| C11.2 | How many employees are there? | False/False | How many employees are there? | completed | yes |
| C12.1 | which artist have more albums? | -/False |  | completed | yes |
| C12.2 | list out the top 5 famous song from them | True/True | List the top 5 famous songs by Iron Maiden. | completed | no |
| N1.1 | Which 3 products have generated the most revenue? | -/False |  | completed | yes |
| N1.2 | which suppliers make them? | True/True | Which suppliers make Côte de Blaye, Thüringer Rostbratwurst, and Raclette Courdavault? | completed | yes |
| N1.3 | which countries are those suppliers in? | True/True | Which countries are the suppliers Aux joyeux ecclésiastiques, Gai pâturage, and Plutzer Le | completed | yes |
| N2.1 | Which employee handled the most orders? | -/False |  | completed | yes |
| N2.2 | how many of those orders were shipped after the required date? | True/True | How many orders handled by Margaret Peacock were shipped after the required date? | completed | yes |
| N2.3 | who is her manager? | True/True | Who is Margaret Peacock's manager? | completed | yes |
| N3.1 | Which customer placed the most orders? | -/False |  | completed | yes |
| N3.2 | what city is it in? | True/True | What city is Save-a-lot Markets located in? | completed | yes |
| N3.3 | what is the most expensive product they ever ordered? | True/True | What is the most expensive product Save-a-lot Markets ever ordered? | completed | yes |
| N4.1 | How many orders were placed in 1997? | -/False |  | completed | yes |
| N4.2 | and in 1998? | True/True | How many orders were placed in 1998? | completed | yes |
| N4.3 | Which shipper carried the most orders? | False/False | Which shipper carried the most orders? | completed | yes |
| N5.1 | Which category has the most products? | -/False |  | completed | yes |
| N5.2 | list them | True/True | List the products in the Confections category. | completed | yes |
| N5.3 | Which product has the best customer reviews? | False/True |  (asked: Do you mean this as a new question, or only for the answer t) | needs_clarification | yes |
| R1.1 | Which 3 countries outside the United Kingdom generated the most revenue? | -/False |  | completed | yes |
| R1.2 | how many customers does each of them have? | True/True | How many customers does each of the countries Netherlands, EIRE, and Germany have? | completed | yes |
| R2.1 | Which product sold the most units? | -/False |  | completed | yes |
| R2.2 | in which country was it bought the most? | True/True | In which country was 'PAPER CRAFT , LITTLE BIRDIE' bought the most? | completed | yes |
| R2.3 | how much revenue did it make in total? | True/True | How much revenue did 'PAPER CRAFT , LITTLE BIRDIE' make in total? | completed | yes |
| R3.1 | What was the total revenue in 2011? | -/False |  | completed | yes |
| R3.2 | and in 2010? | True/True | What was the total revenue in 2010? | completed | yes |
| R3.3 | How many invoices were there in 2011? | False/False | How many invoices were there in 2011? | completed | yes |
| R4.1 | Which customer spent the most? | -/False |  | completed | yes |
| R4.2 | which country is that customer from? | True/True | Which country is Customer 14646 from? | completed | yes |
| R4.3 | what rating did that customer give us? | True/True | What rating did Customer 14646 give us? | needs_clarification | yes |
| N6.1 | Which category has the fewest products? | -/False |  | completed | yes |
| N6.2 | list them | True/True | List the products in the Produce category. | completed | yes |
