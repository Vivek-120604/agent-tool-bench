# Agent Tool Selection Benchmark

A small, reproducible evaluation of one decision agents make: choosing a tool, or abstaining when no suitable tool is available. Built as an independent portfolio project inspired by the evaluation problems described in [Openbenchmarks' public role](https://www.ycombinator.com/companies/openbenchmarks/jobs/ZCHAmPD-founding-engineer-ai-backend-remote-india). It is not affiliated with Openbenchmarks and does not use its datasets or results.

**[Try the live demo](https://agent-tool-bench.vercel.app/)**

## Why this matters

Choosing an inappropriate tool can leak a request to the wrong source, waste a call or lead to an unsupported answer. This prototype isolates tool selection before adding harder end-to-end agent behavior.

## Run locally

Requires Python 3.9+ and no third-party packages. From this directory:

```bash
python3 -m unittest discover -s tests -v
python3 benchmark.py --selector lexical --out results/lexical.json
python3 benchmark.py --selector rules --out results/rules.json
```

The optional static browser interface is in `index.html`. Serve this directory over HTTP (for example, `python3 -m http.server 8000`) and visit `http://localhost:8000`; it loads the same cases and runs equivalent selectors locally. The browser demo does not call a model or external API.

Each run emits an overall score, scores per category, error count, individual failures, per-case elapsed time, and a SHA-256 hash of the exact dataset bytes. Generated reports are ignored by Git. Latencies include local Python overhead and are not representative of API or production latency.

### Optional: test a model

The model adapter makes one chat-completions request per case to an OpenAI-compatible endpoint. It asks for one tool call but **does not execute tools**. Requests cost money according to the provider and transmit all case prompts to the configured endpoint. Only use an endpoint you trust; do not include private data or credentials in the dataset. Default endpoint is OpenAI's chat completions URL.

```bash
export BENCH_API_KEY='your-key'
python3 benchmark.py --selector model --model YOUR_MODEL --out results/model.json
```

To use a compatible service, supply `--endpoint https://your-provider.example/v1/chat/completions`. The selected model must support the required tool-calling format and temperature setting. Model mode has not been verified against a live provider in this project. Errors are recorded as failures and cause a nonzero exit code; a failed request is never silently dropped. Keys are read from the environment and never written to reports.

## Dataset and scoring

`data/cases.jsonl` contains 28 hand-written synthetic requests: six public-web, six internal-document, six account-lookup, six abstention and four conflicting-cue cases. Each has one intended tool label. Account identifiers are fictional. Accuracy is exact match between selected and expected tool, with failures and error types visible per case. The `abstain` tool covers missing identifiers and unsupported operations.

**What it does not measure:** actual tool execution, whether retrieved information is correct, downstream task success, ranking quality, costs, recovery from a failed tool response, or production scale. The conflict category tests competing words, not a tool outage. This is an intentionally small hand-authored development set, not a statistically representative or held-out benchmark.

## Local baseline results

Reproduced with Python 3 using the commands above:

| Selector | Overall | Abstention | Conflicting cues |
| --- | ---: | ---: | ---: |
| Lexical overlap | 15/28 (53.6%) | 1/6 | 1/4 |
| Handwritten rules | 27/28 (96.4%) | 6/6 | 3/4 |

The rules were designed while inspecting these same cases, so this is an **in-sample demonstration**, not evidence of generalization or a fair estimate of real-world performance. In `conflict-02`, the rules pick documentation search even though the request asks for public news and says *not* to use the internal guide: a negated keyword still triggers the docs rule. The lexical baseline chooses an account tool for several unsupported actions because of superficial word overlap. A meaningful next experiment would freeze the selector, create a separately authored held-out set, and report uncertainty and paired outcomes across cases.

## Add cases

Add one JSON object per line with `id`, `category`, `prompt` and `expected_tool`. Valid labels are `web_search`, `docs_search`, `account_lookup` and `abstain`. IDs must be unique. Prefer specific, unambiguous labels and keep additional evaluation cases separate from cases used to write rules.
