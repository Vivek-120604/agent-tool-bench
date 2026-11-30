#!/usr/bin/env python3
"""Paired retrieval experiment: Crossref vs OpenAlex on DOI-identified papers."""
import argparse, datetime, hashlib, json, random, statistics, time, urllib.parse, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HEADERS = {'User-Agent': 'LiteratureRetrievalAudit/1.0 (independent research prototype)', 'Accept': 'application/json'}
DOIS = [
 '10.1038/nature12373','10.1126/science.1225829','10.1038/nature14539',
 '10.1038/nature14236','10.1038/nmeth.2695','10.1038/nature14333',
 '10.1016/j.cell.2017.05.039','10.1038/s41586-021-03819-2',
 '10.1126/science.169.3946.635','10.1038/nature10827',
 '10.1038/nmeth.1923','10.1038/nbt.1512',
]

def get_json(url, timeout=25):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw=r.read(); status=r.status
    return json.loads(raw),status

def seed(output):
    records=[]
    for doi in DOIS:
        url='https://api.crossref.org/works/'+urllib.parse.quote(doi,safe='')
        try:
            data,status=get_json(url); title=data['message']['title'][0]
            records.append({'id':doi,'doi':doi,'title':title,'gold_source':url})
            print('seed', doi, 'OK', flush=True)
        except (OSError, ValueError, KeyError, IndexError) as e:
            print('seed',doi,'ERROR',type(e).__name__,flush=True)
        time.sleep(.15)
    if len(records)!=len(DOIS): raise SystemExit('Dataset incomplete; no output written.')
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in records))

def normalize_doi(value):
    return (value or '').lower().strip().removeprefix('https://doi.org/').removeprefix('http://doi.org/').strip()

def request(provider,query):
    q=urllib.parse.quote(query)
    if provider=='crossref': return 'https://api.crossref.org/works?query.bibliographic='+q+'&rows=10'
    return 'https://api.openalex.org/works?search='+q+'&per-page=10'

def extract(provider,data):
    items=data['message']['items'] if provider=='crossref' else data['results']
    return [{'rank':i+1,'doi':normalize_doi(x.get('DOI') if provider=='crossref' else x.get('doi')),'title':((x.get('title') or [''])[0] if provider=='crossref' else x.get('title') or ''),'url':x.get('URL','') if provider=='crossref' else x.get('id','')} for i,x in enumerate(items[:10])]

def run(dataset,output,seed_value=42):
    raw=dataset.read_bytes(); rows=[json.loads(l) for l in raw.splitlines() if l.strip()]
    tasks=[(x,p) for x in rows for p in ('crossref','openalex')]
    random.Random(seed_value).shuffle(tasks)
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('w') as f:
        for case,provider in tasks:
            url=request(provider,case['title']); start=time.perf_counter()
            row={'case_id':case['id'],'query':case['title'],'gold_doi':case['doi'],'provider':provider,'request_url':url,'retrieved_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'ok','error':None,'results':[]}
            try:
                data,status=get_json(url); row['http_status']=status; row['results']=extract(provider,data)
            except (OSError,ValueError,KeyError,TypeError) as e:
                row['status']='error'; row['error']=type(e).__name__; row['http_status']=getattr(e,'code',None)
            row['latency_ms']=round((time.perf_counter()-start)*1000,1)
            row['gold_rank']=next((x['rank'] for x in row['results'] if x['doi']==normalize_doi(case['doi'])),None)
            row['dataset_sha256']=hashlib.sha256(raw).hexdigest()
            f.write(json.dumps(row,ensure_ascii=False)+'\n'); f.flush()
            print(provider,case['id'],row['status'],'rank',row['gold_rank'],flush=True)
            time.sleep(.2)

def summary(path):
    rows=[json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    reports={}
    for provider in ('crossref','openalex'):
        rr=[r for r in rows if r['provider']==provider]; n=len(rr)
        ranks=[r['gold_rank'] for r in rr]
        reports[provider]={'n':n,'successes':sum(r['status']=='ok' for r in rr),'errors':sum(r['status']!='ok' for r in rr), 'recall_at_1':sum(r==1 for r in ranks)/n if n else None,'recall_at_10':sum(r is not None and r<=10 for r in ranks)/n if n else None,'mrr_at_10':sum(1/r if r else 0 for r in ranks)/n if n else None,'median_ms_success':statistics.median([r['latency_ms'] for r in rr if r['status']=='ok']) if any(r['status']=='ok' for r in rr) else None}
    by_case={}
    for r in rows: by_case.setdefault(r['case_id'],{})[r['provider']]=r
    pairs=[v for v in by_case.values() if set(v)=={'crossref','openalex'}]
    if pairs:
        diffs=[int(v['openalex']['gold_rank']==1)-int(v['crossref']['gold_rank']==1) for v in pairs]
        rng=random.Random(42); draws=sorted(sum(rng.choice(diffs) for _ in diffs)/len(diffs) for _ in range(5000))
        reports['paired_recall_at_1_difference']={'comparison':'openalex minus crossref','n':len(diffs),'difference':sum(diffs)/len(diffs),'bootstrap_95_percentile_interval':[draws[125],draws[4874]],'note':'Exploratory paired bootstrap over 12 hand-selected papers; not population inference.'}
    print(json.dumps(reports,indent=2))
    return reports

def main():
    p=argparse.ArgumentParser(); p.add_argument('command',choices=['seed','run','summary']); p.add_argument('--dataset',type=Path,default=ROOT/'data'/'literature_cases.jsonl');p.add_argument('--out',type=Path,default=ROOT/'evidence'/'literature_run.jsonl');a=p.parse_args()
    if a.command=='seed': seed(a.dataset)
    elif a.command=='run':run(a.dataset,a.out)
    else:summary(a.out)
if __name__=='__main__':main()
