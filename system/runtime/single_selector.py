"""A fresh, score-blind selector fixes Top1 among the five session cards without changing any card."""
from common import *

def select(root, domain):
    import single
    from multi import invoke, validate_selection
    from multi_source import validate_source
    source = read(root/'evaluation_source.json'); validate_source(source)
    saved = root/'selector_top1.json'
    if saved.exists():
        receipt = read(saved); verify(receipt['files']); return receipt
    run = root/'selector'
    if not (run/'run.json').exists():
        single.prepare_work(run, domain)
        save(run/'run.json', dict(domain_id=domain, access=ACCESS, model=MODEL, effort=EFFORT, created=now()))
    cards = read(source['ideas'])
    pool = [dict(card, id=f'idea-{i:02}') for i,card in enumerate(cards,1)]
    freeze(run/'work/debate/final_pool.json', pool)
    prompt = '''You are an independent selector and share no session with the ideation author. Read the five original cards in /work/debate/final_pool.json, choose the single best idea, and give a recommended order of the five cards.
Prioritize Novelty and Importance, then check Soundness (logical self-consistency); a bold but well-grounded idea can win, and is not penalized outright for lacking experimental results, an undecided budget or implementation difficulty. Judge prior-work coverage, the core mechanism, the value of the problem and the boundaries of the contribution.
Use only this round's cards and the retrieval channels allowed for this group; there are no external judge scores of any kind. Do not rewrite, merge or replace the original cards.
Write /work/out/TOP5.json with the structure {"top5":[{"rank":1,"card":"idea-01","reason":"an explicit selection reason based on the card content"},...]}.
Exactly five distinct original IDs, with rank strictly 1 to 5; rank=1 freezes Top1, and external evaluation will not reselect the card. Do not call sub-agents.
'''
    prompt += {'full':'This group has been given the complete domain material /work/full_domain_context.jsonl, and may use the InsightPro API and the public web.',
               'api':'This group has no pre-injected complete material; query the InsightPro API as needed; the public web is optional.',
               'web':'This group may use only the public web; InsightPro and other experiment groups\' materials are not provided and must not be accessed.'}[ACCESS]
    output=run/'work/out/TOP5.json'
    receipt=invoke(run,'single-select',prompt,output,lambda x:validate_selection(x,pool))
    authors={read(r/'session.json',{}).get('session_id') for r in single.session_dirs(root)} if (root/'sessions').exists() else {read(root/'session.json')['session_id']}
    if receipt['session'] in authors: raise ValueError('Selector reused author session')
    first=read(output)['top5'][0]['card']; rank=int(first.split('-')[-1])
    files={str(output):sha(output),str(root/'evaluation_source.json'):sha(root/'evaluation_source.json'),source['ideas']:source['ideas_sha256']}
    result=dict(at=now(),original_rank=rank,card=first,session=receipt['session'],files=files,
                policy='Independent score-blind selector fixed before external review; the five session cards unchanged')
    freeze(saved,result);return result
