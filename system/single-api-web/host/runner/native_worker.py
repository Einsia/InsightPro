"""Invoke the published single Top1/current six-author science functions."""
import argparse,os,sys,types,subprocess
from pathlib import Path
from settings import *

def load(system):
 source=S11 if system=='S11' else S12
 os.environ.update(IDEAX_CURRENT_SYSTEM=str(source),IDEAX_CODEX_RAW_BIN=str(BINARY),INSIGHTPRO_PY_PREFIX='/usr',INSIGHTPRO_API_BASE_URL=LIBRARY)
 sys.path.insert(0,str(source/'runtime'))
 import common
 common.PROVIDER=PROVIDER
 if hasattr(common,'MODEL'):common.MODEL=MODEL
 import single
 import recovery   # same module object as single.R
 if os.environ.get('OURS_TURN_BUDGET_SECONDS'):   # slow self-hosted models: one native turn may exceed the 4 h default (2026-11-23)
  recovery.TOTAL_SECONDS=int(os.environ['OURS_TURN_BUDGET_SECONDS'])
 from native_binding import install,install_s11_evidence,install_s12_evidence
 install(single)
 from migration_audit import install as migration_audit
 migration_audit(single)
 if system=='S11':install_s11_evidence(single)
 else:install_s12_evidence(single)
 return single

def multi(E):
 import light
 light.save=E.save
 real_call=subprocess.call
 def native_subprocess(command,*args,**kwargs):
  expected=str(light.HERE/'cli.py')
  if expected in command:
   index=command.index(expected)
   command=list(command);command[index]=str(ROOT/'native_worker.py');command[index+1:index+1]=['--system','S12']
  return real_call(command,*args,**kwargs)
 light.subprocess=types.SimpleNamespace(call=native_subprocess, DEVNULL=subprocess.DEVNULL, STDOUT=subprocess.STDOUT)
 return light

def main():
 p=argparse.ArgumentParser();p.add_argument('--system',choices=['S11','S12'],required=True)
 p.add_argument('action',choices=['single','prepare','domain','author']);p.add_argument('--run',type=Path);p.add_argument('--root',type=Path);p.add_argument('--domain');p.add_argument('--author');p.add_argument('--phase')
 a=p.parse_args();E=load(a.system)
 if a.action=='single':return E.worker(a.run)
 if a.action=='prepare':E.prepare(a.run,a.domain);return 0
 light=multi(E)
 if a.action=='author':light.author_worker(a.root,a.author,a.phase);return 0
 return light.domain_worker(a.root,a.domain)
if __name__=='__main__':sys.exit(main())
