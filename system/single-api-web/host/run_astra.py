"""Run one Astra (gpt-6-astra) S11 single-agent slot for the 2026-11-27 two-group comparison.

User (via the "Astra idea-quality" session, relayed 11-27): "run one complete offline version and one new web version on S11" +
"run it with astra"; here: no third group ("skip C, just run A and B, let's start"); new novelty fields are counted, not enforced
("not mandatory, just count them").

usage: run_astra.py <offline|webdraft> <task_id>

  offline  : native_ours_astra_v1   = the namespace of the Opus 5.5 offline S11 batch (fresh262k run_ours.py, opus55): bwrap
             --unshare-net, model + frozen InsightPro via host unix sockets, web_search.py -> frozen local corpus; current prompt
             system/IdeaX/prompts/generation_api_top1.md (sha 3d563920...). Model gpt-6-astra instead of claude-opus-5-5.
  webdraft : native_ours_astra_web_v1 = same namespace + an HTTPS CONNECT proxy socket (web_proxy.py, egress logged in the native
             gate format, per-host spacing across runs); system copy IdeaX-s11-webdraft-20261127 with the draft prompt and the
             draft web_search.py (/home/liuhanzuo/paper-preview/idea-samples/opus_offline/prompt_draft); native validation unchanged.
Both: Codex window 1,050,000 / compaction 900,000 (the GPT runs' setting), turn budget 43200 s (as the Opus batch), xhigh,
model calls through the dedicated gateway 127.0.0.1:18740 (insightpro-gateway-astra-18740, atomic Responses delivery).
Slot record: STATE/<group>/S11/<task>/{status,result,launch}.json, provider-events.jsonl, run -> prepared run.
"""
from __future__ import annotations

import hashlib, json, os, shutil, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = HERE.parent
sys.path.insert(0, str(D / 'fresh_generation_20261121')); sys.path.insert(0, str(HERE))
import http_uds_proxy  # noqa: E402
import web_proxy       # noqa: E402

http_uds_proxy.API_PORT = 18740
http_uds_proxy.KEYS['gpt_6_astra'] = (Path('/mnt/einsia/aws01-nvme/liuhanzuo/.config/insightpro/gpt-evaluation-user-20261119.json'), 'api_key')
http_uds_proxy.HOSTED_MODEL['gpt_6_astra'] = 'gpt-6-astra'

PY = '/opt/dlami/nvme/data/autoresearch/liuhanzuo/IdeaX/benchmarks/ar-baselines-full38-astra-20261116/phases/offline-20261117/environments/cycleresearcher/venv/bin/python'
STATE = Path('/opt/dlami/nvme/data/autoresearch/liuhanzuo/IdeaX/benchmarks/ar-baselines-full38-astra-20261116/phases/offline-20261117/state/astra_s11_20261127')
GROUPS = {'offline': ('offline_current', D / 'native_ours_astra_v1'), 'webdraft': ('online_webdraft', D / 'native_ours_astra_web_v1')}
PREPARE = D / 'native_ours_qwen_v1/prepare.py'
MATERIAL_SOCKET = '/tmp/lj-ours-epoch-20261120/material.sock'
CTX, COMPACT, TURN_BUDGET = 1050000, 900000, 43200


def now(): return datetime.now(timezone.utc).isoformat()
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):
    try: return json.loads(Path(p).read_text())
    except Exception: return None
def save(path, value):
    path = Path(path); tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n'); tmp.replace(path)


def prepare_run(wrapper, ident, batch):
    sys.path.insert(0, str(wrapper)); os.chdir(wrapper)
    ns = {'__name__': 'astra_prepare', '__file__': str(PREPARE)}
    exec(compile(PREPARE.read_text(), str(PREPARE), 'exec'), ns)
    ns['BATCH'] = batch
    assert ns['MODEL'] == 'gpt-6-astra', ns['MODEL']
    task = next(t for t in ns['read'](ns['TASKS']) if t['id'] == ident)
    job = ns['single']([task])[0]
    return Path(job['run']), job, ns['S11']


def outcome(run):
    accepted = read(run / 'accepted/IDEAS.json')
    ideas = accepted if isinstance(accepted, list) else (accepted or {}).get('ideas')
    if ideas: return 'completed', None, ideas
    ver = read(run / 'verification.json') or {}; sess = read(run / 'session.json') or {}
    return 'failed', ver.get('reason') or ver.get('errors') or sess.get('error') or sess.get('status'), None


