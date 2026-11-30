from pathlib import Path
import hashlib,json,os,uuid
ROOT=Path(__file__).resolve().parent
SERVICE=ROOT.parent
IDEAX=Path('/opt/dlami/nvme/data/autoresearch/liuhanzuo/IdeaX')
PHASE=IDEAX/'benchmarks/ar-baselines-full38-astra-20261116/phases/offline-20261117'
TASKS=IDEAX/'benchmarks/unified-matrix-20261117/inputs/generation_tasks.json'
S11=IDEAX/'system/IdeaX-s11-webdraft-20261127'   # draft online prompt + web_search.py (2026-11-27)
S12=IDEAX/'system/current-six-v4-20261108/light-multi-api'
BATCH=SERVICE/'ours_qwen_published_reuse_20261120'
MODEL='gpt-6-astra'   # Astra S11 batch 2026-11-27 (copy of native_ours_qwen_v7)
PROVIDER='http://127.0.0.1:18888/v1'
LIBRARY='http://127.0.0.1:8767'
BINARY=Path('/mnt/einsia/aws01-nvme/liuhanzuo/ai-home/.local/lib/ai-tools/codex-pkg/node_modules/@openai/codex-linux-x64/vendor/x86_64-unknown-linux-musl/bin/codex')
BINARY_SHA='b93f6811d3f653f0fb83be4050d857fb9abbb111dfa2ce160563327daff7f306'
SHORT=Path('/tmp/iq-native-20261120')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def asset(p):return {'path':str(Path(p).resolve()),'sha256':sha(p)}
def read(p):return json.loads(Path(p).read_text())
def save(p,v):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp');tmp.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n');os.replace(tmp,p)
def source_files(system):
 folders=['runtime','prompts']+(['tools'] if system==S11 else ['insightpro/tools','ideax/scripts'])
 return {str(p):sha(p) for folder in folders for p in (system/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix in ('.py','.md','.sh')}
