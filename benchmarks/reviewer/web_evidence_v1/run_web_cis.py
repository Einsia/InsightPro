"""Host driver for web-evidence-v1 Astra CIS re-scoring of the Astra S11 cards (2026-11-29).

Request: Astra idea-quality session relaying the user ("you can score A+B with Astra, using our new web prompt"); spec
/home/liuhanzuo/paper-preview/idea-samples/opus_offline/judge_prompts/web_v1/SPEC.md; sandbox side in
qwen_dual_judging_v1/web_evidence_v1/ (collect_web.py docstring explains the adaptation to the offline raw-corpus protocol).

Per card (items/<model>/S11/<task>/cis_web_v1/, next to the untouched cis/):
  1. copy the frozen CIS input + binding, write a web manifest and score_prompt.md (= old prompt + the web: contract line);
  2. sandbox phase 'plan' (unchanged offline launcher: no network, model bridge only): planner + library search -> web_request.json;
  3. host: run the 3-4 public queries (arXiv through the shared host slot, OpenAlex with the host-side keys; one attempt each,
     failures/429 recorded, never retried), build candidates (8 per query, dedup by id and normalized title), mark in_library
     from the frozen corpus (arXiv alias or exact normalized title), and apply the date rule: anything first public after the
     card's generation (run finished_at; same calendar day counts as after when only a date is known; no date = not shown)
     goes to later_public_work and is hidden from selector and reviewer -> web_results.json;
  4. sandbox phase 'finish': selector, packet, unchanged reviewer -> cis_web_v1/score-astra/result.json.
Old CIS results are never touched. Keys are read from their files inside this process only and never logged.
usage: run_web_cis.py card A|B <task>   |   batch [--groups A,B] [--concurrency N] [--limit M]   |   collect"""
import argparse, fcntl, json, os, re, shutil, subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASTRA = HERE.parent
sys.path.insert(0, str(ASTRA))
import web_proxy                      # reserve(), OpenAlex key files and shared budget file (same as the B generation)
from arxiv_slot import wait_slot      # shared export.arxiv.org slot (3.5 s) for every process on this host
C = Path('/home/liuhanzuo/insightpro-vllm-tp8-20261119/qwen_dual_judging_v1')
J = C.parent/'judging_independent_pools_v1'
sys.path.insert(0, str(C))
from qcommon import P, Q, B, read, save, verify_item
sys.path.insert(0, str(C/'web_evidence_v1')); sys.path.insert(0, str(P/'scoring'))
import collect_web
GROUPS = {'A': ('astra_s11_offline', 'offline_current'), 'B': ('astra_s11_webdraft', 'online_webdraft')}
GEN_STATE = P/'state/astra_s11_20261127'
SOCK = read(P/'state/model_gateway_launch.json')['socket']
LOG = HERE/'web_cis.log'
UA = {'User-Agent': 'IdeaX-research/1.0 (source verification)'}
PAUSE = {'until': 0.0}; PLOCK = threading.Lock()
def _resume_pause():
    """A restarted driver keeps an arXiv 429 pause that is still running (last '429' line in the log + 15 min)."""
    import calendar
    try: last = [l for l in (Path(__file__).resolve().parent/'web_cis.log').read_text().splitlines() if 'arXiv 429' in l][-1]
    except (OSError, IndexError): return
    PAUSE['until'] = calendar.timegm(time.strptime(last.split()[0], '%Y-%m-%dT%H:%M:%SZ')) + 900
_resume_pause()
ATOM = {'a': 'http://www.w3.org/2005/Atom', 'x': 'http://arxiv.org/schemas/atom'}


def log(m):
    with LOG.open('a') as f: f.write(time.strftime('%Y-%m-%dT%H:%M:%SZ ', time.gmtime()) + m + '\n')


def norm_title(t): return ' '.join(re.sub(r'[^0-9a-z]+', ' ', (t or '').lower()).split())


