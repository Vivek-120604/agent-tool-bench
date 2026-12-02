# Evidence retrieval under a reading budget

Decision fixed before the first scored run. Given a biomedical claim, should a retrieval tool boost title matches? Primary endpoint is the paired difference in first-result evidence hit rate, title weight 4 minus weight 1. Abstract weight is always 1. Use every test claim and the full BEIR SciFact corpus. No training or threshold selection. No LLM judge.

Use an in-memory SQLite FTS5 index with porter unicode61, unique ASCII alphanumeric query terms joined by OR, BM25 scoring and stable corpus-ID tie breaks. Primary inference uses a two-sided cluster sign-flip randomization test at 0.05 and a percentile cluster bootstrap on the paired mean. Connect claims that share any reference document, transitively. Treat resulting groups as independent. Report wins, losses and ties.

Secondary descriptive operating points are the first 1, 3 and 5 returned papers. Count success if any returned ID has a positive relevance judgment. Reading volume is the number of whitespace-delimited words across returned titles and abstracts. Report the observed nondominated quality/volume frontier, marginal intervals and paired examples. Warm both configurations, counterbalance query order and report per-query latency from repeated local measurements. No network or inference billing. Findings apply to evidence discovery in this corpus.
