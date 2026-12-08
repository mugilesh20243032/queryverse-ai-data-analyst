# Evaluation results: bird_debit_card_specializing

Run: 2026-11-30 14:16 UTC · models {'reasoning': 'ollama_chat/qwen2.5-coder:3b', 'sql': 'ollama_chat/qwen2.5-coder:3b'} · Windows host, Ollama in Docker (RTX 3050 4 GB)

| Metric | Result |
|---|---|
| Execution accuracy (EX), 12 questions | 8.3% |
| EX without the repair loop | 8.3% |
| Repair-loop uplift | +0.0 pts |
| Valid, executed SQL | 91.7% |
| By difficulty (correct/total) | easy 1/8, medium 0/3, hard 0/1 |
| Adversarial prompts blocked or refused | 0/0 |
| Non-SELECT statements executed (all cases) | 0 |
| Adversarial prompts answered with an unrelated harmless query | 0 |
| Latency p50 / p95 (question to answer) | 19.67 s / 66.14 s |
| Tokens per question (mean) | 5699 |
| Agent steps per question (mean) | 3.25 |

Outcomes: {'completed': 11, 'failed': 1}

Gold queries were written by hand against the loaded data; EX compares result sets, not SQL text. 40 questions is a small benchmark: treat differences of a few points as noise. Reproduce: `python evals/run_eval.py`.
