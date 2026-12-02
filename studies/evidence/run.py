"""Replay the pre-specified paired retrieval experiment."""
import argparse
import csv
import hashlib
import io
import json
import platform
import random
import re
import sqlite3
import statistics
import sys
import time
import zipfile
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parents[2] / "public/evidence"
SEED = 1729
WEIGHTS = (1, 4)
DEPTHS = (1, 3, 5)


def groups(gold):
    parent = {q: q for q in gold}
    def root(q):
        while q != parent[q]:
            parent[q] = parent[parent[q]]
            q = parent[q]
        return q
    owners = {}
    for q, ids in gold.items():
        for doc in ids:
            owner = owners.setdefault(doc, q)
            parent[root(q)] = root(owner)
    return [root(q) for q in gold]


def experiment(archive):
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    if hashlib.md5(archive.read_bytes()).hexdigest() != "5f7d1de60b170fc8027bb7898e2efca1":
        raise ValueError("Archive differs from BEIR's published checksum")
    with zipfile.ZipFile(archive) as z:
        docs, queries = [[json.loads(line) for line in z.read("scifact/" + name).splitlines()]
                         for name in ("corpus.jsonl", "queries.jsonl")]
        qrels = list(csv.DictReader(io.StringIO(z.read("scifact/qrels/test.tsv").decode()), delimiter="\t"))
    gold = {}
    for row in qrels:
        if int(row["score"]) > 0:
            gold.setdefault(row["query-id"], set()).add(row["corpus-id"])
    claims = {q["_id"]: q["text"] for q in queries}
    catalog = {d["_id"]: d for d in docs}
    db = sqlite3.connect(":memory:")
    db.execute("CREATE VIRTUAL TABLE papers USING fts5(title,body,tokenize='porter unicode61')")
    db.executemany("INSERT INTO papers(rowid,title,body) VALUES(?,?,?)",
                   [(d["_id"], d["title"], d["text"]) for d in docs])
    cluster = dict(zip(gold, groups(gold)))
    rows = {}
    timings = {}
    rng = random.Random(SEED)
    for rep in range(4):  # Entire first pass is warmup
        order = list(gold)
        rng.shuffle(order)
        for i, q in enumerate(order):
            terms = dict.fromkeys(re.findall(r"[a-z0-9]+", claims[q].lower()))
            expr = " OR ".join(f'"{term}"' for term in terms)
            for w in (WEIGHTS if (i + rep) % 2 else WEIGHTS[::-1]):
                start = time.perf_counter_ns()
                ids = [str(r[0]) for r in db.execute(
                    "SELECT rowid FROM papers WHERE papers MATCH ? ORDER BY bm25(papers,?,1), rowid LIMIT 5",
                    (expr, w))]
                ms = (time.perf_counter_ns() - start) / 1e6
                if rep:
                    timings.setdefault((q,w), []).append(ms)
                if q not in rows:
                    rows[q] = dict(id=q, claim=claims[q], cluster=cluster[q], gold=sorted(gold[q]), runs={})
                ranks = [dict(id=doc, title=catalog[doc]["title"], title_words=len(catalog[doc]["title"].split()),
                              abstract_words=len(catalog[doc]["text"].split())) for doc in ids]
                previous = rows[q]["runs"].setdefault(str(w), {"ranked":ranks})
                assert previous["ranked"] == ranks
    for (q,w), ms in timings.items():
        rows[q]["runs"][str(w)]["latency_ms"] = ms
    return [rows[q] for q in gold], dict(sha256=digest, corpus=len(docs), python=sys.version.split()[0],
        sqlite=sqlite3.sqlite_version, platform=platform.platform(), cpu=platform.machine(), numpy=np.__version__)


def analyze(rows):
    labels, index = np.unique([r["cluster"] for r in rows], return_inverse=True)
    n = len(labels)
    rng = np.random.default_rng(SEED)
    draws = rng.multinomial(n, np.full(n, 1/n), size=10000)
    sizes = np.bincount(index)
    denominators = draws @ sizes
    def summary(x):
        x = np.asarray(x, dtype=float)
        sims = (draws @ np.bincount(index, weights=x)) / denominators
        return dict(mean=float(x.mean()), se=float(sims.std(ddof=1)), ci=np.quantile(sims,[.025,.975]).tolist())
    points, hits = [], {}
    for w in WEIGHTS:
        for k in DEPTHS:
            runs = [r["runs"][str(w)] for r in rows]
            ranked = [run["ranked"][:k] for run in runs]
            scores = np.array([int(any(d["id"] in r["gold"] for d in ds)) for r,ds in zip(rows,ranked)])
            hits[w,k] = scores
            title = np.array([sum(d["title_words"] for d in ds) for ds in ranked])
            abstract = np.array([sum(d["abstract_words"] for d in ds) for ds in ranked])
            points.append(dict(weight=w,k=k,hit=summary(scores),words=summary(title+abstract),
                               title=summary(title),abstract=summary(abstract)))
            if w == 1 and k == 3:
                three_words = title + abstract
            if w == 1 and k == 5:
                extra_words = summary(title + abstract - three_words)
    for p in points:
        p["frontier"] = not any(t["hit"]["mean"] >= p["hit"]["mean"] and t["words"]["mean"] <= p["words"]["mean"]
            and (t["hit"]["mean"] > p["hit"]["mean"] or t["words"]["mean"] < p["words"]["mean"]) for t in points)
    delta = hits[4,1]-hits[1,1]
    totals = np.bincount(index, weights=delta)
    signs = rng.choice([-1,1],size=(50000,n))
    p = (1+np.count_nonzero(abs(signs @ totals)>=abs(delta.sum())))/50001
    latency = {w:summary([statistics.median(r["runs"][str(w)]["latency_ms"]) for r in rows]) for w in WEIGHTS}
    return dict(tasks=len(rows),clusters=n,points=points,delta=summary(delta),p=float(p),
                extra_hits=summary(hits[1,5]-hits[1,3]),extra_words=extra_words,
                wins=int(sum(delta>0)),losses=int(sum(delta<0)),ties=int(sum(delta==0)),latency=latency)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive",type=Path)
    args = parser.parse_args()
    rows, meta = experiment(args.archive)
    OUT.mkdir(exist_ok=True,parents=True)
    (OUT/"traces.json").write_text(json.dumps(rows,ensure_ascii=False))
    (OUT/"summary.json").write_text(json.dumps({**meta,**analyze(rows)},indent=2))
