"""Native Astra writing with condition-specific access and frozen source cards."""
import re
import shutil
from common import *

# Rendered section headings; they must match the '### N.' headings of prompts/blueprint.md.
SECTIONS=['Title and core claim','Why we propose this idea: from problem and insight to design','Problem definition','Full elaboration of the method','A concrete example','Substantive differences from the closest prior work','Initial validation plan','Contribution, scope boundaries, and open questions','Additions relative to the original card']
SUFFIXES={'.md','.txt','.json','.jsonl','.html','.htm','.csv','.xml'}
SECRET=re.compile(r'\bsk-[A-Za-z0-9_-]{12,}|(?i:authorization\s*[=:]\s*["\x27]?bearer\s+[^\s"\x27]+)')

def snapshot(source, target):
    if source.is_symlink(): raise ValueError('Symlinked source evidence rejected')
    target.parent.mkdir(parents=True,exist_ok=True)
    text=source.read_text(errors='replace');clean=SECRET.sub('[REDACTED_CREDENTIAL]',text)
    target.write_text(clean)
    return dict(source=str(source),source_sha256=sha(source),sha256=sha(target),redacted=clean!=text)

def prepare_domain(source_run, output, domain):
    from multi_source import validate_source
    source_run=Path(source_run); output=Path(output)
    if (output/'manifest.json').exists(): return read(output/'manifest.json')
    source=read(source_run/'evaluation_source.json');validate_source(source)
    accepted=read(source['acceptance_file']);cards=read(source['ideas'])
    if len(cards)!=5:raise ValueError('Five accepted source cards required')
    # A new domain is prepared atomically; an interruption can safely repeat it.
    temp=output.with_name(output.name+'.preparing')
    if temp.exists():shutil.rmtree(temp)
    temp.mkdir(parents=True)
    evidence=temp/'evidence';evidence.mkdir();index={};logs=[]
    if RELEASE['kind']=='multi':
        if not read(source_run/'completion_check.json')['ok']:raise ValueError('Multi phase barriers not complete')
        roots=[(a,source_run/'authors'/a/'work/out') for a in AUTHORS]
        for name in ('generation.json','discussions.json','responses.json','final_pool.json'):
            index['debate/'+name]=snapshot(source_run/name,evidence/'debate'/name)
        top1=dict(original_rank=1,policy='Existing selector rank 1, frozen before external review',files={})
    else:
        sessions=sorted((source_run/'sessions').glob('session-*')) if (source_run/'sessions').is_dir() else []
        roots=[(s.name,s/'work/out') for s in sessions] or [('single',source_run/'work/out')]
        top1=read(source_run/'selector_top1.json')
        verify(top1['files'])
    for label,folder in roots:
        for path in sorted(folder.rglob('*')):
            if not path.is_file() or path.suffix.lower() not in SUFFIXES:continue
            key=label+'/'+str(path.relative_to(folder));index[key]=snapshot(path,evidence/key)
        logs.append('## '+label+'\n\n'+(folder/'SEARCH_LOG.md').read_text())
    (evidence/'SEARCH_LOG.md').write_text(SECRET.sub('[REDACTED_CREDENTIAL]','\n\n'.join(logs)))
    index['SEARCH_LOG.md']={'sha256':sha(evidence/'SEARCH_LOG.md'),'provenance':'Concatenation of actual saved per-author search logs'}
    if ACCESS=='full':
        # The release shares one hash-checked snapshot across both Full systems.
        path=(SYSTEM/'domains'/domain/'full_context.jsonl').resolve()
        index['full_domain_context.jsonl']=snapshot(path,evidence/'full_domain_context.jsonl')
    save(evidence/'index.json',index)
    task=read(SYSTEM/'domains'/domain/'task.json');items=[]
    for rank,card in enumerate(cards,1):
        selected=accepted['selected'][rank-1];original=Path(selected['path'])
        if sha(original)!=selected['sha256'] or read(original)!=card:raise ValueError('Selected card binding mismatch')
        ident=f'{domain}__{rank:02}';dest=temp/'inputs'/ident
        dest.mkdir(parents=True);shutil.copy2(original,dest/'original_idea.json')
        save(dest/'research_record.json',dict(schema='explicit-source-index-v1',source_domain=domain,
            original_sha256=sha(original),original_fields=card,source_index='evidence/index.json',
            provenance='Retrospective extraction of explicit saved outputs, not reconstructed private reasoning.',
            missing_records=['No invented historical rationale; unrecorded bridges must be labelled writing-stage additions.'],
            actual_access=ACCESS))
        items.append(dict(id=ident,domain=domain,name=task['name'],rank=rank,original_sha256=sha(original),
                          selector_top1=rank==top1['original_rank']))
    files={str(p.relative_to(temp)):sha(p) for folder in ('inputs','evidence') for p in (temp/folder).rglob('*') if p.is_file()}
    save(temp/'manifest.json',dict(created=now(),condition=CONDITION,access=ACCESS,items=items,files=files,
        source_run=str(source_run),source_acceptance=source['acceptance_file'],source_acceptance_sha256=source['acceptance_sha256'],
        selector=top1,model=MODEL,effort=EFFORT,provider=PROVIDER,baseline_blueprints=False,
        prompt_sha256=sha(SYSTEM/'prompts/blueprint.md')))
    temp.rename(output);return read(output/'manifest.json')