# ---------------- frozen corpus lookup (read-only) ----------------
_TITLES = None; _TLOCK = threading.Lock()
def corpus_titles():
    global _TITLES
    with _TLOCK:
        if _TITLES is None:
            import sqlite3
            con = sqlite3.connect(f'file:{P}/inputs/corpus/corpus.sqlite?mode=ro', uri=True)
            _TITLES = {'title': {}, 'arxiv': {}}
            for pid, title in con.execute('select paper_id, title from papers'): _TITLES['title'].setdefault(norm_title(title), str(pid))
            for alias, pid in con.execute("select alias, paper_id from aliases where kind='arxiv'"): _TITLES['arxiv'][alias.lower()] = str(pid)
            con.close()
    return _TITLES


# ---------------- public search (host side) ----------------
def arxiv_search(q, sort, limit=8, mode='all'):
    raw = bool(re.search(r'\b(ti|abs|au|all|cat):|\bAND\b|\bOR\b', q))
    sq = q if raw else (' AND ' if mode == 'all' else ' OR ').join(f'all:{t}' for t in re.findall(r'"[^"]+"|\S+', q))
    url = 'https://export.arxiv.org/api/query?' + urllib.parse.urlencode({'search_query': sq, 'start': 0, 'max_results': limit,
          'sortBy': 'submittedDate' if sort == 'date' else 'relevance', 'sortOrder': 'descending'})
    while True:                       # 11-29 10:4x: re-check the 429 pause AFTER the slot wait; a slot reserved before the pause
        with PLOCK: wait = PAUSE['until'] - time.time()   # started is given up (no request sent) and the query waits it out
        if wait > 0: time.sleep(min(wait, 30)); continue
        if not wait_slot(max_wait=900): return {'status': 'queue_full', 'rows': [], 'url': url}
        with PLOCK: paused = PAUSE['until'] > time.time()
        if not paused: break
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r: body = r.read()
    except urllib.error.HTTPError as e:
        if e.code == 429:
            with PLOCK: PAUSE['until'] = time.time() + 900
            log('arXiv 429 -> pausing new arXiv queries for 15 min')
        return {'status': f'http_{e.code}', 'rows': [], 'url': url}
    except Exception as exc:
        return {'status': 'error', 'error': f'{type(exc).__name__}: {str(exc)[:160]}', 'rows': [], 'url': url}
    root = ET.fromstring(body); text = lambda e, p: ' '.join((e.findtext(p, '', ATOM) or '').split()); rows = []
    for e in root.findall('a:entry', ATOM):
        m = re.search(r'arxiv\.org/abs/([^v\s]+?)(v\d+)?$', text(e, 'a:id'))
        if not m: continue
        rows.append({'id': 'web:arxiv:' + m[1], 'source': 'arxiv', 'title': text(e, 'a:title'),
                     'authors': [text(a, 'a:name') for a in e.findall('a:author', ATOM)][:6],
                     'first_public': text(e, 'a:published'), 'venue': text(e, 'x:journal_ref') or 'arXiv',
                     'url': 'https://arxiv.org/abs/' + m[1], 'abstract': text(e, 'a:summary')[:1200], 'arxiv': m[1]})
    total = root.findtext('{http://a9.com/-/spec/opensearch/1.1/}totalResults')
    return {'status': 'ok', 'rows': rows, 'total': total, 'url': url}


