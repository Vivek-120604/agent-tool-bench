# Agent Tool Bench

[Live evidence explorer](https://agent-tool-bench.vercel.app/) · [Openbenchmarks public company-news sample](https://huggingface.co/datasets/openbenchmarks/OB-Company-News)

A reproducible experiment about which interfaces give an agent enough evidence to answer dated questions. Compare GitHub's Atom feed and latest-release endpoint against timestamped release-history records. Inspect each reference release and each miss in the dashboard. A separate TinyFish pilot measures literal funding-answer retrieval on five company-news questions.

## Evidence retrieval study

[Read the benchmark report](public/evidence/index.html) or [inspect the protocol](studies/evidence/PROTOCOL.md). Compare two BM25 field configurations on all 300 SciFact test claims. The report includes paired uncertainty, a reading-budget frontier, 300 inspectable traces and replay commands.

## Reproduce the release study

Python 3.9+, standard library only. From the repository root:

```sh
python3 release_eval.py replay snapshots/releases.json
python3 build_site.py
python3 -m http.server 8000 --directory public
python3 -m unittest discover -s tests
```

To collect fresh data, run `python3 release_eval.py capture fresh.json` with a new filename. This makes 12 unauthenticated requests across four public projects. A weekly GitHub Actions workflow also saves fresh snapshots and scores as artifacts. The deployed report stays pinned to its published snapshot. Each capture records URLs, response hashes, status codes, timing and the metadata needed for offline scoring.

The test estimates candidate coverage given ideal date selection. The 19 cases share four repositories and overlapping responses. They cannot establish independent provider quality or general search accuracy. A release marked stable by GitHub is eligible regardless of tag naming. An as-of date ends at midnight UTC at the start of the following day.

## Company news

[Run the company-news collector and compare two runs](COMPANY_NEWS.md). The public projection stores matching URLs and ranks. Full provider snippets stay local. The archived DOI experiment is outside the production output.
