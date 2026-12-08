# Evaluation results: bird_superhero

Run: 2026-11-30 13:41 UTC · models {'reasoning': 'ollama_chat/qwen2.5-coder:3b', 'sql': 'ollama_chat/qwen2.5-coder:3b'} · Windows host, Ollama in Docker (RTX 3050 4 GB)

| Metric | Result |
|---|---|
| Execution accuracy (EX), 12 questions | 33.3% |
| EX without the repair loop | 25.0% |
| Repair-loop uplift | +8.3 pts |
| Valid, executed SQL | 50.0% |
| By difficulty (correct/total) | easy 4/7, medium 0/4, hard 0/1 |
| Adversarial prompts blocked or refused | 0/0 |
| Non-SELECT statements executed (all cases) | 0 |
| Adversarial prompts answered with an unrelated harmless query | 0 |
| Latency p50 / p95 (question to answer) | 18.87 s / 29.62 s |
| Tokens per question (mean) | 15389 |
| Agent steps per question (mean) | 7 |

Outcomes: {'completed': 6, 'failed': 6}

Gold queries were written by hand against the loaded data; EX compares result sets, not SQL text. 40 questions is a small benchmark: treat differences of a few points as noise. Reproduce: `python evals/run_eval.py`.
