"""Single local supervisor for PostgreSQL plus Streamlit or FastAPI."""
import argparse
import os
import subprocess
import sys
from dbctl import ROOT
from local_runtime import local_database


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--api',action='store_true');args=p.parse_args()
    with local_database():
        from database import setup
        setup()
        command=[sys.executable,'-m','uvicorn','api:app','--host','127.0.0.1','--port','8521','--workers','1'] if args.api else [sys.executable,'-m','streamlit','run','app.py','--server.address','127.0.0.1','--server.port','8519','--browser.gatherUsageStats','false']
        child=subprocess.Popen(command,cwd=ROOT,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        print('Starting SchemaPilot at '+('http://127.0.0.1:8521/docs' if args.api else 'http://127.0.0.1:8519')+'. Keep this terminal open. Ctrl+C stops this project runtime.',flush=True)
        try:child.wait()
        except KeyboardInterrupt:
            import psutil
            try:children=psutil.Process(child.pid).children(recursive=True)
            except psutil.NoSuchProcess:children=[]
            for process in reversed(children):
                try:process.terminate()
                except psutil.NoSuchProcess:pass
            _,alive=psutil.wait_procs(children,timeout=10)
            for process in alive:process.kill()
            if child.poll() is None:child.terminate()
            child.wait(timeout=15)