def openalex_search(q, sort, limit=8):
    params = [('search', q), ('per-page', str(limit))] + ([('sort', 'publication_date:desc')] if sort == 'date' else [])
    shown = 'https://api.openalex.org/works?' + urllib.parse.urlencode(params)       # logged without the key
    try: budget = json.loads(web_proxy.BUDGET_FILE.read_text())
    except (OSError, ValueError): budget = {}
    keys = [i for i, f in enumerate(web_proxy.OPENALEX_KEY_FILES) if f.exists()]
    keys.sort(key=lambda i: -float((budget.get(str(i)) or {}).get('remaining_usd') or 1))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({})); status = None; body = b''
    for n, i in enumerate(keys):
        w = web_proxy.reserve('api.openalex.org')
        if w is None: return {'status': 'queue_full', 'rows': [], 'url': shown}
        time.sleep(w)
        url = shown + '&' + urllib.parse.urlencode({'api_key': web_proxy.OPENALEX_KEY_FILES[i].read_text().strip()})
        try:
            r = opener.open(urllib.request.Request(url, headers=UA), timeout=60); status, headers, body = r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            status, headers, body = e.code, e.headers, e.read()
        except Exception as exc:
            return {'status': 'error', 'error': type(exc).__name__, 'rows': [], 'url': shown}
        rem = headers.get('x-ratelimit-remaining-usd')
        budget[str(i)] = {'at': time.strftime('%F %T'), 'status': status, 'remaining_usd': rem if rem is not None else (0 if status == 429 else None),
                          'reset_seconds': headers.get('x-ratelimit-reset')}
        if status != 429 or n == len(keys) - 1: break
    try:
        tmp = web_proxy.BUDGET_FILE.with_suffix('.tmpweb%d' % threading.get_ident()); tmp.write_text(json.dumps(budget)); tmp.replace(web_proxy.BUDGET_FILE)
    except OSError: pass
    if status != 200: return {'status': f'http_{status}', 'rows': [], 'url': shown}
    data = json.loads(body); rows = []
    for x in data.get('results', []):
        inv = x.get('abstract_inverted_index') or {}; words = sorted((k, w) for w, idx in inv.items() for k in idx)
        loc = x.get('primary_location') or {}; doi = (x.get('doi') or '').replace('https://doi.org/', '').lower()
        m = re.match(r'10\.48550/arxiv\.(.+)$', doi)
        wid = 'web:arxiv:' + m[1] if m else ('web:doi:' + doi if doi else 'web:openalex:' + str(x.get('id', '')).rsplit('/', 1)[-1])
        rows.append({'id': wid, 'source': 'openalex', 'title': x.get('display_name'),
                     'authors': [((a.get('author') or {}).get('display_name')) for a in (x.get('authorships') or [])][:6],
                     'first_public': x.get('publication_date'), 'venue': (loc.get('source') or {}).get('display_name'),
                     'url': loc.get('landing_page_url') or x.get('doi') or x.get('id'), 'abstract': ' '.join(w for _, w in words)[:1200],
                     'arxiv': m[1] if m else None})
    return {'status': 'ok', 'rows': rows, 'total': data.get('meta', {}).get('count'), 'url': shown}


def is_later(first_public, gen_iso):
    """True when the work cannot be shown to predate the card (the spec's date rule)."""
    if not first_public: return True
    if len(first_public) > 10: return first_public.replace('Z', '+00:00') > gen_iso
    return first_public >= gen_iso[:10]          # date only: same calendar day counts as after


def web_phase(dst, ident, gen_iso):
    edir = dst/'evidence'/ident; req_path = edir/'web_request.json'; req = read(req_path)
    titles = corpus_titles(); queries = []; seen = {}; seen_titles = {}; later = []; dups = 0
    for qi, wq in enumerate(req['web_queries']):
        res = (arxiv_search if wq['source'] == 'arxiv' else openalex_search)(wq['q'], wq['sort']); modes = ['all']
        # 11-29 user "add a fallback, then run everything": like the library search, an arXiv query with < 3 hits (every term ANDed) is asked once more
        # with the terms ORed; new rows fill up to 8. One extra arXiv request, never more.
        if wq['source'] == 'arxiv' and res['status'] == 'ok' and len(res['rows']) < 3 and len(re.findall(r'"[^"]+"|\S+', wq['q'])) > 1:
            any_res = arxiv_search(wq['q'], wq['sort'], mode='any'); modes.append('any')
            have = {r['id'] for r in res['rows']}
            res = {**res, 'rows': res['rows'] + [r for r in any_res['rows'] if r['id'] not in have][:8 - len(res['rows'])],
                   'any_status': any_res['status'], 'any_total': any_res.get('total'), 'any_url': any_res['url']}
        ids = []
        for row in res['rows']:
            row['query_index'] = qi
            nt = norm_title(row['title'])
            if row['id'] in seen or (nt and nt in seen_titles): dups += 1; continue
            lib = titles['arxiv'].get((row.get('arxiv') or '').lower()) or titles['title'].get(nt)
            row['in_library'] = bool(lib); row['library_paper_id'] = lib
            if is_later(row.get('first_public'), gen_iso):
                later.append({k: row.get(k) for k in ('id', 'title', 'first_public', 'url', 'query_index')}); continue
            seen[row['id']] = row; seen_titles[nt] = row['id']; ids.append(row['id'])
        queries.append({**wq, 'status': res['status'], 'error': res.get('error'), 'total': res.get('total'), 'returned': len(res['rows']),
                        'modes': modes, 'any_status': res.get('any_status'), 'any_total': res.get('any_total'),
                        'kept_ids': ids, 'request_url': res['url'], 'any_request_url': res.get('any_url')})
    out = {'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'request_sha256': collect_web_sha(req_path),
           'generation_finished_at': gen_iso, 'queries': queries, 'candidates': [{k: v for k, v in r.items() if k != 'arxiv'} for r in seen.values()],
           'later_public_work': later, 'duplicates_dropped': dups,
           'date_rule': 'first public after the card generation (run finished_at) -> hidden; date-only same day counts as after; no date -> hidden'}
    save(edir/'web_results.json', out)
    return out