def run(group, ident):
    sub, wrapper = GROUPS[group]
    os.environ.update(OURS_CODEX_CONTEXT_WINDOW=str(CTX), OURS_CODEX_AUTO_COMPACT=str(COMPACT))   # prepare records the window
    out = STATE / sub / 'S11' / ident
    res = read(out / 'result.json')
    if res and res.get('status') == 'completed':
        print(json.dumps({'skip': 'completed result exists'})); return 0
    if out.exists(): out.rename(out.with_name(out.name + '.attempt-' + time.strftime('%Y%m%dT%H%M%S')))
    out.mkdir(parents=True)
    started = now()
    save(out / 'status.json', {'status': 'running', 'pid': os.getpid(), 'started_at': started, 'group': group, 'task': ident})
    run_dir, job, s11 = prepare_run(wrapper, ident, out / 'batch')
    os.symlink(run_dir, out / 'run')
    sock_dir = Path('/tmp') / ('fa-' + hashlib.sha256(str(out).encode()).hexdigest()[:16])
    if sock_dir.exists(): shutil.rmtree(sock_dir)
    sock_dir.mkdir(mode=0o755)
    model_srv = http_uds_proxy.serve(sock_dir / 'model.sock', 'gpt_6_astra', out / 'provider-events.jsonl')
    env = {k: v for k, v in os.environ.items() if not any(x in k.upper() for x in ('TOKEN', 'API_KEY', 'SECRET', 'PASSWORD'))}
    env.update(OURS_MODEL_SOCKET=str(sock_dir / 'model.sock'), OURS_MATERIAL_SOCKET=MATERIAL_SOCKET, PYTHONDONTWRITEBYTECODE='1',
               PYTHONPATH=os.pathsep.join(x for x in (str(D / 'fresh_generation_20261121/ours_site'), env.get('PYTHONPATH', '')) if x),
               OURS_CODEX_CONTEXT_WINDOW=str(CTX), OURS_CODEX_AUTO_COMPACT=str(COMPACT), OURS_TURN_BUDGET_SECONDS=str(TURN_BUDGET))
    web_srv = None
    if group == 'webdraft':
        web_srv = web_proxy.serve(sock_dir / 'web.sock', run_dir / 'gate/egress.log')
        env['OURS_WEB_SOCKET'] = str(sock_dir / 'web.sock')
    argv = [PY, '-B', 'native_worker.py', '--system', 'S11', 'single', '--run', str(run_dir)]
    save(out / 'launch.json', {'argv': argv, 'cwd': str(wrapper), 'job': job, 'group': group, 'system_dir': str(s11),
                               'prompt_sha256': sha(Path(s11) / 'prompts/generation_api_top1.md'),
                               'web_search_sha256': sha(run_dir / 'work/tools/web_search.py'), 'gateway': '127.0.0.1:18740',
                               'codex_window': CTX, 'codex_auto_compact': COMPACT, 'turn_budget_seconds': TURN_BUDGET})
    t0 = time.monotonic()
    with (out / 'stdout.log').open('wb') as so, (out / 'stderr.log').open('wb') as se:
        code = subprocess.run(argv, cwd=str(wrapper), env=env, stdout=so, stderr=se).returncode
    for s in (model_srv, web_srv):
        if s: s.shutdown(); s.server_close()
    shutil.rmtree(sock_dir, ignore_errors=True)
    status, reason, ideas = outcome(run_dir)
    events = [json.loads(l) for l in (out / 'provider-events.jsonl').read_text().splitlines()] if (out / 'provider-events.jsonl').exists() else []
    result = {'status': status, 'exit_code': code, 'started_at': started, 'finished_at': now(),
              'elapsed_seconds': round(time.monotonic() - t0, 1), 'group': group, 'model': 'gpt-6-astra', 'system': 'S11',
              'task': ident, 'terminal_reason': reason, 'ideas': ideas, 'run_dir': str(run_dir),
              'usage': {'calls': sum(e.get('event') == 'attempt_end' for e in events),
                        'accepted_calls': sum(e.get('classification') == 'accepted' for e in events)}}
    save(out / 'result.json', result)
    save(out / 'status.json', dict(read(out / 'status.json') or {}, status=status, finished_at=result['finished_at']))
    print(json.dumps({k: result[k] for k in ('status', 'exit_code', 'elapsed_seconds', 'terminal_reason')}, ensure_ascii=False, default=str))
    return 0 if status == 'completed' else 1


if __name__ == '__main__':
    sys.exit(run(*sys.argv[1:3]))
