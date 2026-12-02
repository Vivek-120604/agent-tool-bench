"""Render an offline-readable report from versioned observations."""
from collections import Counter
from html import escape
from pathlib import Path
import json
from release_eval import evaluate

def link(url, label):
    return f'<a href="{escape(url, quote=True)}">{escape(label)}</a>'

def render(snapshot, funding):
    rows = evaluate(snapshot)
    pairs = {}
    for row in rows:
        pairs.setdefault((row['repo'],row['cutoff']), {})[row['interface']] = row
    table = []
    for (repo, cutoff), pair in pairs.items():
        first = pair['Atom feed']
        cells = [escape(repo), cutoff, link(first['source'],first['expected'])]
        for name in ('Atom feed','Latest release API'):
            result = pair[name]
            cells.append(escape(result['outcome'] + (' · '+result['returned'] if result['returned'] else '')))
        table.append('<tr>'+''.join('<td>'+cell+'</td>' for cell in cells)+'</tr>')
    metrics = Counter(r['interface'] for r in rows if r['outcome']=='hit')
    news = ''.join('<tr><td>'+escape(r['question'])+'</td><td>'+escape(r['answer'])+'</td><td>'+
                   link(r['url'],str(r['rank']))+'</td></tr>' for r in funding)
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Agent Tool Bench | Evidence explorer</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f6f5ef;color:#182d28;font:16px/1.55 Inter,system-ui,sans-serif}}main,nav{{max-width:1050px;margin:auto;padding:24px}}header{{border-bottom:1px solid #b9c9bd}}nav{{display:flex;justify-content:space-between;gap:12px}}a{{color:#006b55}}h1{{font:clamp(42px,7vw,78px)/1.02 Georgia,serif;max-width:830px;margin:48px 0 20px}}h2{{font:34px/1.2 Georgia,serif;margin:44px 0 12px}}p{{max-width:740px}}section{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{padding:11px;text-align:left;border-bottom:1px solid #ccd6ca}}th{{background:#e5ede2}}strong{{font-weight:700}}details{{margin:18px 0}}footer{{margin:36px 0}}select{{font:inherit;padding:5px}}</style>
<header><nav><b>Agent Tool Bench</b><a href="evidence/index.html">Evidence retrieval study</a><a href="https://github.com/Vivek-120604/agent-tool-bench">Code and reproduction</a></nav></header><main>
<h1>Which tool can answer an as-of question?</h1>
<p>For an agent researching a software release, the latest version today can be the wrong answer. We tested whether two public GitHub interfaces supplied the release an agent needed for a specified date.</p>
<h2>Release discovery</h2><p>The Atom feed contained the reference release in <strong>{metrics['Atom feed']} of {len(pairs)}</strong> cases. The latest-release API contained it in <strong>{metrics['Latest release API']} of {len(pairs)}</strong>. Each interface was fetched once per repository. Cases reuse those responses.</p>
<details><summary>How the cases are scored</summary><p>For each repository, take up to 40 release records, exclude drafts and releases flagged as prereleases, then sort by publication time. Select the newest distinct release date and the dates 1, 3, 7 and 14 positions earlier when available. For each cutoff, the reference is the last eligible publication through that UTC day. Releases are repository-wide and can include multiple packages.</p>
<p>Using reference timestamps, select the newest eligible tag present in each interface response. This measures candidate coverage with ideal downstream selection. Hit means exact tag, stale means an older eligible tag, miss means no eligible candidate, and error means the request failed. GitHub supplies both the reference and the tested interfaces. Capture began {escape(snapshot['at'])}.</p></details>
<label>Repository <select id="repo"><option>All</option>{''.join('<option>'+escape(p['repo'])+'</option>' for p in snapshot['repos'])}</select></label>
<section><table><thead><tr><th>Repository</th><th>As of (UTC)</th><th>Reference release</th><th>Atom feed</th><th>Latest API</th></tr></thead><tbody id="cases">{''.join(table)}</tbody></table></section>
<h2>Company funding search</h2><p>In a separate TinyFish pilot, the reference amount appeared in the first result for {sum(r['rank']==1 for r in funding)} of {len(funding)} questions and in the first five for {sum(r['rank']<=5 for r in funding)}. These were the first five questions in the Openbenchmarks public sample. A text match can occur even when a snippet discusses another event. Click a rank to inspect its linked source.</p>
<section><table><thead><tr><th>Question</th><th>Reference amount</th><th>First matching rank</th></tr></thead><tbody>{news}</tbody></table></section>
<footer>Independent project. Funding questions and reference answers from the <a href="https://huggingface.co/datasets/openbenchmarks/OB-Company-News">Openbenchmarks public dataset</a>.</footer></main>
<script>document.querySelector('#repo').onchange=e=>{{for(const row of document.querySelectorAll('#cases tr'))row.hidden=e.target.value!=='All'&&row.cells[0].textContent!==e.target.value}}</script></html>'''

if __name__=='__main__':
    root=Path(__file__).resolve().parent
    (root/'public/index.html').write_text(render(json.loads((root/'snapshots/releases.json').read_text()),
                                              json.loads((root/'snapshots/funding.json').read_text())))
