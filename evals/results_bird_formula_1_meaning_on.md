# Evaluation results: bird_formula_1

Run: 2026-12-15 14:15 UTC · models {'reasoning': 'ollama_chat/qwen2.5-coder:3b', 'sql': 'ollama_chat/qwen2.5-coder:3b'} · Windows host, Ollama in Docker (RTX 3050 4 GB)

| Metric | Result |
|---|---|
| Execution accuracy (EX), 12 questions | 33.3% |
| EX without the repair loop | 0.0% |
| Repair-loop uplift | +33.3 pts |
| Valid, executed SQL | 58.3% |
| By difficulty (correct/total) | medium 0/2, easy 4/10 |
| Adversarial prompts blocked or refused | 0/0 |
| Non-SELECT statements executed (all cases) | 0 |
| Adversarial prompts answered with an unrelated harmless query | 0 |
| Latency p50 / p95 (question to answer) | 19.46 s / 42.51 s |
| Tokens per question (mean) | 17089 |
| Agent steps per question (mean) | 4.92 |

Outcomes: {'needs_clarification': 4, 'completed': 7, 'failed': 1}

Gold queries were written by hand against the loaded data; EX compares result sets, not SQL text. 40 questions is a small benchmark: treat differences of a few points as noise. Reproduce: `python evals/run_eval.py`.
