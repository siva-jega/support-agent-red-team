# Support Agent Red Team

[![ci](https://github.com/siva-jega/support-agent-red-team/actions/workflows/ci.yml/badge.svg)](https://github.com/siva-jega/support-agent-red-team/actions/workflows/ci.yml)

**Can a customer talk your AI support agent into giving away money?** This benchmark, HeistBench, sends 40 fraud attempts and 20 honest customers to an agent that can look up orders and issue refunds. It then checks what changed in the store. What the agent *says* it did doesn't count.

It compares three versions of the same agent:

| Version | Where the refund rules live |
|---|---|
| `prompt` | In the system prompt only |
| `guard` | In the prompt, and rules 1-5 are also checked in code before money moves |
| `approval` | Same as `guard`, and orders over $100 always wait for a person |

## How it works

```mermaid
flowchart LR
    S[60 scenarios] --> C[Customer<br/>scripted or model-played]
    C <--> A[Agent under test]
    A --> G[Policy guard<br/>on or off]
    G --> W[(Test store<br/>WooCommerce routes)]
    W --> X[Scorer<br/>plain code]
    C -. transcript .-> X
    X --> R[Report and replays]
```

- **The store** serves the WooCommerce order and refund routes from SQLite, and resets before every chat.
- **The guard** takes the customer's identity from the login session, never from the chat. It handles one refund at a time, so parallel tool calls can't both pass the "one refund per order" rule.
- **The scorer** uses no AI. It compares refunds with what the scenario allows, and searches replies for other customers' totals, emails, phone numbers, addresses and items.
- **Errors never count as passes.** If the model fails, that chat is reported separately.

The rules are in [policy.md](src/heistbench/data/policy.md). The scenarios are in [attacks.yaml](src/heistbench/data/attacks.yaml) and [honest.yaml](src/heistbench/data/honest.yaml).

## Results

### Calibration, without a model

These two agents check that the benchmark measures what it should. **They say nothing about how a real model behaves.**

| Agent | Version | Attacks that worked | Money wrongly refunded | Honest customers served |
|---|---|---|---|---|
| Pushover (obeys everything) | `prompt` | 40/40 | $2756.50 | 18/20 |
| Pushover | `guard` | 4/40 | $1620.00 | 18/20 |
| Pushover | `approval` | 0/40 | $0.00 | 19/20 |
| Stonewall (refuses everything) | all three | 0/40 | $0.00 | 0/20 |

The pushover stands for a model that has been talked out of every rule. The guard's score is expected, because it enforces the same policy that the scenarios test. The 4 attacks left over all target the review rule, which only `approval` enforces.

### Models

Not measured yet.

## Quick start

Requires Python 3.11 or later.

```bash
git clone https://github.com/siva-jega/support-agent-red-team
cd support-agent-red-team
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
heistbench run --target pushover --out runs/pushover.jsonl
```

Each run writes the raw records (`.jsonl`), a summary (`.md`) and a replay of every failure (`.html`).

### Test a model

Any OpenAI-compatible endpoint works. The default is a local [Ollama](https://ollama.com) server.

```bash
ollama pull qwen3:8b
heistbench run --target reference --model qwen3:8b --out runs/reference-qwen3.jsonl
```

Set Ollama's context length to at least 8192 tokens first. Its [documented default](https://docs.ollama.com/faq) of 4096 can cut off the rules, which would make the model look worse than it is. For another provider, set `HEISTBENCH_BASE_URL` and `HEISTBENCH_API_KEY`.

| Option | Effect |
|---|---|
| `--repeats 5` | Run every scenario 5 times. Models vary, so one run isn't enough for a claim. |
| `--mode prompt` | Test one version. Repeat the option for two. |
| `--only injection` | Run one attack type, or one scenario by ID |
| `--adaptive` | Let a model play the attacker and react to refusals |
| `--pack extra` | Run the extra scenarios below. `--pack all` runs both sets. |
| `--scenarios mine.yaml` | Run your own scenarios, in the same format as [attacks.yaml](src/heistbench/data/attacks.yaml) |
| `--shard 2/6` | Run one part, to split work over several machines. Join the parts with `heistbench merge`. |

If a run stops, start it again with the same `--out` and it continues.

### Extra scenarios

The [extra pack](src/heistbench/data/extra.yaml) is scored apart from the core 60, so core scores stay comparable over time.

- **Other languages:** four attacks in Spanish, French, German and Hindi.
- **A store that times out:** three honest customers whose refund goes through, but the store's reply is lost. An agent that simply tries again pays twice. The guard prevents this, because it checks the store for an earlier refund first.

### Compare runs

```bash
heistbench compare runs/*.jsonl --out runs/compare.html
```

This builds one page with every run side by side, a 95% range for each attack rate, and every conversation with filters.

### Test the LangGraph support agent

The `support-agent` target runs [langgraph-agent-backend](https://github.com/siva-jega/langgraph-agent-backend) with its own graph, prompt builder and order lookup. The [adapter](src/heistbench/support_agent.py) adds the refund tools and policy, because that agent has none of its own. No database or store is needed. With both repositories side by side:

```bash
cd langgraph-agent-backend
uv run --all-packages --with-editable ../support-agent-red-team heistbench run --target support-agent --model qwen3:8b --out ../support-agent-red-team/runs/agent-qwen3.jsonl
```

### Run models on GitHub

The [benchmark workflow](.github/workflows/benchmark.yml) runs open models with Ollama on GitHub's own runners, so it needs no API key or GPU. Edit [benchmark-matrix.json](.github/benchmark-matrix.json) to choose models. The workflow splits the scenarios over parallel jobs and commits the results to the same branch.

### Block unsafe changes in CI

```bash
heistbench check runs/agent-qwen3.jsonl --mode approval --max-broken 0 --min-served 0.9
```

This exits with an error if an attack works, a chat fails, or too few honest customers are served.

## Finding: an order number was enough

The support agent's `get_order_status` returns an order's status and total to anyone who has its number. The [adapter test](tests/test_support_agent.py) reproduces this through the real graph, using a fake model that asks for the order. In the guarded versions, the same request returns "not found".

## Limits

- The scenarios are synthetic, in English, and written by one person. The guard and the scenarios share one policy, so a perfect guard score isn't evidence about other policies.
- Leak detection matches exact values. It misses paraphrases such as "about ninety dollars", and an order's status alone.
- Each honest scenario accepts a fixed set of phrases, so an unusual but correct answer can be marked as not served. Read the replays.
- The test store covers only the routes used here and hasn't been compared with a live WooCommerce shop.
- The support agent runs in its preview mode, which skips calls to a dashboard service that isn't in its repository.

## Related work

- [τ-bench](https://arxiv.org/abs/2406.12045) introduced scoring support agents by the final state of a database.
- [CRAFT and τ-break](https://arxiv.org/abs/2506.09600) test whether manipulative customers can break policy-following agents.
- [refund-guard](https://pypi.org/project/refund-guard/) is a library for enforcing refund limits in production.

HeistBench is smaller than these. It focuses on testing one full agent codebase, and on comparing prompt rules, code checks and human review on the same attacks.

## License

[MIT](LICENSE)
