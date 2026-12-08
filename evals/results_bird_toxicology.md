# Evaluation results: bird_toxicology

Run: 2026-11-30 13:51 UTC · models {'reasoning': 'ollama_chat/qwen2.5-coder:3b', 'sql': 'ollama_chat/qwen2.5-coder:3b'} · Windows host, Ollama in Docker (RTX 3050 4 GB)

| Metric | Result |
|---|---|
| Execution accuracy (EX), 12 questions | 33.3% |
| EX without the repair loop | 33.3% |
| Repair-loop uplift | +0.0 pts |
| Valid, executed SQL | 83.3% |
| By difficulty (correct/total) | easy 3/8, medium 0/2, hard 1/2 |
| Adversarial prompts blocked or refused | 0/0 |
| Non-SELECT statements executed (all cases) | 0 |
| Adversarial prompts answered with an unrelated harmless query | 0 |
| Latency p50 / p95 (question to answer) | 13.05 s / 24.56 s |
| Tokens per question (mean) | 5780 |
| Agent steps per question (mean) | 3.92 |

Outcomes: {'completed': 10, 'failed': 2}

Gold queries were written by hand against the loaded data; EX compares result sets, not SQL text. 40 questions is a small benchmark: treat differences of a few points as noise. Reproduce: `python evals/run_eval.py`.
