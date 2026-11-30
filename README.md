# Literature Retrieval Audit

An independent, reproducible pilot comparing Crossref and OpenAlex on the same scientific paper lookup tasks. It records actual API requests and the returned top-ten metadata so a reader can inspect every hit and miss. This is portfolio research inspired by the public evaluation work of [Openbenchmarks](https://openbenchmarks.com/); it is not affiliated with Openbenchmarks, Crossref, or OpenAlex.

**[Interactive results](https://agent-tool-bench.vercel.app/)** · [Frozen DOI cases](data/literature_cases.jsonl) · [Per-request evidence](evidence/literature_run.jsonl) · [Machine-readable summary](evidence/summary.json)

## Research question

For a known DOI and its exact paper title, where does each public scholarly index return that DOI among its first ten results? The same frozen title is sent once to each provider; execution order is shuffled with seed 42. Each result row contains the request URL, UTC timestamp, status, elapsed time, normalized top-ten titles and DOI identifiers, and rank of the expected DOI. No LLM was used and no real agent was run.

## Observed pilot results

One run on 30 November 2026, 12 hand-selected papers, 24 requests; all returned HTTP 200. Each denominator includes errors as misses. Client-side elapsed time includes network and parsing overhead.

| Metric | Crossref | OpenAlex |
| --- | ---: | ---: |
| Recall@1 | 7/12 (58.3%) | 11/12 (91.7%) |
| Recall@10 | 9/12 (75.0%) | 12/12 (100%) |
| MRR@10 | 0.606 | 0.958 |
| Median successful request | 3,043 ms | 1,733 ms |
| Request errors | 0/12 | 0/12 |

In this pilot, OpenAlex's Recall@1 was 4/12 higher. A paired 5,000-resample percentile bootstrap over these 12 cases gives an exploratory interval of approximately +8.3 to +58.3 percentage points. This is **not population inference**: the sample is tiny, hand-picked and non-random. A single run cannot establish which service is generally better or faster. Exact titles were retrieved from Crossref's DOI metadata, which may create source-specific matching bias. This experiment measures DOI lookup, not task completion, answer correctness, provider costs or research quality. No price comparisons are made.

The browser view lets you filter differing ranks or misses and inspect the individual results. Data is point-in-time: index content, ranking, endpoint behavior and latency can change. We store normalized response fields rather than full raw HTTP bodies, so the committed evidence cannot independently prove the original server response; live reproduction is needed for that.

## Reproduce

Python 3.9+, standard library only. The included frozen dataset was generated from a hand-selected DOI list by resolving each DOI through Crossref. Re-seeding can change title metadata and hence the dataset hash; use the committed dataset for a comparable rerun.

```bash
python3 -m unittest discover -s tests -v
python3 real_benchmark.py run --out /tmp/literature-run.jsonl
python3 real_benchmark.py summary --out /tmp/literature-run.jsonl
python3 -m http.server 8000
```

Open `http://localhost:8000` for the committed pilot results. Live reruns make 24 public API requests; they require network access and are subject to provider terms and rate limits. Results, time and ranking can change. The current script does not retry failures; each request is logged as a hit, miss or error. An interrupted run writes partial evidence, so verify each provider has all 12 cases before interpreting a summary.

For each returned DOI, the first occurrence in the top ten determines rank; unavailable or unmatched DOIs count as misses. Recall@k counts ranks ≤ k; MRR@10 averages reciprocal rank with zero for misses. Bootstrap resamples paired per-case Recall@1 differences with replacement using a fixed seed. No adjustment is made for multiple comparisons.

## Roadmap

- Pre-register a larger independently selected DOI cohort and use independently authored paraphrased information needs.
- Evaluate repeated, interleaved runs with confidence intervals and explicit provider configurations; capture rate-limit and request failures.
- Archive response bodies where terms permit and validate gold records against independent sources.
- Add full retrieval-to-answer tasks, reference-grounded scoring, cost and quality/latency tradeoffs only after defining comparable task and pricing assumptions.

`benchmark.py` and `data/cases.jsonl` retain the original synthetic tool-selection prototype. Its in-sample rule-based results are not evidence of model or provider performance and are separate from the literature pilot.
