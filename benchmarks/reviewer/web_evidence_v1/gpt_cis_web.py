"""web-evidence-v1 GPT (Astra) C/I/S for one bound card, run inside the unchanged offline isolation launcher (two phases).
Same frozen scoring runtime, model transport and stage guard as qwen_dual_judging_v1/gpt_cis.py; only the evidence step is
collect_web.collect (see its docstring). Phase 'plan' stops after writing web_request.json; phase 'finish' (after the host wrote
web_results.json) builds the packet, runs the unchanged reviewer with the web output contract and writes result.json."""
from pathlib import Path
import sys, json, hashlib, argparse, os
from datetime import datetime, timezone
P = Path('/opt/dlami/nvme/data/autoresearch/liuhanzuo/IdeaX/benchmarks/ar-baselines-full38-astra-20261116/phases/offline-20261117')
HERE = Path(__file__).resolve().parent
def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def asset(p): return {'path': str(p), 'sha256': sha(p)}
def now(): return datetime.now(timezone.utc).isoformat()
def save(p, v):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True); t = p.with_suffix('.tmp')
    t.write_text(json.dumps(v, ensure_ascii=False, indent=2) + '\n'); t.replace(p)
sys.path[:0] = [str(P/'scoring')]
import runtime as original
sys.path.insert(0, str(HERE.parent.parent/'judging_independent_pools_v1')); sys.path.insert(0, str(HERE.parent))
from gpt_stage_guard import before_stage_attempt as before_attempt
sys.path.insert(0, str(HERE))
import collect_web
native_call = original.E.model_call
def guarded_call(judge, prompt, packet, attempt):
    before_attempt(attempt, judge)
    return native_call(judge, prompt, packet, attempt)
original.E.model_call = guarded_call


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--job', required=True); ap.add_argument('--phase', choices=['plan', 'finish'], required=True)
    a = ap.parse_args(); job = read(a.job)
    assert os.environ.get('INSIGHTPRO_OFFLINE_ENFORCED') == '1'; original.verify_sources()
    out = Path(job['shared']); ident = job['ident']; E = original.E
    E.ROOT = out; E.MODELS = {'astra': 'gpt-6-astra'}
    binding = read(out/'input_binding.json'); assert binding['generation_model'] == job['generation_model']
    status = collect_web.collect(E, ident)
    save(out/'phase.json', {'at': now(), 'phase': a.phase, 'evidence': status})
    if status == 'needs_web' or a.phase == 'plan':
        return
    E.score(ident, 'astra')
    assessment = out/'reviews'/ident/'astra/assessment.json'; value = read(assessment); packet = read(out/'evidence'/ident/'packet.json')
    E.validate_review(value, packet)
    acq = read(out/'evidence'/ident/'acquisition.json')
    save(Path(job['output'])/'result.json', {'at': now(), 'status': 'completed', 'protocol': collect_web.PROTOCOL,
        'generation_model': job['generation_model'], 'method': job['method'], 'domain': job['domain'], 'slot': job['slot'],
        'judge': 'astra', 'model': 'gpt-6-astra', 'effort': 'xhigh',
        'C': value['N']['score'], 'I': value['I']['score'], 'S': value['S']['score'],
        'cis_status': {d: value[d]['status'] for d in ('N', 'I', 'S')},
        'web_candidates': acq['web_candidate_count'], 'web_ids': acq['selection']['web_ids'],
        'later_public_work': len(acq['later_public_work']),
        'assessment': asset(assessment), 'receipt': asset(out/'reviews'/ident/'astra/receipt.json'),
        'proposal_sha256': binding['proposal']['sha256'], 'frozen_packet': asset(out/'evidence'/ident/'packet.json'), 'repetitions': 1})


if __name__ == '__main__':
    main()
