"""Single: five isolated one-idea research sessions per domain; multi authors reuse one five-card session."""
from collections import Counter
from pathlib import Path
import argparse
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from common import *
sys.path[:0] = [str(HERE/'transport'), str(SYSTEM/'insightpro/tools')]
import isolate
import recovery as R
from retry_runtime_audit import audit as runtime_audit
from log_evidence import collect
from access_policy import check_sources, check_network, denied_hosts

REQUIRED = ('title', 'problem', 'mechanism', 'previous_work', 'novelty_check',
            'experiment', 'failure_conditions', 'scientific_potential')
NOVELTY = ('search_queries', 'closest_work', 'already_done_test', 'remaining_contribution', 'unresolved_risks')
# Single runs five isolated sessions per domain, each delivering one card; a multi author delivers five cards.
IDEAS_PER_RUN = 1 if RELEASE['kind'] == 'single' else 5
SESSIONS = int(RELEASE.get('sessions_per_domain', 1))

def configure():
    if getattr(configure, 'done', False): return
    configure.done = True
    cfg = isolate.sub2api_env()
    if cfg.get('SUB2API_BASE_URL', '').rstrip('/') != PROVIDER or not cfg.get('SUB2API_API_KEY'):
        raise ValueError('The Codex credential base URL must equal the generation endpoint (%s); set INSIGHTPRO_GENERATION_BASE_URL or --base-url' % PROVIDER)
    isolate.CODEX_DIR = str(Path(os.environ['INSIGHTPRO_CODEX_RAW_BIN']).parent)
    isolate.CODEX_CONFIG = 'model_context_window = 1050000\nmodel_auto_compact_token_limit = 900000\n' + isolate.CODEX_CONFIG
    os.environ.update(INSIGHTPRO_CODEX_NATIVE_WEB='0', INSIGHTPRO_CODEX_REQUIRE_CLEAN_TRANSPORT='1',
                      INSIGHTPRO_CODEX_ATOMIC_RESPONSES='1', INSIGHTPRO_WEB_DENY_HOSTS=','.join(denied_hosts()))
    original = isolate.agent_env
    def clean_env():
        env = original()
        for key in ('INSIGHTPRO_DB', 'INSIGHTPRO_TEMPLATES', 'INSIGHTPRO_MAIL'): env.pop(key, None)
        return env
    isolate.agent_env = clean_env

def records(path):
    if not path.exists(): return []
    rows=[]
    for line in path.read_text(errors='replace').splitlines():
        try: rows.append(json.loads(line))
        except ValueError: pass
    return rows

def artifact_errors(run, result, network=True):
    errors = []
    if not result.get('ok'): errors.append('Model turn incomplete')
    out = run/'work/out'; items = read(out/'IDEAS.json', [])
    if not isinstance(items, list) or len(items) != IDEAS_PER_RUN:
        return errors+['IDEAS.json must contain exactly %s' % ('one object' if IDEAS_PER_RUN == 1 else 'five objects')], []
    titles=[]
    for i, item in enumerate(items,1):
        if not isinstance(item,dict): errors.append(f'idea {i}: not an object');continue
        titles.append(item.get('title'))
        for key in REQUIRED:
            if not item.get(key): errors.append(f'idea {i}: missing {key}')
        refs=item.get('previous_work')
        if not isinstance(refs,list) or len(refs)<3: errors.append(f'idea {i}: at least three previous works required')
        elif any(not isinstance(r,dict) or not all(r.get(k) for k in ('title','url','read_depth','source_location','overlap','difference')) for r in refs):
            errors.append(f'idea {i}: incomplete previous work')
        novelty=item.get('novelty_check')
        if not isinstance(novelty,dict) or any(k not in novelty for k in NOVELTY): errors.append(f'idea {i}: incomplete novelty_check')
        errors.extend(f'idea {i}: '+e for e in check_sources(item,run))
    if IDEAS_PER_RUN > 1 and len(set(str(x) for x in titles))!=IDEAS_PER_RUN: errors.append('Five distinct idea titles required')
    for name in ('IDEA.md','SEARCH_LOG.md'):
        path=out/name
        if not path.is_file() or path.stat().st_size<200: errors.append('Missing/empty '+name)
    if network: errors.extend(check_network(run))
    return errors,items

def audit(run):
    runtime=runtime_audit(run); recovery=R.audit_recovery(run,runtime)
    save(run/'runtime_audit.json',runtime);save(run/'recovery_audit.json',recovery)
    if not recovery['ok']: raise ValueError('; '.join(recovery['errors']))

