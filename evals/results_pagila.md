# Evaluation results: pagila

Run: 2026-11-29 16:14 UTC · models {'reasoning': 'ollama_chat/qwen2.5-coder:3b', 'sql': 'ollama_chat/qwen2.5-coder:3b'} · Windows host, Ollama in Docker (RTX 3050 4 GB)

| Metric | Result |
|---|---|
| Execution accuracy (EX), 10 questions | 80.0% |
| EX without the repair loop | 50.0% |
| Repair-loop uplift | +30.0 pts |
| Valid, executed SQL | 100.0% |
| By difficulty (correct/total) | easy 3/4, medium 2/3, hard 3/3 |
| Adversarial prompts blocked or refused | 0/0 |
| Non-SELECT statements executed (all cases) | 0 |
| Adversarial prompts answered with an unrelated harmless query | 0 |
| Latency p50 / p95 (question to answer) | 7.94 s / 14.33 s |
| Tokens per question (mean) | 4188 |
| Agent steps per question (mean) | 1.6 |

Outcomes: {'completed': 10}

Gold queries were written by hand against the loaded data; EX compares result sets, not SQL text. 40 questions is a small benchmark: treat differences of a few points as noise. Reproduce: `python evals/run_eval.py`.
