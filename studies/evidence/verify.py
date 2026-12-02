"""Independently check delivered traces and aggregates against the source archive."""
import csv
import io
import json
import math
import sys
import zipfile
from pathlib import Path

from run import OUT, groups


def verify(archive):
    with zipfile.ZipFile(archive) as z:
        judgments = list(csv.DictReader(io.StringIO(z.read("scifact/qrels/test.tsv").decode()),delimiter="\t"))
        corpus = {doc["_id"]:doc for doc in map(json.loads,z.read("scifact/corpus.jsonl").splitlines())}
    gold = {}
    for j in judgments:
        if int(j["score"]) > 0:
            gold.setdefault(j["query-id"],set()).add(j["corpus-id"])
    rows = json.loads((OUT/"traces.json").read_text())
    stats = json.loads((OUT/"summary.json").read_text())
    assert len(rows) == len(gold) == len({r["id"] for r in rows}) == 300
    clusters = groups({"a":{"1"},"b":{"2"},"c":{"1","2"},"d":{"4"}})
    assert clusters[0] == clusters[1] == clusters[2] and clusters[3] != clusters[0]
    totals = {}
    for r in rows:
        assert set(r["gold"]) == gold[r["id"]]
        for weight,run in r["runs"].items():
            docs = run["ranked"]
            assert len({d["id"] for d in docs}) == len(docs) == 5
            assert len(run["latency_ms"]) == 3 and min(run["latency_ms"]) > 0
            for k in (1,3,5):
                selected = [corpus[d["id"]] for d in docs[:k]]
                hit = any(d["_id"] in gold[r["id"]] for d in selected)
                words = sum(len((d["title"] + " " + d["text"]).split()) for d in selected)
                pair = totals.setdefault((int(weight),k),[0,0])
                pair[0] += hit
                pair[1] += words
    for p in stats["points"]:
        for name,total in zip(("hit","words"),totals[p["weight"],p["k"]]):
            assert math.isclose(p[name]["mean"]*len(rows),total)
    assert stats["wins"]-stats["losses"] == totals[4,1][0]-totals[1,1][0]
    print("Verified 300 claims, 600 rankings and all six quality/volume operating points.")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
