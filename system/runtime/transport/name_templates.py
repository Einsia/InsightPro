"""Name the anchors mined from a cutoff library inside the isolated workspace, producing D* templates.

  python3 tools/iso/name_templates.py --sandbox sandbox/jul --cutoff 2026-07 [--workers 6] [--model opus]

Steps
  1. Re-mine the anchors from the sandbox's own lit.db (mine_templates.py --db <sandbox library>), producing the
     anchors and the naming prompts
  2. Create a run directory sandbox/<name>/runs/name-<timestamp>: the workspace holds only the sandbox library,
     the full texts that passed the scan, and the tools
  3. One agent per anchor writes /work/out/named_<i>.json in isolation; the prompt gives the path directly, so the
     agent does not have to look for it
  4. Before the run, scan the workspace and every prompt; after it, audit the sessions and scan the outputs. Only if
     everything is clean are the results installed into sandbox/<name>/templates/, after moving the old
     named_*.json to archive/
"""
import argparse, glob, json, os, shutil, subprocess, sys, time, uuid
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import isolate as I                                    # noqa: E402

ENV_NOTE = """

## Environment (isolated workspace; this task has no network and no WebSearch / WebFetch)

- Library: `sqlite3 /work/lit.db`, containing only works before {CUTOFF}. Tables works (work_id, title, earliest, abstract),
  contributions (contrib_id, work_id, operator, delta ...), slots (contrib_id, slot, work_id, raw ...)
- Full texts: `/work/fetched/<work ID>.txt` (not every work has one)
- Whether an empty cell "has already been done" can only be judged from the library and the full texts: write what you
  searched for, what you found and what you did not find into why_empty / how_to_check.
  If the library does not contain it, do not conclude from memory that "someone has already done it".
- Output file: `/work/out/named_{I}.json`, with `template_id` set to `"{TID}"`. After writing, validate it once with python3 json.load.
"""

REQUIRED = ('template_id', 'generic_name', 'domain_variants', 'transferability', 'operator',
            'slots', 'empty_cells', 'filled_cells', 'examples')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sandbox', required=True)
    ap.add_argument('--cutoff', required=True, help='YYYY-MM')
    ap.add_argument('--workers', type=int, default=6)
    ap.add_argument('--model', default='opus')
    ap.add_argument('--run', default=None, help='resume an existing run directory (only fill in missing outputs)')
    a = ap.parse_args()
    sb = os.path.abspath(a.sandbox)
    name = os.path.basename(sb)
    db = f'{sb}/lit.db'
    M = I.Markers(f'{I.ROOT}/lit.db', db, a.cutoff)

    if a.run:
        run = os.path.abspath(a.run)
    else:
        run = f'{sb}/runs/name-{time.strftime("%Y%m%d-%H%M")}'
        os.makedirs(run)
        subprocess.run([sys.executable, f'{I.ROOT}/tools/mine_templates.py', '--db', db, '--out', f'{run}/mined'],
                       check=True, stdout=subprocess.DEVNULL)
        rep = I.prepare(run, db, M)
        print(f"Workspace: kept {rep['fetched_kept']} full texts, dropped {len(rep['fetched_dropped'])} (post-cutoff markers)")
    tag = f'{name}-{os.path.basename(run)}'
    n = len(glob.glob(f'{run}/mined/prompt_name_*.md'))
    jobs = []
    for i in range(n):
        tid = f'D{i:02d}'
        p = open(f'{run}/mined/prompt_name_{i}.md').read() + ENV_NOTE.replace('{CUTOFF}', a.cutoff) \
            .replace('{I}', str(i)).replace('{TID}', tid)
        jobs.append((i, tid, f'name-{i:02d}', p))

    hard, soft = I.preflight(run, M, [(j[2], j[3]) for j in jobs])
    hard_mined = I.scan_paths([f'{run}/mined'], M)
    hard_mined = {f: M.hard(h) for f, h in hard_mined.items()}
    hard.update({f: h for f, h in hard_mined.items() if h})
    if hard:
        print('Pre-run scan found post-cutoff markers; stopping:')
        for f, h in hard.items():
            print('  ', f, h[:5])
        sys.exit(2)
    print(f'Pre-run scan: the workspace and all {len(jobs)} prompts are free of post-cutoff markers' + (f' ({len(soft)} hint-level hits, see preflight.json)' if soft else ''))

    spent = [0.0]

    def one(job):
        i, tid, agent, prompt = job
        out = f'{run}/work/out/named_{i}.json'
        if os.path.exists(out):
            try:
                json.load(open(out))
                return f'{agent} output already exists, skipping'
            except Exception:
                pass
        r = I.run_claude(run, tag, agent, prompt, str(uuid.uuid4()), model=a.model, timeout=2700)
        spent[0] += r['cost']
        ok = os.path.exists(out)
        return f"{agent} {'ok ' if ok else 'FAIL'} ${r['cost']:.2f} {r['tail'][-60:]!r}"

    with I.Gate(run, [j[2] for j in jobs]):
        with ThreadPoolExecutor(a.workers) as ex:
            for msg in ex.map(one, jobs):
                print('  ' + msg, flush=True)
    print(f'Naming cost ${spent[0]:.2f}')

    # Audit sessions + scan outputs + validate fields
    rep = I.audit(run, tag, [j[2] for j in jobs], M)
    dirty = {k: v for k, v in rep.items() if not v['clean']}
    outs = sorted(glob.glob(f'{run}/work/out/named_*.json'))
    leak = {f: M.hard(h) for f, h in I.scan_paths(outs, M).items()}
    leak = {f: h for f, h in leak.items() if h}
    bad = []
    for f in outs:
        try:
            d = json.load(open(f))
            miss = [k for k in REQUIRED if not d.get(k)]
            if miss:
                bad.append((f, f'missing fields {miss}'))
        except Exception as e:
            bad.append((f, f'JSON parse failed {e}'))
    print(f'Outputs {len(outs)}/{len(jobs)}; sessions failing audit {len(dirty)}; outputs with post-cutoff markers {len(leak)}; outputs with incomplete fields {len(bad)}')
    for k, v in dirty.items():
        print('  session', k, v['n_leaks'], v['leaks'][:3], v['egress_denied'][:3])
    for f, h in leak.items():
        print('  output', os.path.basename(f), h[:5])
    for f, why in bad:
        print('  output', os.path.basename(f), why)
    if dirty or leak or bad or len(outs) < len(jobs):
        print('Problems found; not installing. Fix them and resume with --run.')
        sys.exit(3)

    # Install: move the old names away, put the new names + re-mined anchors into the sandbox template directory
    dst = f'{sb}/templates'
    old = sorted(glob.glob(f'{dst}/named_*.json'))
    if old:
        arch = f'{I.ROOT}/archive/{name}_templates_named_{time.strftime("%Y%m%d-%H%M")}'
        os.makedirs(arch)
        for f in old:
            shutil.move(f, arch)
        print(f'Moved {len(old)} old named files to {arch}')
    os.makedirs(dst, exist_ok=True)
    for f in outs:
        shutil.copy2(f, dst)
    for f in ('anchors.json', 'generic.json'):
        if os.path.exists(f'{run}/mined/{f}'):
            shutil.copy2(f'{run}/mined/{f}', dst)
    print(f'Installed {len(outs)} D* templates -> {dst}')


if __name__ == '__main__':
    main()
