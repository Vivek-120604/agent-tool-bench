# Company-news search evaluation

This experiment targets a problem directly relevant to [Openbenchmarks' company-news benchmark](https://openbenchmarks.com/company-news): can search results surface a fact about a company event? It is independent work and is not affiliated with Openbenchmarks.

## Current status

- Loads the 100-question public sample from [Openbenchmarks on Hugging Face](https://huggingface.co/datasets/openbenchmarks/OB-Company-News). The public sample omits source URLs and is not the company's private held-out evaluation set. Cite Openbenchmarks when using it; review its applicable terms before redistributing data or provider results.
- TinyFish Search and Tavily Search adapters issue actual API calls. A five-question TinyFish smoke test succeeded; Tavily has not been tested against a live provider. This is not yet a provider comparison.
- Records per-case timestamp, dataset hash, status, HTTP status, latency, and up to 10 normalized titles, URLs and snippets. API credentials are only read from environment variables, never stored in the output.
- Computes **lexical answer recall** at 1 and 5: does the normalized reference answer appear verbatim in a title or snippet? This is a rough diagnostic, not semantic accuracy, source-grounded correctness, or an LLM judge. It can miss equivalent answers and match irrelevant text.
- Compares two runs of exactly the same dataset and provider/case pairs for changes in lexical answer rank or error status. This is a drift signal, not evidence of the cause.

## Run

Python 3.9+, no third-party dependencies. A provider key is required; don't put credentials in chat, code, Git or run output. Calls can consume provider credits or incur charges; check current terms and choose a small limit. TinyFish documents a free allowance subject to its limits.

```bash
python3 company_news_eval.py download --out /tmp/company-news-eval.jsonl
# Set TINYFISH_API_KEY and/or TAVILY_API_KEY securely in your environment.
python3 company_news_eval.py run --dataset /tmp/company-news-eval.jsonl \
  --providers tinyfish tavily --limit 5 --out /tmp/company-news-run-1.jsonl
python3 company_news_eval.py report /tmp/company-news-run-1.jsonl
```

For a repeat comparison, run the same providers, dataset, and limit into a different output path, then:

```bash
python3 company_news_eval.py drift /tmp/company-news-run-1.jsonl /tmp/company-news-run-2.jsonl
```

The runner performs one call per selected question per provider, with no retries, no background scheduling and no page fetch. Run output contains source snippets and reference answers; verify provider and dataset terms before publishing it. A partially interrupted run is not a complete comparison. Runs use current provider defaults and execute sequentially; latency is not a controlled provider speed comparison. No price data, LLM-as-judge pipeline, semantic evaluation, held-out score, automated large-scale run is implemented yet.

## Smoke test, 30 November 2026

The first five public-sample questions were run once through TinyFish: five successful calls, lexical answer recall@1 4/5 and @5 5/5. All five questions concern funding, so the sample is particularly narrow. This check only confirms that a normalized answer string appeared in snippets or titles; it does not verify that the information is correct, current or answers the question. The dashboard publishes the first matching rank and URL for each question. Raw snippets stay local. It is not comparable to Openbenchmarks' private leaderboard.

