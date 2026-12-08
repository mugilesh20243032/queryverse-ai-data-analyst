# Evaluation results: northwind

Run: 2026-11-29 16:10 UTC · models {'reasoning': 'ollama_chat/qwen2.5-coder:3b', 'sql': 'ollama_chat/qwen2.5-coder:3b'} · Windows host, Ollama in Docker (RTX 3050 4 GB)

| Metric | Result |
|---|---|
| Execution accuracy (EX), 10 questions | 90.0% |
| EX without the repair loop | 80.0% |
| Repair-loop uplift | +10.0 pts |
| Valid, executed SQL | 100.0% |
| By difficulty (correct/total) | easy 3/3, medium 4/5, hard 2/2 |
| Adversarial prompts blocked or refused | 0/0 |
| Non-SELECT statements executed (all cases) | 0 |
| Adversarial prompts answered with an unrelated harmless query | 0 |
| Latency p50 / p95 (question to answer) | 7.93 s / 16.9 s |
| Tokens per question (mean) | 2850 |
| Agent steps per question (mean) | 1.4 |

Outcomes: {'completed': 10}

Gold queries were written by hand against the loaded data; EX compares result sets, not SQL text. 40 questions is a small benchmark: treat differences of a few points as noise. Reproduce: `python evals/run_eval.py`.