def collect_web_sha(p):
    import hashlib
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# ---------------- per card ----------------
def card(group, task):
    model, gdir = GROUPS[group]; item = Q/'items'/model/'S11'/task; src = item/'cis'; dst = item/'cis_web_v1'
    out = dst/'score-astra'
    if (out/'result.json').exists(): return 'done'
    binding = read(item/'binding.json'); verify_item(binding)
    idents = [p.stem for p in (src/'inputs').glob('*.json')]; assert len(idents) == 1, idents; ident = idents[0]
    gen = read(GEN_STATE/gdir/'S11'/task/'result.json'); assert gen['status'] == 'completed'; gen_iso = gen['finished_at']
    (dst/'inputs').mkdir(parents=True, exist_ok=True)
    for rel in (f'inputs/{ident}.json', 'input_binding.json'):
        if (dst/rel).exists(): assert (dst/rel).read_bytes() == (src/rel).read_bytes(), rel
        else: shutil.copyfile(src/rel, dst/rel)
    prompt = collect_web.web_score_prompt((src/'score_prompt.md').read_text())
    if (dst/'score_prompt.md').exists(): assert (dst/'score_prompt.md').read_text() == prompt
    else: (dst/'score_prompt.md').write_text(prompt)
    man = {**read(src/'manifest.json'), 'evidence_protocol': collect_web.PROTOCOL, 'base_protocol': 'offline-common-raw-evidence-v1',
           'web_sources': ['arxiv', 'openalex'], 'old_cis': str(src)}
    if not (dst/'manifest.json').exists(): save(dst/'manifest.json', man)
    job = {'key': f'{model}__S11__{task}__CIS_WEB__astra', 'kind': 'qwen_cis_web', 'judge': 'astra', 'model': 'gpt-6-astra',
           'generation_model': model, 'method': 'S11', 'domain': task.rsplit('__', 1)[0], 'slot': task.rsplit('__', 1)[1].lstrip('0'),
           'binding': str(item/'binding.json'), 'shared': str(dst), 'ident': ident, 'output': str(out)}
    save(dst/'web_job.json', job)
    edir = dst/'evidence'/ident
    def sandbox(phase):
        cmd = ['/usr/bin/python3', str(P/'runtime/offline_exec.py'), '--output', str(dst), '--model-socket', SOCK,
               '--read-only', str(C), '--read-only', str(J), '--read-only', str(P/'scoring'), '--',
               str(B/'state/venv_scoring/bin/python'), str(C/'web_evidence_v1/gpt_cis_web.py'), '--job', str(dst/'web_job.json'), '--phase', phase]
        with (dst/f'sandbox-{phase}.log').open('ab') as f: rc = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT).returncode
        if rc: raise RuntimeError(f'sandbox {phase} exit {rc} (see {dst}/sandbox-{phase}.log)')
    if not (edir/'receipt.json').exists():
        if not (edir/'web_results.json').exists():
            if not (edir/'web_request.json').exists(): sandbox('plan')
            w = web_phase(dst, ident, gen_iso)
            log(f'{group} {task}: web {sum(q["status"]=="ok" for q in w["queries"])}/{len(w["queries"])} queries ok, '
                f'{len(w["candidates"])} candidates, {len(w["later_public_work"])} later_public_work')
    sandbox('finish')
    r = read(out/'result.json'); log(f'{group} {task}: done C/I/S {r["C"]}/{r["I"]}/{r["S"]} web_ids {len(r["web_ids"])}')
    return 'done'


