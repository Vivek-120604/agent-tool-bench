#!/usr/bin/env python3
"""Collect and replay company-news search results from real provider APIs.

The lexical metric is a retrieval proxy, not LLM-judged answer accuracy.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DATA_URL = 'https://huggingface.co/datasets/openbenchmarks/OB-Company-News/resolve/main/data/eval.jsonl'
PROVIDERS = {'tinyfish': 'TINYFISH_API_KEY', 'tavily': 'TAVILY_API_KEY'}

def sha(data): return hashlib.sha256(data).hexdigest()

def read_cases(path):
    raw=path.read_bytes(); cases=[]; seen=set()
    for index,line in enumerate(raw.splitlines(),1):
        if not line.strip(): continue
        case=json.loads(line)
        if not isinstance(case.get('question'),str) or not case['question'].strip() or not isinstance(case.get('answer'),str) or not case['answer'].strip():
            raise ValueError(f'Invalid question or answer at line {index}')
        cid=sha(case['question'].encode())[:16]
        if cid in seen: raise ValueError(f'Duplicate question at line {index}')
        seen.add(cid);cases.append({'id':cid,'question':case['question'],'answer':case['answer']})
    if not cases: raise ValueError('Dataset has no cases')
    return raw,cases

def download_dataset(path):
    if path.exists(): raise FileExistsError('Refusing to overwrite dataset: '+str(path))
    with urllib.request.urlopen(DATA_URL,timeout=30) as response: raw=response.read()
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(raw)
    try: _,cases=read_cases(path)
    except Exception:
        path.unlink(missing_ok=True); raise
    print(json.dumps({'source':DATA_URL,'dataset_sha256':sha(raw),'cases':len(cases),'path':str(path)},indent=2))

def normalize(text):
    return re.sub(r'[^\w]+',' ',text.casefold(),flags=re.UNICODE).strip()

def answer_rank(answer, results):
    target=normalize(answer)
    if not target: return None
    for index,item in enumerate(results,1):
        text=normalize(item.get('title','')+' '+item.get('snippet',''))
        # Word boundaries prevent short answers matching a substring within another word.
        if re.search(r'(?<!\w)'+re.escape(target)+r'(?!\w)',text): return index
    return None

def make_request(provider,question,key):
    if provider=='tinyfish':
        url='https://api.search.tinyfish.ai?'+urllib.parse.urlencode({'query':question})
        return urllib.request.Request(url,headers={'X-API-Key':key,'Accept':'application/json'})
    if provider=='tavily':
        body=json.dumps({'query':question,'search_depth':'basic','max_results':10,'include_answer':False,'include_raw_content':False}).encode()
        return urllib.request.Request('https://api.tavily.com/search',data=body,headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    raise ValueError('Unknown provider')

def normalize_results(provider,payload):
    results=payload.get('results')
    if not isinstance(results,list): raise ValueError('Missing results list')
    out=[]
    for item in results[:10]:
        if not isinstance(item,dict): raise ValueError('Invalid result')
        snippet=item.get('snippet') if provider=='tinyfish' else item.get('content')
        out.append({'title':str(item.get('title') or ''),'url':str(item.get('url') or ''),'snippet':str(snippet or '')})
    return out

def run(cases_path,output,providers,limit):
    missing=[PROVIDERS[p] for p in providers if not os.environ.get(PROVIDERS[p])]
    if missing: raise ValueError('Missing environment variables: '+', '.join(missing))
    raw,cases=read_cases(cases_path)
    if limit<1 or limit>len(cases): raise ValueError('Limit must be between 1 and dataset size')
    if output.exists(): raise FileExistsError('Refusing to overwrite run: '+str(output))
    output.parent.mkdir(parents=True,exist_ok=True)
    # One request per question/provider; no retries, extraction model, or hidden page fetches.
    with output.open('x',encoding='utf-8') as f:
        for case in cases[:limit]:
            for provider in providers:
                row={'case_id':case['id'],'question':case['question'],'answer':case['answer'],'provider':provider,'dataset_sha256':sha(raw),'timestamp_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'status':'error','http_status':None,'error':None,'results':[],'answer_rank':None}
                start=time.perf_counter()
                try:
                    with urllib.request.urlopen(make_request(provider,case['question'],os.environ[PROVIDERS[provider]]),timeout=30) as response:
                        row['http_status']=response.status; data=json.load(response)
                    row['results']=normalize_results(provider,data); row['answer_rank']=answer_rank(case['answer'],row['results']);row['status']='ok'
                except (OSError,ValueError,TypeError,urllib.error.URLError) as exc:
                    row['http_status']=getattr(exc,'code',None);row['error']=type(exc).__name__
                row['latency_ms']=round((time.perf_counter()-start)*1000,1)
                f.write(json.dumps(row,ensure_ascii=False)+'\n');f.flush()
                print(provider,case['id'],row['status'],'rank',row['answer_rank'],flush=True)
                time.sleep(.25)
    print('Run saved:',output)

def metrics(rows):
    n=len(rows);ranks=[r['answer_rank'] for r in rows]
    ok=[r['latency_ms'] for r in rows if r['status']=='ok']
    return {'requests':n,'errors':sum(r['status']!='ok' for r in rows),'lexical_answer_recall_at_1':sum(r==1 for r in ranks)/n if n else None,'lexical_answer_recall_at_5':sum(r is not None and r<=5 for r in ranks)/n if n else None,'median_latency_ms_successful':statistics.median(ok) if ok else None}

def report(path):
    rows=[json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]
    if not rows: raise ValueError('Empty run')
    print(json.dumps({p:metrics([r for r in rows if r['provider']==p]) for p in sorted({r['provider'] for r in rows})},indent=2))

def drift(before,after):
    first=[json.loads(x) for x in before.read_text().splitlines() if x.strip()];second=[json.loads(x) for x in after.read_text().splitlines() if x.strip()]
    hashes={x['dataset_sha256'] for x in first+second}
    if len(hashes)!=1: raise ValueError('Runs use different dataset hashes')
    def index(rows):
        out={}
        for r in rows:
            k=(r['case_id'],r['provider'])
            if k in out: raise ValueError('Duplicate case/provider in run')
            out[k]=r
        return out
    a,b=index(first),index(second)
    if set(a)!=set(b): raise ValueError('Runs do not have identical case/provider pairs')
    changes=[]
    for k in sorted(a):
        x,y=a[k],b[k]
        if x['status']!=y['status'] or x['answer_rank']!=y['answer_rank']:
            changes.append({'case_id':k[0],'provider':k[1],'before_status':x['status'],'after_status':y['status'],'before_rank':x['answer_rank'],'after_rank':y['answer_rank']})
    print(json.dumps({'dataset_sha256':next(iter(hashes)),'paired_cases':len(a),'changed':changes,'note':'Rank/status changes are a drift signal, not proof of causation.'},indent=2))

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    d=sub.add_parser('download');d.add_argument('--out',type=Path,required=True)
    r=sub.add_parser('run');r.add_argument('--dataset',type=Path,required=True);r.add_argument('--out',type=Path,required=True);r.add_argument('--providers',nargs='+',choices=sorted(PROVIDERS),required=True);r.add_argument('--limit',type=int,required=True)
    s=sub.add_parser('report');s.add_argument('run',type=Path)
    c=sub.add_parser('drift');c.add_argument('before',type=Path);c.add_argument('after',type=Path)
    a=p.parse_args()
    try:
        if a.command=='download': download_dataset(a.out)
        elif a.command=='run': run(a.dataset,a.out,a.providers,a.limit)
        elif a.command=='report': report(a.run)
        else: drift(a.before,a.after)
    except (OSError,ValueError,json.JSONDecodeError) as exc:
        print('Error:',str(exc),file=sys.stderr);return 1
    return 0
if __name__=='__main__':sys.exit(main())
