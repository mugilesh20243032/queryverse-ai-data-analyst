# Chat-memory evaluation (f1_championships_run)

2026-12-20 14:31 UTC · Windows host, Ollama in Docker (RTX 3050 4 GB) · 4 conversations, 12 turns

| Metric | Value |
|---|---|
| turns | 12 |
| conversations | 4 |
| follow up detection | 100.0% |
| follow up recall | 100.0% |
| standalone kept standalone | 100.0% |
| follow up answer accuracy | 80.0% |
| standalone answer accuracy | 100.0% |
| not in data honesty | None |
| turn accuracy | 91.7% |
| conversations all correct | 75.0% |
| asked on clear turns | 0.0% |
| asked on ambiguous turns | None |
| median latency s | 7.2 |

| Turn | Question | Follow-up? (expected/treated) | Understood as | Status | Correct |
|---|---|---|---|---|---|
| W1.1 | until which year the data is available? | -/False |  | completed | yes |
| W1.2 | alright so how many drivers won the championship so far? | False/False | alright so how many drivers won the championship so far? | completed | yes |
| W1.3 | list out their names then | True/True | List the names of all drivers who have won the championship. | completed | yes |
| W1.4 | among these list give only top 10 drivers with their championship | True/True | List the names of the top 10 drivers who have won the championship. | completed | no |
| W1.5 | i meant along with the count of championship | True/True | List the names of the top 10 drivers who have won the championship along with the count of | completed | yes |
| W1.6 | hey you misunderstood my query i asked based on the championship win not based on grandprix win | True/True | Which drivers have won the most championships? | completed | yes |
| W2.1 | Who won the championship in 2010? | -/False |  | completed | yes |
| W2.2 | and in 1976? | True/True | Who won the championship in 1976? | completed | yes |
| W3.1 | Which constructor has won the most championships? | -/False |  | completed | yes |
| W3.2 | How many titles did Lewis Hamilton win? | False/False | How many titles did Lewis Hamilton win? | completed | yes |
| W4.1 | Which driver has won the most races? | -/False |  | completed | yes |
| W4.2 | How many grand prix wins does Ayrton Senna have? | False/False | How many grand prix wins does Ayrton Senna have? | completed | yes |
