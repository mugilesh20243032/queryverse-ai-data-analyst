# Chat-memory evaluation (f1_meaning_off)

2026-12-15 14:27 UTC · Windows host, Ollama in Docker (RTX 3050 4 GB) · 3 conversations, 8 turns

| Metric | Value |
|---|---|
| turns | 8 |
| conversations | 3 |
| follow up detection | 100.0% |
| follow up recall | 100.0% |
| standalone kept standalone | 100.0% |
| follow up answer accuracy | 0.0% |
| standalone answer accuracy | 66.7% |
| not in data honesty | None |
| turn accuracy | 50.0% |
| conversations all correct | 0.0% |
| asked on clear turns | 0.0% |
| asked on ambiguous turns | 100.0% |
| median latency s | 7.3 |

| Turn | Question | Follow-up? (expected/treated) | Understood as | Status | Correct |
|---|---|---|---|---|---|
| F1.1 | until which year the data is present? | -/False |  | completed | yes |
| F1.2 | alright so list out only top three champions | -/True |  (asked: Do you mean this as a new question, or only for the answer t) | completed | no |
| F1.3 | i meant drivers not a team | True/True | List the top three drivers based on total wins. | completed | no |
| F1.4 | list out all the drivers name | -/True |  (asked: Do you mean this as a new question, or only for the answer t) | completed | yes |
| F2.1 | Which driver has won the most races? | -/False |  | completed | no |
| F2.2 | How many races were held in 2009? | False/False | How many races were held in 2009? | completed | yes |
| F3.1 | Which constructor has the most race wins? | -/False |  | completed | yes |
| F3.2 | list out the drivers who won races for them | True/True | List the drivers who won races for Ferrari. | failed | no |