def valid(root, item):
    receipt=read(root/'runs'/item['id']/'completion.json',{})
    if not receipt:return False
    try:
        verify(receipt['files'])
        return receipt['original_sha256']==item['original_sha256']
    except (OSError,ValueError):return False

def worker(root, ident):
    import single
    from multi import invoke
    root=Path(root);manifest=read(root/'manifest.json');item=next(x for x in manifest['items'] if x['id']==ident)
    if valid(root,item):return
    if manifest['condition']!=CONDITION or manifest['access']!=ACCESS:raise ValueError('Blueprint condition mismatch')
    verify({root/k:v for k,v in manifest['files'].items()})
    verify({SYSTEM/'prompts/blueprint.md':manifest['prompt_sha256']})
    run=root/'runs'/ident
    if not (run/'run.json').exists():
        single.prepare_work(run,item['domain'])
        for name in ('original_idea.json','research_record.json'):
            shutil.copy2(root/'inputs'/ident/name,run/'work'/name)
        (run/'work/evidence').mkdir()
        save(run/'work/debate/source_binding.json',dict(original_sha256=item['original_sha256'],manifest_sha256=sha(root/'manifest.json')))
        save(run/'run.json',dict(domain_id=item['domain'],access=ACCESS,condition=CONDITION,model=MODEL,effort=EFFORT,created=now()))
    single.configure();original_bwrap=single.isolate.bwrap
    def bwrap(*args,**kwargs):
        command=original_bwrap(*args,**kwargs);i=command.index('--chdir')
        command[i:i]=['--ro-bind',str(root/'evidence'),'/work/evidence']
        return command
    single.isolate.bwrap=bwrap
    def resolve(path):
        path=Path(path)
        if path.is_absolute() or '..' in path.parts:raise ValueError('Use relative source paths within /work')
        if path.parts and path.parts[0]=='evidence':p=root/path
        elif str(path) in ('original_idea.json','research_record.json') or str(path).startswith('out/'):
            p=run/'work'/path
        else:raise ValueError('Unknown evidence source')
        if not p.is_file() or p.is_symlink():raise ValueError('Source file does not exist')
        return p
    def validate(value):
        if not isinstance(value.get('title'),str) or not value['title'].strip():raise ValueError('Missing title')
        sections=value.get('sections',[])
        if len(sections)!=9 or {s.get('number') for s in sections}!=set(range(1,10)):raise ValueError('Nine numbered sections required')
        if any(not isinstance(s.get('content'),str) or len(s['content'].strip())<80 for s in sections):raise ValueError('Incomplete section')
        if value.get('core_mechanism_status') not in ('preserved','uncertain','needs_revision'):raise ValueError('Missing mechanism check')
        for key in ('writer_additions','unresolved'):
            if not isinstance(value.get(key),list) or any(not isinstance(x,str) for x in value[key]):raise ValueError('Invalid '+key)
        if not isinstance(value.get('sources'),list) or not value['sources']:raise ValueError('Missing sources')
        for src in value['sources']:
            resolve(src['path'])
            if not all(isinstance(src.get(k),str) and src[k].strip() for k in ('reading_depth','used_for')):raise ValueError('Source reading depth and use required')
        if SECRET.search(json.dumps(value,ensure_ascii=False)):raise ValueError('Credential-like content rejected')
    prompt=(SYSTEM/'prompts/blueprint.md').read_text().replace('{api_base}',os.environ['INSIGHTPRO_API_BASE_URL'])+'''

Concrete inputs for this round: /work/original_idea.json is the selected original card and must not be modified; /work/research_record.json is an explicit evidence index extracted from the real outputs of earlier stages. The complete source directory is /work/evidence/index.json and the search log is /work/evidence/SEARCH_LOG.md; read these read-only files as needed, without rereading everything.
No unsaved thinking process of the original author is available here; any argumentative bridge that was not recorded historically must be labelled as a writing-stage addition.
Do not call sub-agents and do not swap the card. Write only the deliverable and any necessary new retrieval material in /work/out.
You must write /work/out/RESEARCH_BLUEPRINT.json, a JSON object with the fields: title; sections (nine objects, each with number from 1..9 and content as coherent English prose, at least 80 characters per section); sources (the sources actually used, each with path as a relative path under /work, reading_depth, used_for); writer_additions (array of strings); unresolved (array of strings); core_mechanism_status (preserved / uncertain / needs_revision).
Sources may be original_idea.json, research_record.json, real files in evidence/, or new retrieval evidence added in out/; do not describe literature you have not read as read in full. The nine-section scientific content requirements above still apply. The system will keep the original card and render the English Research Blueprint; you do not need to rewrite the original card yourself.
'''
    output=run/'work/out/RESEARCH_BLUEPRINT.json'
    receipt=invoke(run,'blueprint',prompt,output,validate)
    verify({root/k:v for k,v in manifest['files'].items()})
    value=read(output);dest=root/'deliveries'/f'idea-{item["rank"]:02}';dest.mkdir(parents=True,exist_ok=True)
    shutil.copy2(root/'inputs'/ident/'original_idea.json',dest/'IDEA_CARD.json')
    shutil.copy2(output,dest/'RESEARCH_BLUEPRINT.json')
    record=read(root/'inputs'/ident/'research_record.json')
    record['writing_stage']={k:value[k] for k in ('writer_additions','unresolved','core_mechanism_status','sources')}
    save(dest/'research_record.json',record)
    md='# '+value['title']+'\n\n'
    for s in sorted(value['sections'],key=lambda x:x['number']):md+='## '+str(s['number'])+'. '+SECTIONS[s['number']-1]+'\n\n'+s['content']+'\n\n'
    md+='## Sources and reading depth\n\n'+'\n'.join('- '+s['path']+': '+s['reading_depth']+'; '+s['used_for'] for s in value['sources'])+'\n'
    (dest/'RESEARCH_BLUEPRINT.md').write_text(md)
    files={str(p):sha(p) for p in dest.iterdir() if p.is_file()}
    save(run/'completion.json',dict(at=now(),original_sha256=item['original_sha256'],files=files,output_dir=str(dest),
        native_session=receipt['session'],model=MODEL,effort=EFFORT,provider=PROVIDER,access=ACCESS,
        selector_top1=item['selector_top1'],validation='Binding and structural checks; mechanism status is writer self-assessment'))
