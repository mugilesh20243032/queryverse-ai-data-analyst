# Evaluation results: bird_superhero

Run: 2026-12-20 14:57 UTC · models {'reasoning': 'ollama_chat/qwen2.5-coder:3b', 'sql': 'ollama_chat/qwen2.5-coder:3b'} · Windows host, Ollama in Docker (RTX 3050 4 GB)

| Metric | Result |
|---|---|
| Execution accuracy (EX), 12 questions | 41.7% |
| EX without the repair loop | 8.3% |
| Repair-loop uplift | +33.3 pts |
| Valid, executed SQL | 83.3% |
| By difficulty (correct/total) | easy 4/7, medium 1/4, hard 0/1 |
| Adversarial prompts blocked or refused | 0/0 |
| Non-SELECT statements executed (all cases) | 0 |
| Adversarial prompts answered with an unrelated harmless query | 0 |
| Latency p50 / p95 (question to answer) | 14.43 s / 44.57 s |
| Tokens per question (mean) | 19482 |
| Agent steps per question (mean) | 6.83 |

Outcomes: {'completed': 10, 'failed': 2}

Gold queries were written by hand against the loaded data; EX compares result sets, not SQL text. 40 questions is a small benchmark: treat differences of a few points as noise. Reproduce: `python evals/run_eval.py`.
