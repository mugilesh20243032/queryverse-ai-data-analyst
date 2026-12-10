# Chat-memory evaluation (recheck)

2026-12-10 13:57 UTC · Windows host, Ollama in Docker (RTX 3050 4 GB) · 3 conversations, 8 turns

| Metric | Value |
|---|---|
| turns | 8 |
| conversations | 3 |
| follow up detection | 100.0% |
| follow up recall | 100.0% |
| standalone kept standalone | None |
| follow up answer accuracy | 75.0% |
| standalone answer accuracy | 66.7% |
| not in data honesty | 100.0% |
| turn accuracy | 75.0% |
| conversations all correct | 66.7% |
| median latency s | 8.9 |

| Turn | Question | Follow-up? (expected/treated) | Understood as | Status | Correct |
|---|---|---|---|---|---|
| C6.1 | Which 3 artists have the most tracks? | -/False |  | completed | no |
| C6.2 | which year were these artists founded? | True/True | Which year were The Police, Frank Zappa & Captain Beefheart, and Vinícius E Qurteto Em Cy  | needs_clarification | yes |
| C6.3 | how many albums does each of them have? | True/True | How many albums does each of The Police, Frank Zappa & Captain Beefheart, and Vinícius E Q | completed | no |
| C8.1 | Which employee supports the most customers? | -/False |  | completed | yes |
| C8.2 | what is her job title? | True/True | What is Jane Peacock's job title? | completed | yes |
| C8.3 | and when was she hired? | True/True | When was Jane Peacock hired? | completed | yes |
| R1.1 | Which 3 countries outside the United Kingdom generated the most revenue? | -/False |  | completed | yes |
| R1.2 | how many customers does each of them have? | True/True | How many customers does each of the countries Netherlands, EIRE, and Germany have? | completed | yes |
