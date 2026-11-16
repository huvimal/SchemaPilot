"""Keep database and clients in one supervised process tree for managed Windows sessions."""
from contextlib import contextmanager
import os
import subprocess
import time
from dbctl import BIN,DATA,PRIVATE,call


@contextmanager
def local_database():
    from database import connect
    existing=subprocess.run([str(BIN/'pg_ctl.exe'),'-D',str(DATA),'status'],capture_output=True).returncode==0
    process=None
    log=None
    try:
        if not existing:
            log=(PRIVATE/'postgres-supervised.log').open('a',encoding='utf-8')
            process=subprocess.Popen([str(BIN/'postgres.exe'),'-D',str(DATA)],stdout=log,stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        ready=False
        for _ in range(30):
            try:
                with connect(True,'postgres') as conn:conn.execute('SELECT 1')
                ready=True;break
            except Exception:
                if process and process.poll() is not None:break
                time.sleep(.2)
        if not ready:raise RuntimeError('Dedicated PostgreSQL unavailable; inspect private/postgres-supervised.log or close an existing project runtime.')
        yield
    finally:
        if process and process.poll() is None:
            call('pg_ctl','-D',DATA,'-m','fast','-w','stop')
            process.wait(timeout=15)
        if log:log.close()


if __name__=='__main__':
    from database import setup,schema,execute
    with local_database():
        setup()
        print('Visible reader tables:',sorted(schema()),flush=True)
        print(execute('SELECT COUNT(*) AS order_count FROM sales.orders'),flush=True)