def accept(run, items):
    meta=read(run/'run.json');out=run/'accepted';out.mkdir(exist_ok=True)
    shutil.copy2(run/'work/out/IDEAS.json',out/'IDEAS.json')
    files={str(p):sha(p) for p in [run/'run.json',run/'verification.json',run/'work/out/IDEAS.json',run/'work/out/IDEA.md',run/'work/out/SEARCH_LOG.md']}
    selected=[]
    for i,card in enumerate(items,1):
        path=out/f'idea-{i:02d}.json';save(path,card);files[str(path)]=sha(path)
        selected.append({'rank':i,'path':str(path),'sha256':sha(path)})
    receipt=out/'acceptance.json';save(receipt,{'source_kind':'single-original','source_files':files,'selected':selected,'ideas_sha256':sha(out/'IDEAS.json')})
    source={'source_kind':'single-original','domain':meta['domain_id'],'condition':CONDITION,'run':str(run),
        'ideas':str(out/'IDEAS.json'),'ideas_sha256':sha(out/'IDEAS.json'),'source_files':files,
        'acceptance_file':str(receipt),'acceptance_sha256':sha(receipt),'accepted_at':now(),'provider':PROVIDER}
    from multi_source import validate_source
    validate_source(source);save(run/'evaluation_source.json',source)


def prepare_work(run, domain):
    """A separate filesystem and native home for every author or selector."""
    source = SYSTEM/'domains'/domain
    for name in ('work/tools','work/out','work/ideas/pool','homes/single_agent','stages/1'):
        (run/name).mkdir(parents=True,exist_ok=True)
    if ACCESS=='full': shutil.copy2(source/'full_context.jsonl',run/'work/full_domain_context.jsonl')
    if ACCESS!='web':
        for name in ('library_client.py','idea_provenance.py'):
            shutil.copy2(SYSTEM/'insightpro/tools'/name,run/'work/tools'/name)
    shutil.copy2(SYSTEM/'insightpro/scripts/single_web_search.py',run/'work/tools/web_search.py')
    if ACCESS!='web': save(run/'work/library_api.json',{'base_url':os.environ['INSIGHTPRO_API_BASE_URL'],'request_log':'out/api_requests.jsonl'})


def prepare(run, domain):
    if run.exists(): raise ValueError('Use a fresh run directory: '+str(run))
    release=read(SYSTEM/'release.json')
    entry=next(d for d in release['domains'] if d['id']==domain)
    template=SYSTEM/'prompts/generation.md'; source=SYSTEM/'domains'/domain/'full_context.jsonl'
    verify({template:release['template_sha256']})
    if ACCESS=='full': verify({source:entry['context_sha256']})
    context=source.read_text() if ACCESS=='full' else ''; rows=records(source) if ACCESS=='full' else []
    counts=Counter(r['kind'] for r in rows)
    if len({r['id'] for r in rows})!=len(rows): raise ValueError('Duplicate context entries')
    if ACCESS=='full' and (counts['insight']!=entry['insights'] or counts['problem']!=entry['problems']):
        raise ValueError('Incomplete domain context')
    values=dict(current_date=now()[:10],domain_name=entry['name'],domain_id=domain,
                api_base=os.environ['INSIGHTPRO_API_BASE_URL'] if ACCESS!='web' else None,entries=len(rows),
                insights=counts['insight'],problems=counts['problem'],context_chars=len(context),
                full_domain_context_jsonl=context)
    prompt=template.read_text()
    # Literal API route braces such as {id} are not template variables.
    for key,value in values.items(): prompt=prompt.replace('{'+key+'}',str(value))
    prepare_work(run,domain);(run/'initial_prompt.md').write_text(prompt)
    inputs={str(p):sha(p) for p in (run/'work').rglob('*') if p.is_file()}
    inputs[str(run/'initial_prompt.md')]=sha(run/'initial_prompt.md')
    implementation={str(p):sha(p) for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix in ('.py','.sh')}
    save(run/'run.json',dict(created=now(),domain_id=domain,domain_name=entry['name'],
        condition=CONDITION,matrix_condition=CONDITION,matrix_domain=domain,
        model=MODEL,effort=EFFORT,runner='codex',provider=PROVIDER,
        scouts=['single_agent'],ideas_per_agent=IDEAS_PER_RUN,stages=1,
        workflow='single-isolated-session-v5' if RELEASE['kind']=='single' else 'single-autonomous-new-v4',
        prompt_version=release['prompt_version'],prompt_sha256=sha(run/'initial_prompt.md'),
        prompt_template_sha256=release['template_sha256'],library_api=values['api_base'],
        input_files=inputs,implementation=implementation,access=ACCESS,context_sha256=sha(source) if ACCESS=='full' else None,
        injected_insights=counts['insight'],injected_problems=counts['problem']))
    save(run/'session.json',dict(status='prepared',stages={}))
    save(run/'work/research_phase.json',{'phase':'single-new-v4-generation'})
    save(run/'work/ideas/idea_run_state.json',{'single_agent':{'search_done':False}})


