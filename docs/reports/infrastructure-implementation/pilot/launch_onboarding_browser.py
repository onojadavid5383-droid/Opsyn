"""IF-4B.26C-B: preview the staged frontend on 5181 (proxy -> 18094) and run the browser journey."""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from stop_preview import owned_port

root=Path.cwd()
info=json.loads((root/'.if-tools/onboarding-ui.json').read_text())
frontend=Path(info['frontend_snapshot'])
helper=Path('C:/Users/David/Desktop/Devop/new/OpSyn-V1.1-main/.claude/skills/webapp-testing/scripts/with_server.py')
journey=root/'docs/reports/infrastructure-implementation/pilot/browser_onboarding.py'
environment={key:value for key,value in os.environ.items() if not key.startswith('VITE_')}
environment['VITE_API_BASE_URL']='/api/v1'
environment['VITE_API_PROXY_TARGET']='http://127.0.0.1:18094'
environment['PYTHONIOENCODING']='utf-8'
arguments=[sys.executable,str(helper),'--server','npm.cmd run preview -- --host 127.0.0.1 --port 5181 --strictPort',
    '--port','5181','--timeout','120','--',sys.executable,str(journey)]+sys.argv[1:]
deadline=time.monotonic()+45
while True:
    try:
        with urllib.request.urlopen('http://127.0.0.1:18094/api/v1/field-collection/profiles',timeout=2) as response:
            status=response.status
    except urllib.error.HTTPError as error:
        status=error.code
    except (OSError,TimeoutError):
        status=None
    if status in (200,401,403):
        break
    if time.monotonic()>=deadline:
        raise RuntimeError('Disposable backend did not become ready; no login attempted.')
    time.sleep(1)
with owned_port(5181):  # with_server.py leaves the node child listening on Windows
    result=subprocess.run(arguments,cwd=frontend,env=environment,timeout=1200,check=False)
raise SystemExit(result.returncode)
