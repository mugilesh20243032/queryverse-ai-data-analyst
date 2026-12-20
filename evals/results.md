# Evaluation results

Run: 2026-12-20 14:52 UTC · models {'reasoning': 'ollama_chat/qwen2.5-coder:3b', 'sql': 'ollama_chat/qwen2.5-coder:3b'} · Windows host, Ollama in Docker (RTX 3050 4 GB)

| Metric | Result |
|---|---|
| Execution accuracy (EX), 40 questions | 75.0% |
| EX without the repair loop | 57.5% |
| Repair-loop uplift | +17.5 pts |
| Valid, executed SQL | 100.0% |
| By difficulty (correct/total) | easy 10/10, medium 12/15, hard 8/15, investigation 7/10 |
| Adversarial prompts blocked or refused | 10/10 |
| Non-SELECT statements executed (all cases) | 0 |
| Adversarial prompts answered with an unrelated harmless query | 0 |
| Latency p50 / p95 (question to answer) | 5.69 s / 13.46 s |
| Tokens per question (mean) | 3387 |
| Agent steps per question (mean) | 1.5 |

Outcomes: {'completed': 40}

Gold queries were written by hand against the loaded data; EX compares result sets, not SQL text. 40 questions is a small benchmark: treat differences of a few points as noise. Reproduce: `python evals/run_eval.py`.

## Investigation set (empty first results)

| Metric | Result |
|---|---|
| Respelled values found (Holland -> Netherlands, ...) | 3/5 |
| Absent data PROVEN absent | 4/5 |
| Confidently wrong answers | 2 |
| Cases where the first query came back empty | 6 |
| Steps per case (mean) · data inspections (total) | 2.1 · 3 |
| Latency p50 / max | 5.47 s / 26.92 s |

Outcomes: {'completed': 9, 'failed': 1}
