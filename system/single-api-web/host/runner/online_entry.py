"""Online group (2026-11-27): run inside the namespace before the Codex binary; adds the web proxy forwarder on 3128."""
import json,os,socket,subprocess,sys,time
from pathlib import Path
from datetime import datetime,timezone
assert os.readlink('/proc/self/ns/net')!=os.environ['IDEAX_EXPECTED_HOST_NETNS']
assert not Path('/home/liuhanzuo/.config/insightpro-vllm/qwen-api-key').exists()
assert not Path('/opt/dlami/nvme/data/autoresearch/liuhanzuo/IdeaX').exists()
assert not any(name in os.environ for name in ('AR_BASELINE_API_KEY','SUB2API_API_KEY','ANTHROPIC_API_KEY'))
route=Path('/proc/net/route').read_text().splitlines()[1:]
assert not any(row.split()[1]=='00000000' for row in route),'Namespace has a default egress route'
processes=[]
for port,path in ((18888,'/run/gate/model.sock'),(8767,'/run/gate/material.sock'),(3128,'/run/gate/web.sock')):
 processes.append(subprocess.Popen(['/usr/bin/python3','/opt/gate/uds_fwd.py',str(port),path]))
for port in (18888,8767,3128):
 for attempt in range(100):
  try:
   with socket.create_connection(('127.0.0.1',port),timeout=.1):pass
   break
  except OSError:time.sleep(.05)
 else:raise RuntimeError('Local UDS forwarding did not start')
receipt={'at':datetime.now(timezone.utc).isoformat(),'netns':os.readlink('/proc/self/ns/net'),'host_netns':os.environ['IDEAX_EXPECTED_HOST_NETNS'],
         'research_tools_offline':False,'web_via_host_connect_proxy':True,'default_route_absent':True,'host_secrets_hidden':True,'model_via_host_unix_socket':True,
         'material_via_frozen_local_api':True,'raw_corpus_readonly':True,'native_home':os.environ['HOME']}
phase=json.loads(Path('/work/research_phase.json').read_text()).get('phase','')
base=Path('/work/out/debate') if phase in ('light-discuss','light-respond') else Path('/work/out')
folder=base/'namespace_receipts';folder.mkdir(parents=True,exist_ok=True)
(folder/(str(time.time_ns())+'.json')).write_text(json.dumps(receipt,indent=2)+'\n')
os.execv(sys.argv[1],sys.argv[1:])
