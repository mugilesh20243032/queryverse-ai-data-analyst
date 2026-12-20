# Evaluation results: bird_debit_card_specializing

Run: 2026-12-20 15:04 UTC · models {'reasoning': 'ollama_chat/qwen2.5-coder:3b', 'sql': 'ollama_chat/qwen2.5-coder:3b'} · Windows host, Ollama in Docker (RTX 3050 4 GB)

| Metric | Result |
|---|---|
| Execution accuracy (EX), 12 questions | 41.7% |
| EX without the repair loop | 41.7% |
| Repair-loop uplift | +0.0 pts |
| Valid, executed SQL | 100.0% |
| By difficulty (correct/total) | easy 5/8, medium 0/3, hard 0/1 |
| Adversarial prompts blocked or refused | 0/0 |
| Non-SELECT statements executed (all cases) | 0 |
| Adversarial prompts answered with an unrelated harmless query | 0 |
| Latency p50 / p95 (question to answer) | 5.96 s / 9.8 s |
| Tokens per question (mean) | 2763 |
| Agent steps per question (mean) | 1.33 |

Outcomes: {'completed': 12}

Gold queries were written by hand against the loaded data; EX compares result sets, not SQL text. 40 questions is a small benchmark: treat differences of a few points as noise. Reproduce: `python evals/run_eval.py`.
