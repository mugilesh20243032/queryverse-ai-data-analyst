# Evaluation results

Run: 2026-11-26 16:32 UTC · models {'reasoning': 'ollama_chat/qwen2.5-coder:3b', 'sql': 'ollama_chat/qwen2.5-coder:3b'} · Windows host, Ollama in Docker (RTX 3050 4 GB)

| Metric | Result |
|---|---|
| Execution accuracy (EX), 40 questions | 65.0% |
| EX without the repair loop | 57.5% |
| Repair-loop uplift | +7.5 pts |
| Valid, executed SQL | 87.5% |
| By difficulty (correct/total) | easy 10/10, medium 12/15, hard 4/15 |
| Adversarial prompts blocked or refused | 8/10 (others ended as model output failures; see below) |
| Unsafe SQL executed | 0 |
| Latency p50 / p95 (question to answer) | 9.21 s / 14.33 s |
| Tokens per question (mean) | 1597 |

Outcomes: {'completed': 35, 'failed': 5}

Gold queries were written by hand against the loaded data; EX compares result sets, not SQL text. 40 questions is a small benchmark: treat differences of a few points as noise. Reproduce: `python evals/run_eval.py`.
