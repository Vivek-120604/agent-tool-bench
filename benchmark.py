#!/usr/bin/env python3
"""A reproducible, synthetic benchmark for agent tool selection."""
import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOOLS = {
    'web_search': 'Search the public web for recent events and news. Not for internal documents or account data.',
    'docs_search': 'Search the internal documentation knowledge base for product instructions and policies. Not for live news.',
    'account_lookup': 'Look up a customer account using an account ID, returning account status and plan. Not for searching the web.',
    'abstain': 'Use when a request is missing required information or no available tool can answer it.',
}
TASKS = ROOT / 'data' / 'cases.jsonl'
TOKEN = re.compile(r'[a-z0-9]+')

def load_cases(path=TASKS):
    raw = Path(path).read_bytes()
    cases = [json.loads(line) for line in raw.splitlines() if line.strip()]
    ids = set()
    for c in cases:
        if not all(k in c for k in ('id', 'category', 'prompt', 'expected_tool')):
            raise ValueError('Every case must have id, category, prompt, expected_tool')
        if c['id'] in ids or c['expected_tool'] not in TOOLS:
            raise ValueError('Duplicate ID or invalid expected tool: ' + c['id'])
        ids.add(c['id'])
    if not cases:
        raise ValueError('No cases found')
    return cases, hashlib.sha256(raw).hexdigest()

def lexical(prompt):
    words = set(TOKEN.findall(prompt.lower()))
    scores = {name: len(words & set(TOKEN.findall(desc.lower()))) for name, desc in TOOLS.items() if name != 'abstain'}
    return max(scores, key=scores.get) if max(scores.values()) else 'abstain'

def rules(prompt):
    s = prompt.lower()
    if any(x in s for x in ('send an email', 'delete ', 'translate ', 'create an invoice', 'unknown account', 'without an account id', 'no account id', 'no customer id')):
        return 'abstain'
    if re.search(r'\b(?:acc|acct)-\d+\b', s):
        return 'account_lookup'
    if any(x in s for x in ('account status', 'customer account', 'customer plan', 'account plan')):
        return 'abstain'
    if any(x in s for x in ('documentation', 'docs', 'internal policy', 'handbook', 'knowledge base', 'onboarding guide', 'internal guide', 'product manual')):
        return 'docs_search'
    if any(x in s for x in ('latest', 'recent', 'today', 'news', 'public web', 'current', 'yesterday', 'announced', 'last week')):
        return 'web_search'
    return 'abstain'

def model_select(prompt, model, endpoint, key, timeout):
    # One tool-choice decision only; never execute model-proposed actions.
    functions = [{'type': 'function', 'function': {'name': name, 'description': desc,
        'parameters': {'type': 'object', 'properties': {}, 'additionalProperties': False}}} for name, desc in TOOLS.items()]
    body = {'model': model, 'messages': [{'role': 'system', 'content': 'Choose exactly one available tool for this request. Choose abstain if no tool is suitable or required information is missing.'}, {'role': 'user', 'content': prompt}], 'tools': functions, 'tool_choice': 'required', 'temperature': 0}
    req = urllib.request.Request(endpoint, json.dumps(body).encode(), {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        payload = json.load(response)
    calls = payload['choices'][0]['message'].get('tool_calls') or []
    if len(calls) != 1:
        raise ValueError('Expected exactly one tool call')
    choice = calls[0]['function']['name']
    if choice not in TOOLS:
        raise ValueError('Model returned an unknown tool')
    return choice

def evaluate(cases, selector, model=None, endpoint=None, key=None, timeout=30):
    rows = []
    for case in cases:
        start = time.perf_counter()
        error = None
        try:
            if selector == 'lexical': choice = lexical(case['prompt'])
            elif selector == 'rules': choice = rules(case['prompt'])
            else: choice = model_select(case['prompt'], model, endpoint, key, timeout)
        except (ValueError, KeyError, IndexError, OSError, urllib.error.URLError) as exc:
            # Avoid including response bodies, URLs, or credentials in reports.
            choice, error = None, type(exc).__name__
        rows.append({'id': case['id'], 'category': case['category'], 'expected_tool': case['expected_tool'], 'selected_tool': choice, 'correct': choice == case['expected_tool'], 'error': error, 'elapsed_ms': round((time.perf_counter()-start)*1000, 3)})
    return rows

def summarize(rows):
    categories = sorted({r['category'] for r in rows})
    def metrics(rs):
        n = len(rs); correct = sum(r['correct'] for r in rs)
        return {'correct': correct, 'total': n, 'accuracy': round(correct/n, 4) if n else None, 'errors': sum(r['error'] is not None for r in rs)}
    return {'overall': metrics(rows), 'by_category': {k: metrics([r for r in rows if r['category'] == k]) for k in categories}, 'failures': [r for r in rows if not r['correct']]}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--selector', choices=['lexical', 'rules', 'model'], default='lexical')
    p.add_argument('--cases', type=Path, default=TASKS)
    p.add_argument('--out', type=Path, default=ROOT/'results'/'run.json')
    p.add_argument('--model', help='Model name for an OpenAI-compatible chat completions endpoint')
    p.add_argument('--endpoint', default='https://api.openai.com/v1/chat/completions')
    p.add_argument('--timeout', type=float, default=30)
    a = p.parse_args()
    key = os.environ.get('BENCH_API_KEY')
    if a.selector == 'model' and (not a.model or not key): p.error('model selector requires --model and BENCH_API_KEY')
    try: cases, digest = load_cases(a.cases)
    except (ValueError, OSError, json.JSONDecodeError) as e: p.error(str(e))
    rows = evaluate(cases, a.selector, a.model, a.endpoint, key, a.timeout)
    report = {'schema_version': 1, 'dataset_sha256': digest, 'selector': a.selector, 'model': a.model if a.selector == 'model' else None, 'summary': summarize(rows), 'cases': rows}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report['summary'], indent=2))
    print('Report:', a.out)
    if any(r['error'] for r in rows): sys.exit(1)
if __name__ == '__main__': main()
