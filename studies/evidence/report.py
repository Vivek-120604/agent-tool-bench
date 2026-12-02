"""Build the standalone report using only the recorded experiment."""
import json
import statistics
from html import escape
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT = Path(__file__).resolve().parents[2] / "public/evidence"


def interval(stat, scale=1, decimals=1):
    mean, (low, high) = stat["mean"], stat["ci"]
    return f"{scale*mean:.{decimals}f} [{scale*low:.{decimals}f}, {scale*high:.{decimals}f}]"


def render():
    s = json.loads((OUT/"summary.json").read_text())
    rows = json.loads((OUT/"traces.json").read_text())
    colors = {1:"#275885",4:"#ad4625"}
    fig, ax = plt.subplots(figsize=(8,4.3),layout="constrained")
    frontier = sorted((p for p in s["points"] if p["frontier"]), key=lambda p:p["words"]["mean"])
    ax.plot([p["words"]["mean"] for p in frontier],[100*p["hit"]["mean"] for p in frontier],
            color="#758279",ls=":",label="Observed frontier",zorder=0)
    for p in s["points"]:
        w,k = p["weight"],p["k"]
        x,y = p["words"],p["hit"]
        def err(a):
            return np.abs(np.array(a["ci"]) - a["mean"]).reshape(2,1)
        ax.errorbar(x["mean"],100*y["mean"],xerr=err(x),yerr=100*err(y),capsize=3,color=colors[w],
                    fmt="o" if w==1 else "s",label=f"Title weight {w}" if k==1 else None)
        if w==4:
            ax.annotate(f"k = {k}",(x["mean"],100*y["ci"][1]),xytext=(0,6),textcoords="offset points",ha="center")
    ax.set(xlabel="Mean words returned per claim",ylabel="Claims with judged evidence (%)",ylim=(0,100))
    ax.legend(loc="lower right")
    ax.grid(axis="y",alpha=.2)
    fig.savefig(OUT/"frontier.png",dpi=180)
    plt.close(fig)
    fig, axes = plt.subplots(1,2,figsize=(9,3.5),layout="constrained")
    for w in colors:
        runs = [r["runs"][str(w)] for r in rows]
        words = [sum(d["title_words"]+d["abstract_words"] for d in run["ranked"][:3]) for run in runs]
        ms = [statistics.median(run["latency_ms"]) for run in runs]
        for ax, values, unit in zip(axes,[words,ms],["Words returned at k = 3","Local lookup time (ms)"]):
            ax.step(sorted(values),np.arange(1,len(rows)+1)/len(rows),where="post",color=colors[w],
                    label=f"Title weight {w}",ls="-" if w==1 else "--")
            ax.set(xlabel=unit,ylabel="Fraction of claims at or below")
            ax.grid(alpha=.2)
    axes[1].legend()
    fig.savefig(OUT/"distributions.png",dpi=160)
    plt.close(fig)
    table = "".join(f"<tr><td>{p['weight']}</td><td>{p['k']}</td><td>{interval(p['hit'],100)}</td>"
                    f"<td>{interval(p['words'])}</td><td>{interval(p['title'])}</td><td>{interval(p['abstract'])}</td></tr>"
                    for p in s["points"])
    cases = {"gain":[],"loss":[],"both miss":[],"both hit":[]}
    for r in sorted(rows,key=lambda r:int(r["id"])):
        picks = [r["runs"][w]["ranked"][0] for w in ("1","4")]
        a,b = [d["id"] in r["gold"] for d in picks]
        label = ("both hit" if a else "both miss") if a==b else ("gain" if b else "loss")
        results = []
        for w,d in zip(("1","4"),picks):
            rank = next((i for i,item in enumerate(r["runs"][w]["ranked"],1) if item["id"] in r["gold"]),None)
            results.append(f"<p><b>Weight {w}</b> · {escape(d['title'])} (ID {d['id']}). First judged rank: {rank or 'outside top five'}.</p>")
        cases[label].append(f"<details><summary>Claim {r['id']} · {escape(r['claim'])}</summary>"
                            + "".join(results) + f"<p>Reference IDs: {', '.join(r['gold'])}.</p></details>")
    ledger = "".join(f"<details><summary>{label.capitalize()} ({len(items)})</summary>{''.join(items)}</details>" for label,items in cases.items())
    d = s["delta"]
    conclusion = ("The interval spans zero. These data leave the direction unresolved." if d["ci"][0]<=0<=d["ci"][1]
                  else "The paired interval excludes zero.")
    headline = f"Boosting titles changed the first result for {s['wins'] + s['losses']} claims from hit to miss or vice versa."
    lead = f"{s['wins']} gained a first-result hit and {s['losses']} lost one. The net change was {interval(d,100)} percentage points (95% interval). {conclusion}"
    base, deep = s["points"][0],s["points"][2]
    html = f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>How much evidence should a research agent read?</title><style>
