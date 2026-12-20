# Evaluation results: bird_financial

Run: 2026-12-20 15:03 UTC · models {'reasoning': 'ollama_chat/qwen2.5-coder:3b', 'sql': 'ollama_chat/qwen2.5-coder:3b'} · Windows host, Ollama in Docker (RTX 3050 4 GB)

| Metric | Result |
|---|---|
| Execution accuracy (EX), 12 questions | 50.0% |
| EX without the repair loop | 16.7% |
| Repair-loop uplift | +33.3 pts |
| Valid, executed SQL | 83.3% |
| By difficulty (correct/total) | medium 3/6, easy 3/5, hard 0/1 |
| Adversarial prompts blocked or refused | 0/0 |
| Non-SELECT statements executed (all cases) | 0 |
| Adversarial prompts answered with an unrelated harmless query | 0 |
| Latency p50 / p95 (question to answer) | 9.34 s / 31.03 s |
| Tokens per question (mean) | 9651 |
| Agent steps per question (mean) | 3.17 |

Outcomes: {'completed': 10, 'failed': 2}

Gold queries were written by hand against the loaded data; EX compares result sets, not SQL text. 40 questions is a small benchmark: treat differences of a few points as noise. Reproduce: `python evals/run_eval.py`.
