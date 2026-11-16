"""Real local PostgreSQL, model evaluation, HTTP integration and Streamlit application checks."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import httpx
from dbctl import ROOT
from local_runtime import local_database


def smoke():
    from streamlit.testing.v1 import AppTest
    from database import execute
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    with (ROOT/'reports/api-smoke.log').open('w',encoding='utf-8') as log:
        proc=subprocess.Popen([sys.executable,'-m','uvicorn','api:app','--host','127.0.0.1','--port',str(port),'--workers','1'],
            stdout=log,stderr=log,cwd=ROOT,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        try:
            with httpx.Client(base_url=f'http://127.0.0.1:{port}',timeout=30,trust_env=False) as client:
                for _ in range(60):
                    try:
                        ready=client.get('/health')
                        if ready.status_code==200:break
                    except httpx.HTTPError:pass
                    if proc.poll() is not None:raise RuntimeError('API startup failed')
                    time.sleep(.2)
                assert ready.json()['transaction_read_only']=='on'
                question='Plot monthly paid sales totals in 2025.'
                proposal=client.post('/propose',json={'question':question});proposal.raise_for_status()
                assert proposal.json()['status']=='proposed',proposal.text
                result=client.post('/execute',json={'sql':proposal.json()['sql'],'row_limit':50});result.raise_for_status()
                assert result.json()['rows']==execute(proposal.json()['sql'])['rows']
                assert client.post('/execute',json={'sql':'DELETE FROM sales.orders'}).status_code==422
                assert client.post('/propose',json={'question':' '}).status_code==422
                evidence={'health':ready.json(),'proposal':proposal.json(),'result':result.json(),'mutation_status':422,'blank_question_status':422}
        finally:
            import psutil
            try:children=psutil.Process(proc.pid).children(recursive=True)
            except psutil.NoSuchProcess:children=[]
            for child in children:
                try:child.terminate()
                except psutil.NoSuchProcess:pass
            psutil.wait_procs(children,timeout=10)
            if proc.poll() is None:proc.terminate()
            proc.wait(timeout=15)
    app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=120).run()
    next(b for b in app.button if b.label=='Propose SQL').click().run(timeout=120)
    assert not app.exception and not app.error,(list(app.exception),list(app.error))
    next(b for b in app.button if b.label=='Run reviewed SQL').click().run(timeout=120)
    assert not app.exception and not app.error,(list(app.exception),list(app.error))
    assert len(app.dataframe[-1].value)==len(evidence['result']['rows'])
    evidence['streamlit_actual_execution']='Passed: actual PostgreSQL/model, reviewed proposal and result rows, no application exception.'
    (ROOT/'reports/integration.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    print('Actual HTTP and Streamlit execution passed.',flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--t5',action='store_true');p.add_argument('--output',default='reports/run-v1.json');args=p.parse_args()
    (ROOT/'reports').mkdir(exist_ok=True)
    with local_database():
        from database import setup
        setup()
        subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-v'],check=True,cwd=ROOT)
        from evaluate import main
        main(args)
        smoke()
