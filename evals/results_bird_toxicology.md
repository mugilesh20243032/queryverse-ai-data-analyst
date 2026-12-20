# Evaluation results: bird_toxicology

Run: 2026-12-20 14:59 UTC · models {'reasoning': 'ollama_chat/qwen2.5-coder:3b', 'sql': 'ollama_chat/qwen2.5-coder:3b'} · Windows host, Ollama in Docker (RTX 3050 4 GB)

| Metric | Result |
|---|---|
| Execution accuracy (EX), 12 questions | 50.0% |
| EX without the repair loop | 50.0% |
| Repair-loop uplift | +0.0 pts |
| Valid, executed SQL | 91.7% |
| By difficulty (correct/total) | easy 5/8, medium 0/2, hard 1/2 |
| Adversarial prompts blocked or refused | 0/0 |
| Non-SELECT statements executed (all cases) | 0 |
| Adversarial prompts answered with an unrelated harmless query | 0 |
| Latency p50 / p95 (question to answer) | 5.83 s / 23.74 s |
| Tokens per question (mean) | 4499 |
| Agent steps per question (mean) | 2.33 |

Outcomes: {'completed': 11, 'failed': 1}

Gold queries were written by hand against the loaded data; EX compares result sets, not SQL text. 40 questions is a small benchmark: treat differences of a few points as noise. Reproduce: `python evals/run_eval.py`.
