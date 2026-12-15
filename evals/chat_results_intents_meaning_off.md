# Chat-memory evaluation (intents_meaning_off)

2026-12-15 14:42 UTC · Windows host, Ollama in Docker (RTX 3050 4 GB) · 12 conversations, 20 turns

| Metric | Value |
|---|---|
| turns | 20 |
| conversations | 12 |
| follow up detection | 100.0% |
| follow up recall | 100.0% |
| standalone kept standalone | 100.0% |
| follow up answer accuracy | None |
| standalone answer accuracy | 87.5% |
| not in data honesty | None |
| turn accuracy | 95.0% |
| conversations all correct | 91.7% |
| vague correct | 100.0% |
| why correct | 100.0% |
| why or nid correct | 100.0% |
| why or vague correct | 100.0% |
| asked on clear turns | 5.0% |
| asked on ambiguous turns | None |
| median latency s | 6.7 |

| Turn | Question | Follow-up? (expected/treated) | Understood as | Status | Correct |
|---|---|---|---|---|---|
| Q1.1 | Which 10 products generated the most revenue? | -/False |  | completed | yes |
| Q1.2 | why the top 3 products generated most revenue? what is the reason? | True/True |  (asked: Do you mean this as a new question, or only for the answer t) | completed | yes |
| Q1.3 | can i know how it generates the most revenue? | True/True | What are the reasons for the top 3 products generating the most revenue? | completed | yes |
| Q1.4 | Which products were cancelled most often? | False/False | Which products were cancelled most often? | completed | yes |
| Q1.5 | what is the cancellation reason? | True/True | What are the cancellation reasons for the top three products that were cancelled most ofte | needs_clarification | yes |
| Q2.1 | Which country outside the UK brings in the most revenue? | -/False |  | completed | no |
| Q2.2 | why is its revenue so high? | True/True | Why is the revenue of the United Kingdom so high? | completed | yes |
| Q3.1 | Which genre sells the most tracks? | -/False |  | completed | yes |
| Q3.2 | why do people prefer it? | True/True | Why do people prefer Rock music? | needs_clarification | yes |
| Q4.1 | Which employee handled the most orders? | -/False |  | completed | yes |
| Q4.2 | why is she the top performer? | True/True | Why is Margaret Peacock the top performer? | completed | yes |
| Q5.1 | show me the data | -/False |  | needs_clarification | yes |
| Q6.1 | how are we doing? | -/False |  | needs_clarification | yes |
| Q7.1 | what's the best one? | -/False |  | needs_clarification | yes |
| Q8.1 | Why do customers return products? | -/False |  | needs_clarification | yes |
| Q9.1 | What is the reason orders were shipped late? | -/False |  | needs_clarification | yes |
| Q10.1 | Show me the best selling products | -/False |  | completed | yes |
| Q11.1 | How many tracks does each media type have? | -/False |  | completed | yes |
| Q12.1 | What was the total revenue in 2011? | -/False |  | completed | yes |
| Q12.2 | why did it grow? | True/True | Why did the total revenue in 2011 grow? | completed | yes |