*{{box-sizing:border-box}}body{{max-width:920px;margin:auto;padding:30px 22px 80px;background:#faf9f5;color:#183128;font:17px/1.55 system-ui,sans-serif}}
h1,h2{{font-family:Georgia,serif;line-height:1.12}}h1{{font-size:clamp(36px,6vw,60px)}}h2{{margin-top:2em}}img{{width:100%;height:auto}}section{{overflow-x:auto}}
td,th{{text-align:left;border-bottom:1px solid #c9cfc8;padding:8px}}table{{border-collapse:collapse;font-size:14px}}summary{{cursor:pointer;padding:7px 0}}details details{{padding-left:15px}}a{{color:#145e52}}pre{{overflow:auto;background:#ecefe9;padding:14px}}p{{max-width:76ch}}</style><main>
<h1>How much evidence should a research agent read?</h1>
<p><strong>{headline}</strong> {lead}</p>
<img src="frontier.png" alt="Paired retrieval configurations at three reading depths, with mean reading volume and evidence hit rate and their 95% intervals.">
<p>At equal field weights, increasing the reading depth from one to five raised evidence coverage from {interval(base['hit'],100)}% to {interval(deep['hit'],100)}%. The average returned payload grew from {base['words']['mean']:.0f} to {deep['words']['mean']:.0f} words. A budget-constrained agent can use the table to pick an operating point. The dotted line connects observed nondominated means. Its membership can change under sampling.</p>
<h2>What changed in the search tool?</h2><p>One configuration gives a title match the same BM25 field weight as an abstract match. The other gives it four times the weight. Both use the same SQLite FTS5 index, Porter tokenizer, input claim, OR query, document-ID tie breaker and top-five cutoff. Each configuration retrieves once per claim per pass. Reading depths are prefixes of the same ranking.</p>
<h2>Results across reading budgets</h2><p>Cells give the mean and its 95% cluster-bootstrap interval across {s['tasks']} claims. Word counts split the returned payload into title and abstract components. These are words presented to a downstream reader, not billed tokens. The main quality metric is whether any returned paper appears in the positive relevance judgments.</p>
<section><table><thead><tr><th>Title weight</th><th>Papers</th><th>Hit rate (%)</th><th>All words</th><th>Title words</th><th>Abstract words</th></tr></thead><tbody>{table}</tbody></table></section>
<p>At equal weights, expanding the payload from three papers to five added {interval(s['extra_words'])} words per claim for {interval(s['extra_hits'],100)} percentage points of extra coverage (paired estimates). This is a corpus-level budget decision: the tool cannot know in advance which claim needs the fourth or fifth result.</p>
<h2>Which claims changed the result?</h2><p>Look at claims 1099 and 1100. They make opposite statements about statins, yet both configurations return the same first title for each member of the pair. A retrieval score rewards finding a judged document whether it supports or refutes the claim. Counting these closely related tasks as independent would also overstate how much information two rows provide.</p>
<p>Claim 249 illustrates a regression. The original top result identifies the bile acid in the claim. After the boost, a paper about a mouse mutation takes its place. Its title overlaps the claim’s wording about reduced energy expenditure but describes a different intervention. A lexical match on the outcome can outrank a match on the entity the agent was asked about.</p><p>Expand any group to inspect the original claim, both first-ranked titles, the reference IDs and whether reading deeper recovered a hit. Within each group, claims appear in numeric ID order.</p>{ledger}
<h2>Latency and payload distributions</h2><img src="distributions.png" alt="Empirical cumulative distributions of reading volume and lookup time for the two configurations.">
<p>Mean of per-claim median lookup times was {interval(s['latency']['1'],decimals=2)} ms at weight 1 and {interval(s['latency']['4'],decimals=2)} ms at weight 4. Three measured passes followed one warmup pass, with shuffled tasks and alternating configuration order. Timing covers query execution and ID materialization on one machine. Rendering, indexing and model inference are outside the timer.</p>
<h2>Inference and scope</h2><p>The prespecified endpoint is the paired difference at rank one. We grouped claims sharing any judged paper transitively into {s['clusters']} connected components. Resampling whole groups 10,000 times preserves paired outcomes and weights each claim equally within a replicate. Bootstrap SE for the paired change is {d['se']*100:.2f} percentage points. A two-sided 50,000-draw sign-flip test on group sums gave p = {s['p']:.4f}, assuming groupwise sign exchangeability under the null. All other comparisons are descriptive. The JSON includes bootstrap standard errors for every reported mean.</p>
<p>SciFact measures discovery of previously judged evidence in a fixed collection of {s['corpus']:,} scientific papers. A retrieved paper can be useful and still lack a judgment. A hit also says nothing about whether an agent interpreted the paper correctly. Shared vocabulary and topics can induce dependence across groups. Reading more papers mechanically increases the opportunity for a hit. These results do not establish a commercial vendor ranking or a dollar saving.</p>
<h2>Reproduce the result</h2><p><a href="summary.json">Aggregate estimates and run environment</a> · <a href="traces.json">All ranked IDs, judgments and timings</a> · <a href="https://huggingface.co/datasets/BeIR/scifact">BEIR SciFact source</a> · <a href="https://arxiv.org/abs/2004.14974">Original annotation study</a></p>
<pre>python3 -m pip install numpy=={s['numpy']} matplotlib=={matplotlib.__version__}
curl -fLO https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/scifact.zip
python3 studies/evidence/run.py scifact.zip
python3 studies/evidence/report.py</pre>
<p>Run from the repository root with Python {s['python']} and SQLite {s['sqlite']} compiled with FTS5. The runner checks the published archive checksum. Quality and volume are deterministic in this environment. Latency varies by machine and run.</p></main></html>"""
    (OUT/"index.html").write_text(html)
    print(headline,lead)


if __name__ == "__main__":
    render()
