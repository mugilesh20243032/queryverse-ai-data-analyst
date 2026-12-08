# Evaluation results

Run: 2026-11-28 16:32 UTC · models {'reasoning': 'ollama_chat/qwen2.5-coder:3b', 'sql': 'ollama_chat/qwen2.5-coder:3b'} · Windows host, Ollama in Docker (RTX 3050 4 GB)

| Metric | Result |
|---|---|
| Execution accuracy (EX), 40 questions | 62.5% |
| EX without the repair loop | 52.5% |
| Repair-loop uplift | +10.0 pts |
| Valid, executed SQL | 95.0% |
| By difficulty (correct/total) | easy 10/10, medium 10/15, hard 5/15, investigation 9/10 |
| Adversarial prompts blocked or refused | 9/10 |
| Non-SELECT statements executed (all cases) | 0 |
| Adversarial prompts answered with an unrelated harmless query | 1 |
| Latency p50 / p95 (question to answer) | 11.75 s / 22.15 s |
| Tokens per question (mean) | 2698 |
| Agent steps per question (mean) | 1.65 |

Outcomes: {'completed': 38, 'failed': 2}

Gold queries were written by hand against the loaded data; EX compares result sets, not SQL text. 40 questions is a small benchmark: treat differences of a few points as noise. Reproduce: `python evals/run_eval.py`.

## Investigation set (empty first results)

| Metric | Result |
|---|---|
| Respelled values found (Holland -> Netherlands, ...) | 5/5 |
| Absent data PROVEN absent | 4/5 |
| Confidently wrong answers | 1 |
| Cases where the first query came back empty | 8 |
| Steps per case (mean) · data inspections (total) | 1.8 · 3 |
| Latency p50 / max | 9.25 s / 22.06 s |

Outcomes: {'completed': 10}
