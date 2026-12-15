# Chat-memory evaluation (meaning_on)

2026-12-15 14:09 UTC · Windows host, Ollama in Docker (RTX 3050 4 GB) · 22 conversations, 60 turns

| Metric | Value |
|---|---|
| turns | 60 |
| conversations | 22 |
| follow up detection | 94.7% |
| follow up recall | 100.0% |
| standalone kept standalone | 66.7% |
| follow up answer accuracy | 56.7% |
| standalone answer accuracy | 69.2% |
| not in data honesty | 100.0% |
| turn accuracy | 65.0% |
| conversations all correct | 45.5% |
| asked on clear turns | 46.7% |
| asked on ambiguous turns | None |
| median latency s | 24.9 |

| Turn | Question | Follow-up? (expected/treated) | Understood as | Status | Correct |
|---|---|---|---|---|---|
| C1.1 | Which artist has the most albums? | -/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | yes |
| C1.2 | list out top 5 of them | True/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | yes |
| C1.3 | how many tracks does each of them have? | True/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | no |
| C2.1 | Which genre has the most tracks? | -/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | no |
| C2.2 | and the second most? | True/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | no |
| C2.3 | how many albums have tracks in that genre? | True/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | no |
| C3.1 | Which customer spent the most money in total? | -/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | yes |
| C3.2 | which country is she from? | True/True | Which country is Helena Holý from? | completed | yes |
| C3.3 | how many customers are from that country? | True/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | yes |
| C4.1 | What are the 3 longest tracks? | -/False |  | completed | yes |
| C4.2 | which albums are they on? | True/True | Which albums are 'Occupation / Precipice', 'Through a Looking Glass', and 'Greetings from  | completed | yes |
| C4.3 | who are the artists of those albums? | True/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | yes |
| C5.1 | Which song do most people like? | -/False |  | needs_clarification | yes |
| C5.2 | then which genre was purchased the most times? | True/True |  (asked: Do you mean this as a new question, or only for the answer t) | completed | yes |
| C6.1 | Which 3 artists have the most tracks? | -/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | no |
| C6.2 | which year were these artists founded? | True/True | Which years were Iron Maiden, Led Zeppelin, and Deep Purple founded? | needs_clarification | yes |
| C6.3 | how many albums does each of them have? | True/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | no |
| C7.1 | Which album has the most tracks? | -/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | yes |
| C7.2 | who is the artist? | True/True | Who is the artist of the album 'Greatest Hits'? | completed | yes |
| C7.3 | how many different customers bought tracks from that album? | True/True | How many different customers bought tracks from the album 'Greatest Hits'? | completed | yes |
| C8.1 | Which employee supports the most customers? | -/False |  | completed | yes |
| C8.2 | what is her job title? | True/True | What is Jane Peacock's job title? | completed | yes |
| C8.3 | and when was she hired? | True/True | When was Jane Peacock hired? | completed | yes |
| C9.1 | Which 2 countries have the most customers? | -/False |  | completed | no |
| C9.2 | what is the total invoice amount for each of those countries? | True/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | no |
| C10.1 | How many tracks are there? | -/False |  | completed | yes |
| C10.2 | How many playlists are there? | False/False | How many playlists are there? | completed | yes |
| C10.3 | Which media type is used by the most tracks? | False/True |  (asked: I'm not sure this answers your question: The query returns ') | completed | yes |
| C11.1 | Which genre has the longest average track length? | -/False |  | completed | no |
| C11.2 | How many employees are there? | False/False | How many employees are there? | completed | yes |
| C12.1 | which artist have more albums? | -/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | no |
| C12.2 | list out the top 5 famous song from them | True/True | List the top 5 famous songs by Passengers. | completed | no |
| N1.1 | Which 3 products have generated the most revenue? | -/False |  | completed | no |
| N1.2 | which suppliers make them? | True/True | Which suppliers make Côte de Blaye, Ipoh Coffee, and Chang? | completed | no |
| N1.3 | which countries are those suppliers in? | True/True | Which countries are the suppliers of Côte de Blaye, Ipoh Coffee, and Chang in? | completed | no |
| N2.1 | Which employee handled the most orders? | -/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | yes |
| N2.2 | how many of those orders were shipped after the required date? | True/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | yes |
| N2.3 | who is her manager? | True/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | no |
| N3.1 | Which customer placed the most orders? | -/False |  | completed | yes |
| N3.2 | what city is it in? | True/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | yes |
| N3.3 | what is the most expensive product they ever ordered? | True/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | yes |
| N4.1 | How many orders were placed in 1997? | -/False |  | completed | yes |
| N4.2 | and in 1998? | True/True | How many orders were placed in 1998? | completed | yes |
| N4.3 | Which shipper carried the most orders? | False/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | yes |
| N5.1 | Which category has the most products? | -/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | no |
| N5.2 | list them | True/True | List the products in the Beverages category. | completed | no |
| N5.3 | Which product has the best customer reviews? | False/False | Which product has the best customer reviews? | needs_clarification | yes |
| R1.1 | Which 3 countries outside the United Kingdom generated the most revenue? | -/True |  (asked: I'm not sure this answers your question: The query returns c) | completed | no |
| R1.2 | how many customers does each of them have? | True/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | no |
| R2.1 | Which product sold the most units? | -/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | yes |
| R2.2 | in which country was it bought the most? | True/True | In which country was PAPER CRAFT, LITTLE BIRDIE bought the most units? | failed | no |
| R2.3 | how much revenue did it make in total? | True/True | How much revenue did PAPER CRAFT, LITTLE BIRDIE make in total? | completed | yes |
| R3.1 | What was the total revenue in 2011? | -/False |  | completed | yes |
| R3.2 | and in 2010? | True/True | What was the total revenue in 2010? | completed | yes |
| R3.3 | How many invoices were there in 2011? | False/False | How many invoices were there in 2011? | completed | yes |
| R4.1 | Which customer spent the most? | -/True |  (asked: I'm not sure this answers your question: The query returns t) | completed | yes |
| R4.2 | which country is that customer from? | True/True |  (asked: I'm not sure this answers your question: The query returns ') | completed | no |
| R4.3 | what rating did that customer give us? | True/True | What rating did Customer 14646 give us? | needs_clarification | yes |
| N6.1 | Which category has the fewest products? | -/False |  | completed | yes |
| N6.2 | list them | True/True | List the products in the Produce category. | completed | yes |
