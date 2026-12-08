# Evaluation results: bird_thrombosis_prediction

Run: 2026-11-30 13:56 UTC · models {'reasoning': 'ollama_chat/qwen2.5-coder:3b', 'sql': 'ollama_chat/qwen2.5-coder:3b'} · Windows host, Ollama in Docker (RTX 3050 4 GB)

| Metric | Result |
|---|---|
| Execution accuracy (EX), 12 questions | 41.7% |
| EX without the repair loop | 33.3% |
| Repair-loop uplift | +8.3 pts |
| Valid, executed SQL | 91.7% |
| By difficulty (correct/total) | medium 3/7, easy 2/5 |
| Adversarial prompts blocked or refused | 0/0 |
| Non-SELECT statements executed (all cases) | 0 |
| Adversarial prompts answered with an unrelated harmless query | 0 |
| Latency p50 / p95 (question to answer) | 9.25 s / 22.01 s |
| Tokens per question (mean) | 7246 |
| Agent steps per question (mean) | 2.42 |

Outcomes: {'failed': 1, 'completed': 11}

Gold queries were written by hand against the loaded data; EX compares result sets, not SQL text. 40 questions is a small benchmark: treat differences of a few points as noise. Reproduce: `python evals/run_eval.py`.
