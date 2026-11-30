"""Evaluate public release-discovery interfaces on dated developer-tool questions."""
import argparse
from collections import Counter
from datetime import date, datetime, timezone
import hashlib
import json
from pathlib import Path
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

REPOS = ('fastapi/fastapi', 'pydantic/pydantic', 'pytest-dev/pytest', 'encode/httpx')
AGENT = {'User-Agent': 'release-evidence-benchmark/1.0'}
ATOM = '{http://www.w3.org/2005/Atom}'


def fetch(url):
    start = perf_counter()
    try:
        with urlopen(Request(url, headers=AGENT), timeout=25) as response:
            body = response.read()
            status = response.status
    except (HTTPError, URLError, TimeoutError) as exc:
        body = b''
        status = getattr(exc, 'code', None)
    return body, {'url': url, 'status': status, 'ms': round((perf_counter()-start)*1000),
                  'sha256': hashlib.sha256(body).hexdigest() if body else None}


def collect():
    snapshot = {'at': datetime.now(timezone.utc).isoformat(), 'repos': []}
    for repo in REPOS:
        base = 'https://api.github.com/repos/' + repo + '/releases'
        raw, source = fetch(base + '?per_page=40')
        if source['status'] != 200:
            raise ValueError(f"Reference unavailable for {repo}: {source['status']}")
        releases = sorted(({'tag': r['tag_name'], 'at': r['published_at'], 'url': r['html_url']}
                           for r in json.loads(raw) if not r['prerelease'] and not r['draft']),
                          key=lambda r: r['at'], reverse=True)
        atom, feed = fetch('https://github.com/' + repo + '/releases.atom')
        latest, single = fetch(base + '/latest')
        tags = [entry.findtext(ATOM+'id').split('/')[-1] for entry in
                ElementTree.fromstring(atom).findall(ATOM+'entry')] if feed['status']==200 else []
        snapshot['repos'].append({'repo': repo, 'source': source, 'releases': releases,
            'interfaces': {'Atom feed': {'request': feed, 'tags': tags},
            'Latest release API': {'request': single, 'tags': [json.loads(latest)['tag_name']]
                                   if single['status']==200 else []}}})
    return snapshot


def evaluate(snapshot):
    rows = []
    for project in snapshot['repos']:
        releases = project['releases']
        days = list(dict.fromkeys(r['at'][:10] for r in releases))
        for depth in (0, 1, 3, 7, 14):
            if depth >= len(days):
                continue
            cutoff = days[depth]
            eligible = [r for r in releases if r['at'][:10] <= cutoff]
            reference = eligible[0]
            for name, surface in project['interfaces'].items():
                # Oracle metadata isolates candidate coverage from downstream reasoning.
                candidate = next((r for r in eligible if r['tag'] in surface['tags']), None)
                rows.append({'repo': project['repo'], 'cutoff': cutoff, 'depth': depth,
                    'interface': name, 'expected': reference['tag'], 'source': reference['url'],
                    'returned': candidate['tag'] if candidate else None,
                    'outcome': 'error' if surface['request']['status'] != 200 else
                    'hit' if candidate == reference else 'stale' if candidate else 'miss'})
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['capture', 'replay'])
    parser.add_argument('snapshot', type=Path)
    args = parser.parse_args()
    if args.command == 'capture':
        data = collect()
        with args.snapshot.open('x') as out:
            json.dump(data, out, indent=2)
    else:
        data = json.loads(args.snapshot.read_text())
    print(json.dumps(evaluate(data), indent=2))