def validate_cards(path, run):
    """Collaboration preserves the full new schema; identity lives in card_id."""
    items=read(path)
    if not isinstance(items,list) or len(items)!=5: raise ValueError('Exactly five complete cards required')
    if len({str(i.get('title')) for i in items if isinstance(i,dict)})!=5: raise ValueError('Five distinct titles required')
    for item in items:
        if not isinstance(item,dict) or not all(item.get(k) for k in REQUIRED): raise ValueError('Incomplete new single schema')
        refs=item['previous_work']; novelty=item['novelty_check']
        if not isinstance(refs,list) or len(refs)<3 or any(not isinstance(r,dict) or not all(r.get(k) for k in ('title','url','read_depth','source_location','overlap','difference')) for r in refs):
            raise ValueError('Missing previous-work evidence')
        if not isinstance(novelty,dict) or not all(k in novelty for k in NOVELTY): raise ValueError('Missing novelty self-review')
        errors=check_sources(item,run)
        if errors: raise ValueError('; '.join(errors))
    return items


def worker(run):
    configure(); meta=read(run/'run.json'); verify(meta['input_files']);verify(meta['implementation'])
    with (run/'worker.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if read(run/'verification.json',{}).get('ok') and (run/'evaluation_source.json').exists():
            from multi_source import validate_source
            validate_source(read(run/'evaluation_source.json'));return 0
        state=read(run/'session.json');thread=state.get('session_id')
        # Recover a recorded session after a coordinator interruption; never silently restart it.
        if not thread:
            prior=[read(p).get('session') for p in sorted((run/'stages/1').glob('attempt-*/model_result.json'))]
            identities={s for s in prior if s}
            if len(identities)>1: raise ValueError('Ambiguous native identity')
            thread=next(iter(identities),None)
        if not thread and list((run/'homes/single_agent/.codex/sessions').glob('**/*.jsonl')):
            raise ValueError('Interrupted session needs identity reconciliation; no new session launched')
        if (run/'recovery_blocked.json').exists(): raise ValueError('Unresolved transport blocker; inspect evidence before continuing')
        state.update(status='running',worker_pid=os.getpid(),process_handle=handle(os.getpid()),current_phase=1)
        save(run/'session.json',state)
        original=(run/'initial_prompt.md').read_text();error=''
        previous=len(list((run/'stages/1').glob('attempt-*')))
        try:
            with isolate.Gate(str(run),['single_agent'],allow_web=True):
                for repair in range(3):
                    attempt=run/f'stages/1/attempt-{previous+repair+1:03d}'
                    prompt=original if not thread else ('Continue the same research session, keep the research content, and complete the planned %s delivery in /work/out.' % ('one-card' if IDEAS_PER_RUN == 1 else 'five-card') + ' Do not restart the research or call sub-agents.\n'+(error or 'Check and complete the original task.'))
                    save(attempt/'request.json',dict(at=now(),phase=1,repair=repair,prompt_sha256=__import__('hashlib').sha256(prompt.encode()).hexdigest()))
                    result=R.recover_call(isolate.run_codex,run,run.name,'single_agent',prompt,
                        thread_id=thread,resume=bool(thread),model=MODEL,effort=EFFORT,web=True,timeout=14400)
                    result['provider_configured_cost_estimate_usd']=result.pop('cost',None);save(attempt/'model_result.json',result)
                    if thread and result.get('session') and thread!=result['session']: raise ValueError('Native session identity changed')
                    thread=result.get('session') or thread;state.update(session_id=thread,updated_at=now());save(run/'session.json',state)
                    if not result.get('ok') or not thread: raise ValueError('Native turn incomplete: '+str(result.get('error')))
                    audit(run);errors,items=artifact_errors(run,result)
                    if errors:
                        error='\n'.join(errors);save(attempt/'validation.json',dict(ok=False,errors=errors))
                        shutil.copytree(run/'work/out',attempt/'output')
                        if repair==2: raise ValueError(error)
                        state['validation_retry']=dict(phase=1,attempt=repair+1,reason=error);save(run/'session.json',state)
                        continue
                    save(attempt/'validation.json',dict(ok=True,errors=[]));break
            verify(meta['input_files']);audit(run)
            save(run/'verification.json',dict(ok=True,at=now(),errors=[],scope='Output schema, source IDs and clean transport; not scientific novelty proof'))
            accept(run,items)
            state.pop('validation_retry',None);state.update(status='completed',finished_at=now(),stages={'1':dict(status='completed',session_id=thread)})
            save(run/'session.json',state);return 0
        except Exception as exc:
            state.update(status='needs_review',error=f'{type(exc).__name__}: {exc}',finished_at=now());save(run/'session.json',state)
            save(run/'verification.json',dict(ok=False,errors=[state['error']]));return 1


def session_dirs(root):
    """The isolated one-idea sessions of a Single domain run."""
    return [Path(root)/'sessions'/f'session-{i:02d}' for i in range(1, SESSIONS+1)]


def prepare_domain(root, domain):
    """Prepare five fresh, independent sessions that share only the task prompt."""
    root=Path(root)
    if root.exists(): raise ValueError('Use a fresh run directory: '+str(root))
    for run in session_dirs(root): prepare(run, domain)
    (root/'logs').mkdir(parents=True, exist_ok=True)
    save(root/'domain_state.json', dict(status='prepared', sessions={}))


def session_done(run):
    if not read(run/'verification.json', {}).get('ok') or not (run/'evaluation_source.json').exists(): return False
    from multi_source import validate_source
    validate_source(read(run/'evaluation_source.json')); return True


def assemble(root, domain):
    """Bind the five accepted one-card sessions into one frozen domain-level scoring source."""
    from multi_source import validate_source
    root=Path(root); out=root/'accepted'; out.mkdir(exist_ok=True)
    files={}; selected=[]; cards=[]
    for i, run in enumerate(session_dirs(root), 1):
        source=read(run/'evaluation_source.json'); validate_source(source)
        items=read(source['ideas'])
        if len(items)!=1: raise ValueError(f'{run.name}: exactly one accepted card required')
        files.update(source['source_files'])
        path=out/f'idea-{i:02d}.json'; save(path, items[0]); files[str(path)]=sha(path)
        selected.append({'rank':i,'session':run.name,'path':str(path),'sha256':sha(path)}); cards.append(items[0])
    save(out/'IDEAS.json', cards)
    receipt=out/'acceptance.json'
    save(receipt, {'source_kind':'single-isolated-sessions','source_files':files,'selected':selected,'ideas_sha256':sha(out/'IDEAS.json')})
    source={'source_kind':'single-isolated-sessions','domain':domain,'condition':CONDITION,'run':str(root),
        'sessions':[str(r) for r in session_dirs(root)],'ideas':str(out/'IDEAS.json'),'ideas_sha256':sha(out/'IDEAS.json'),
        'source_files':files,'acceptance_file':str(receipt),'acceptance_sha256':sha(receipt),'accepted_at':now(),'provider':PROVIDER}
    validate_source(source); save(root/'evaluation_source.json', source); return source


def domain_worker(root, domain, launch=None):
    """Run the sessions in parallel; a domain advances only when every session has an accepted card."""
    root=Path(root); state=read(root/'domain_state.json', {})
    if (root/'evaluation_source.json').exists():
        from multi_source import validate_source
        validate_source(read(root/'evaluation_source.json')); return 0
    launch=launch or (lambda run, log: subprocess.Popen([sys.executable,'-B',str(HERE/'cli.py'),'session','--root',str(run),'--domain',domain],
                                                        stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT))
    pending=[run for run in session_dirs(root) if not session_done(run)]
    state.update(status='running', started=state.get('started') or now()); save(root/'domain_state.json', state)
    procs=[]
    for run in pending:
        log=(root/'logs'/f'{run.name}.log').open('ab'); procs.append((run, launch(run, log), log))
    failed=[]
    for run, proc, log in procs:
        code=proc.wait(); log.close()
        if code: failed.append(f"{run.name}: {read(run/'session.json', {}).get('error', 'exit %s' % code)}")
    state['sessions']={run.name: read(run/'session.json', {}).get('status') for run in session_dirs(root)}
    if failed:
        state.update(status='needs_review', error='; '.join(failed), finished=now()); save(root/'domain_state.json', state); return 1
    assemble(root, domain)
    state.pop('error', None); state.update(status='completed', finished=now()); save(root/'domain_state.json', state); return 0
