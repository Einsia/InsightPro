"""Model/provider binding for the Astra S11 ONLINE group (2026-11-27): copy of native_ours_qwen_v7 with the same
namespace (--unshare-net, model + frozen InsightPro via host unix sockets) plus one more socket: an HTTPS CONNECT proxy
(/run/gate/web.sock -> 127.0.0.1:3128) whose host side logs every tunnel to <run>/gate/egress.log in the native gate format,
so the unchanged native validation (public HTTPS access, reading receipts) applies."""
from contextlib import contextmanager
import os,shutil,sys
from pathlib import Path
from settings import *

def install(E):
 I=E.isolate
 assert sha(BINARY)==BINARY_SHA
 E.PROVIDER=PROVIDER
 if hasattr(E,'MODEL'):E.MODEL=MODEL
 I.CODEX_DIR=str(BINARY.parent);I.PY_PREFIX='/usr'
 old_config=I.CODEX_CONFIG
 # This is model deployment context compatibility, not a generated-output cap.
 # Qwen4-Max runs Ours with its native 1M window (run_ours.py sets these; GPT runs used 1.05M / 900k); others 262144 / 200000
 window=int(os.environ.get('OURS_CODEX_CONTEXT_WINDOW','262144'));compact=int(os.environ.get('OURS_CODEX_AUTO_COMPACT','200000'))
 I.CODEX_CONFIG='model_context_window = %d\nmodel_auto_compact_token_limit = %d\n'%(window,compact)+old_config
 os.environ.update(INSIGHTPRO_CODEX_NATIVE_WEB='0',INSIGHTPRO_CODEX_REQUIRE_CLEAN_TRANSPORT='1',INSIGHTPRO_CODEX_ATOMIC_RESPONSES='1')
 E.configure=lambda *a,**kw:None
 def environment():
  return {'HOME':'/home/agent','USER':'agent','LOGNAME':'agent','SHELL':'/usr/bin/bash','PATH':'/usr/bin:/bin','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','TERM':'dumb',
          'NO_PROXY':'127.0.0.1,localhost','no_proxy':'127.0.0.1,localhost','HTTPS_PROXY':'http://127.0.0.1:3128','https_proxy':'http://127.0.0.1:3128','HTTP_PROXY':'http://127.0.0.1:3128','http_proxy':'http://127.0.0.1:3128','IDEAX_OPENALEX_BASE':'http://openalex.relay','IDEAX_EXPECTED_HOST_NETNS':os.readlink('/proc/self/ns/net'),
          'IDEAX_FROZEN_RAW_CORPUS':'/corpus/corpus.sqlite','INSIGHTPRO_IDEAS':'/work/ideas',
          'INSIGHTPRO_CODEX_NATIVE_WEB':'0','INSIGHTPRO_CODEX_REQUIRE_CLEAN_TRANSPORT':'1','INSIGHTPRO_CODEX_ATOMIC_RESPONSES':'1'}
 I.agent_env=environment
 I.codex_price=lambda:(0.,0.,0.)
 @contextmanager
 def Gate(run,agents,allow_web=False):
  assert Path(os.environ['OURS_MODEL_SOCKET']).is_socket() and Path(os.environ['OURS_MATERIAL_SOCKET']).is_socket() and Path(os.environ['OURS_WEB_SOCKET']).is_socket()
  (Path(run)/'gate').mkdir(exist_ok=True)
  yield
 I.Gate=Gate
 def bwrap(run,tag,agent,prog='/opt/codex/codex'):
  run=Path(run);home=run/'homes'/agent;home.mkdir(parents=True,exist_ok=True)
  # Native debate wrapper adds its original read-only generation seals to this prefix.
  return ['bwrap','--die-with-parent','--new-session','--unshare-user','--unshare-pid','--unshare-ipc','--unshare-uts','--unshare-net','--unshare-cgroup-try','--hostname','native-web',
   '--ro-bind','/usr','/usr','--symlink','usr/bin','/bin','--symlink','usr/sbin','/sbin','--symlink','usr/lib','/lib','--symlink','usr/lib64','/lib64',
   '--ro-bind','/etc','/etc','--dev','/dev','--proc','/proc','--tmpfs','/tmp','--tmpfs','/dev/shm',
   '--ro-bind',str(BINARY.parent),'/opt/codex','--ro-bind',str(Path(I.HERE)/'uds_fwd.py'),'/opt/gate/uds_fwd.py',
   '--ro-bind',str(ROOT/'online_entry.py'),'/opt/gate/online_entry.py',
   '--ro-bind',str(SERVICE/'s11_offline_reading_v1'),'/opt/offline_reading',
   '--ro-bind',str(PHASE/'inputs/corpus/corpus.sqlite'),'/corpus/corpus.sqlite',
   '--ro-bind',str(run/'work'),'/work','--bind',str(run/'work/ideas'),'/work/ideas','--bind',str(run/'work/out'),'/work/out',
   '--bind',str(home),'/home/agent','--ro-bind',os.environ['OURS_MODEL_SOCKET'],'/run/gate/model.sock',
   '--ro-bind',os.environ['OURS_MATERIAL_SOCKET'],'/run/gate/material.sock','--ro-bind',os.environ['OURS_WEB_SOCKET'],'/run/gate/web.sock',
   '--chdir','/work','/usr/bin/python3','/opt/gate/online_entry.py',prog]
 I.bwrap=bwrap
 native_call=I.run_codex
 def call(*args,**kwargs):
  kwargs['model']=MODEL
  result=native_call(*args,**kwargs)
  result['cost']=None
  result['pricing_status']='self_hosted_no_official_token_price'
  return result
 I.run_codex=call
 # Native recovery journaling must record the actual selected model as well.
 recover=E.R.recover_call
 def recover_call(*args,**kwargs):
  kwargs['model']=MODEL
  # 2026-11-25 (user "Yes, fix it"): light.py/single.py pass timeout=14400 and recover_call takes min(timeout, TOTAL_SECONDS),
  # so lifting TOTAL_SECONDS alone never had any effect. Only models with OURS_TURN_BUDGET_SECONDS (27B, Flash, Opus 5.5) are lifted.
  budget=os.environ.get('OURS_TURN_BUDGET_SECONDS')
  if budget:kwargs['timeout']=max(int(kwargs.get('timeout') or 0),int(budget))
  result=recover(*args,**kwargs)
  result['cost']=None
  return result
 E.R.recover_call=recover_call
 if hasattr(E,'prepare_work'):
  native_prepare=E.prepare_work
  def prepare_work(run,domain):
   native_prepare(run,domain)
   shutil.copy2(ROOT/'web_search.py',run/'work/tools/web_search.py')
  E.prepare_work=prepare_work
 old_save=E.save
 def save_identity(path,value):
  if isinstance(value,dict) and value.get('model')=='gpt-6-astra':value=dict(value,model=MODEL,provider=PROVIDER)
  return old_save(path,value)
 E.save=save_identity
 return E

def isolation_errors(run):
 receipts=list((run/'work/out/namespace_receipts').glob('*.json'))
 if not receipts:return ['Offline namespace evidence missing']
 errors=[]
 for p in receipts:
  row=read(p)
  if row.get('netns')==row.get('host_netns') or not all(row.get(k) for k in ('research_tools_offline','default_route_absent','host_secrets_hidden')):errors.append('Invalid offline namespace receipt')
 return errors

def install_s11_evidence(E):
 return   # online group: keep the native validation unchanged (public HTTPS access + reading receipts)
 import validation as V
 original=V.validate_outputs
 source=Path(V.__file__).read_text()
 old="  if not any(r.get('target','').split(':')[0]!=host for r in connects):errors.append('No observed public HTTPS access')"
 assert source.count(old)==1
 source=source.replace(old,"  errors.extend(offline_isolation_errors(run))",1)
 namespace=dict(V.__dict__,offline_isolation_errors=isolation_errors)
 exec(compile(source,V.__file__,'exec'),namespace)
 V.validate_outputs=namespace['validate_outputs']

def install_s12_evidence(E):
 original=E.check_network
 def check_network(run):return original(run)+isolation_errors(run)
 E.check_network=check_network