def card_cost(group, task):
    """List-price USD of every Astra call made for this card's web CIS (all attempts): $10/M input, $50/M output (gpt-6-astra)."""
    usd = 0.0
    for f in (Q/'items'/GROUPS[group][0]/'S11'/task/'cis_web_v1').glob('**/call_receipt.json'):
        u = read(f).get('usage') or {}
        usd += (u.get('prompt_tokens') or 0) * 1e-5 + (u.get('completion_tokens') or 0) * 5e-5
    return usd


def tasks(groups):
    for g in groups:
        model, gdir = GROUPS[g]
        for d in sorted((Q/'items'/model/'S11').iterdir()):
            if (d/'binding.json').exists() and (d/'cis'/'inputs').exists(): yield g, d.name


def collect():
    rows = []
    old = {(r['group'], r['domain'], int(r['slot'])): r for r in read(ASTRA/'scores/scores.json')}
    for g in GROUPS:
        model, gdir = GROUPS[g]
        for d in sorted((Q/'items'/model/'S11').iterdir()):
            res = d/'cis_web_v1/score-astra/result.json'
            if not res.exists(): continue
            r = read(res); dom, slot = d.name.rsplit('__', 1); o = old.get((gdir, dom, int(slot)), {})
            rows.append({'group': gdir, 'domain': dom, 'slot': int(slot), 'protocol': collect_web.PROTOCOL,
                         'astra_web': {'C': r['C'], 'I': r['I'], 'S': r['S'], 'cis_status': r['cis_status']},
                         'astra_old': {k: (o.get('astra') or {}).get(k) for k in ('C', 'I', 'S', 'N')},
                         'web_candidates': r['web_candidates'], 'web_ids': r['web_ids'], 'later_public_work': r['later_public_work'],
                         'result': str(res)})
    save(ASTRA/'scores/scores_web.json', rows)
    print(json.dumps({'rows': len(rows), 'path': str(ASTRA/'scores/scores_web.json')}))


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('card'); c.add_argument('group', choices=list(GROUPS)); c.add_argument('task')
    b = sub.add_parser('batch'); b.add_argument('--groups', default='A,B'); b.add_argument('--concurrency', type=int, default=8); b.add_argument('--limit', type=int); b.add_argument('--cost-cap', type=float, default=800.0)
    sub.add_parser('collect')
    a = ap.parse_args()
    if a.cmd == 'card': print(card(a.group, a.task)); return
    if a.cmd == 'collect': collect(); return
    lists = [list(tasks([g])) for g in a.groups.split(',')]            # interleave A/B so partial results stay balanced
    todo = [x for row in __import__('itertools').zip_longest(*lists) for x in row if x][:a.limit]
    log(f'batch start: {len(todo)} cards, concurrency {a.concurrency}, cost cap ${a.cost_cap:.0f} projected over {len(todo)} cards')
    state = {'spent': 0.0, 'done': 0, 'stop': False}; lock = threading.Lock()
    def one(gt):
        with lock:
            if state['stop']: return gt, 'paused'
        try: status = card(*gt)
        except Exception as exc: log(f'{gt[0]} {gt[1]}: FAILED {type(exc).__name__}: {str(exc)[:200]}'); return gt, 'failed'
        usd = card_cost(*gt)
        with lock:
            state['spent'] += usd; state['done'] += 1; projected = state['spent'] / state['done'] * len(todo)
            if state['done'] % 10 == 0: log(f'cost: {state["done"]} cards ${state["spent"]:.0f}, projected ${projected:.0f}')
            if state['done'] >= 20 and projected > a.cost_cap and not state['stop']:
                state['stop'] = True; log(f'COST_PAUSE: projected ${projected:.0f} > ${a.cost_cap:.0f}; no new cards (running ones finish)')
        return gt, status
    with ThreadPoolExecutor(a.concurrency) as pool: results = list(pool.map(one, todo))
    log('batch end: ' + json.dumps({s: sum(1 for _, x in results if x == s) for s in {x for _, x in results}}))
    collect()


if __name__ == '__main__':
    main()
