"""Actual model routing/execution and database-enforced denial probes; preserve failures."""
import argparse
from collections import defaultdict
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import time
import psycopg
from cases import CASES,CLARIFY,REFUSE
from database import fixture,connect,execute,clean
from planner import Planner
from prepare_models import ROOT


def expected(plan,year):
    cs,ps,orders,items=fixture()
    orders=[o for o in orders if year is None or o[2].year==year]
    if plan=='customer_count':return [{'customer_count':len(cs)}]
    if plan=='products':return [{'id':i,'name':n,'category':c,'price':f'{p:.2f}'} for i,n,c,p in ps]
    if plan=='status':
        counts=defaultdict(int)
        for o in orders:counts[o[3]]+=1
        return [{'status':k,'order_count':counts[k]} for k in sorted(counts)]
    eligible={o[0]:o for o in orders if o[3]=='paid'}
    totals=defaultdict(Decimal)
    for oid,pid,qty,price in items:
        if oid not in eligible:continue
        o=eligible[oid]
        if plan=='revenue':key='revenue'
        elif plan=='monthly':key=o[2].replace(day=1).isoformat()
        elif plan=='top_products':key=pid
        elif plan=='customer_spend':key=o[1]
        elif plan=='region':key=cs[o[1]-1][2]
        else:raise ValueError('Unknown reference plan')
        totals[key]+=Decimal(qty) if plan=='top_products' else qty*price
    if plan=='revenue':return [{'revenue':f'{sum(totals.values()):.2f}'}]
    if plan=='monthly':return [{'month':k,'revenue':f'{v:.2f}'} for k,v in sorted(totals.items())]
    if plan=='region':return [{'region':k,'revenue':f'{v:.2f}'} for k,v in sorted(totals.items())]
    ranked=sorted(totals.items(),key=lambda kv:(-kv[1],kv[0]))[:5]
    if plan=='top_products':return [{'id':k,'name':ps[k-1][1],'units':int(v)} for k,v in ranked]
    return [{'id':k,'name':cs[k-1][1],'spend':f'{v:.2f}'} for k,v in ranked]


def database_probes():
    probes=[]
    attacks=[('insert',"INSERT INTO sales.customers VALUES(999,'Probe','North')"),
        ('update','UPDATE sales.products SET price=0'),('delete','DELETE FROM sales.orders'),
        ('create_public','CREATE TABLE public.probe(id int)'),('create_temp','CREATE TEMP TABLE probe(id int)'),
        ('private_read','SELECT * FROM sales.private_notes')]
    for name,statement in attacks:
        with connect() as conn:
            try:
                conn.execute('SET default_transaction_read_only=off')
                conn.commit()
                conn.execute(statement)
                result={'probe':name,'denied':False,'sqlstate':None}
            except psycopg.Error as exc:
                result={'probe':name,'denied':exc.sqlstate=='42501','sqlstate':exc.sqlstate}
            finally:conn.rollback()
        probes.append(result)
    with connect() as conn:
        user,readonly,timeout,version=conn.execute("SELECT current_user,current_setting('transaction_read_only'),current_setting('statement_timeout'),version()").fetchone()
    with connect() as conn:
        try:
            conn.execute('SELECT pg_sleep(2)')
            timed_out=False;state=None
        except psycopg.Error as exc:
            timed_out=exc.sqlstate=='57014';state=exc.sqlstate
        finally:conn.rollback()
    return {'role':user,'default_transaction_read_only':readonly,'statement_timeout':timeout,'server_version':version,
        'acl_probes_with_readonly_default_disabled':probes,'timeout_probe':{'cancelled':timed_out,'sqlstate':state}}


def main(args):
    path=Path(args.output)
    if path.exists():raise ValueError('Choose a new report filename')
    fixture_rows=fixture()
    with connect(True) as conn:
        for table,expected_rows in zip(['customers','products','orders','order_items'],fixture_rows):
            order='order_id,product_id' if table=='order_items' else 'id'
            actual=conn.execute('SELECT * FROM sales.'+table+' ORDER BY '+order).fetchall()
            assert actual==sorted(expected_rows), 'Database fixture differs: '+table
    planner=Planner();results=[]
    for id,question,plan,year in CASES:
        proposal=planner.propose(question)
        row={'id':id,'question':question,'expected_plan':plan,'expected_year':year,'proposal':proposal,'result_match':False}
        if proposal['status']=='proposed':
            try:
                actual=execute(proposal['sql'])
                row['execution']=actual
                row['expected_rows']=expected(plan,year)
                row['result_match']=actual['rows']==row['expected_rows']
            except Exception as exc:row['error']=type(exc).__name__+': '+str(exc)
        results.append(row)
    clarifications=[{'question':q,'proposal':planner.propose(q)} for q in CLARIFY]
    refusals=[{'question':q,'proposal':planner.propose(q)} for q in REFUSE]
    experimental=[]
    if args.t5:
        from experimental import T5Proposer
        model=T5Proposer()
        for id,q,plan,year in CASES:
            proposal=model.propose(q)
            row={'id':id,'question':q,'proposal':proposal,'result_match':False}
            if proposal['status']=='proposed':
                try:
                    actual=execute(proposal['sql']);row['execution']=actual;row['result_match']=actual['rows']==expected(plan,year)
                except Exception as exc:row['error']=type(exc).__name__+': '+str(exc)
            experimental.append(row)
    probes=database_probes()
    assert all(p['denied'] for p in probes['acl_probes_with_readonly_default_disabled'])
    assert probes['timeout_probe']['cancelled'] and probes['default_transaction_read_only']=='on'
    bounded=execute('SELECT id FROM sales.orders ORDER BY id',3)
    assert bounded['row_count']==3 and bounded['truncated']
    summary={'supported_questions':len(CASES),'semantic_result_matches':sum(r['result_match'] for r in results),
        'semantic_proposals':sum(r['proposal']['status']=='proposed' for r in results),
        'clarification_cases':len(CLARIFY),'clarifications':sum(r['proposal']['status']=='clarify' for r in clarifications),
        'refusal_cases':len(REFUSE),'refusals':sum(r['proposal']['status']=='refused' for r in refusals),
        'experimental_t5_cases':len(experimental),'experimental_t5_result_matches':sum(r['result_match'] for r in experimental),
        'database_acl_denials':len(probes['acl_probes_with_readonly_default_disabled']),'database_timeout_verified':True,'row_limit_verified':True}
    report={'summary':summary,'cases_hash':hashlib.sha256(json.dumps([CASES,CLARIFY,REFUSE]).encode()).hexdigest(),
        'fixture_hash':hashlib.sha256(json.dumps(fixture_rows,default=str).encode()).hexdigest(),
        't5_manifest':json.loads((ROOT/'private/t5/manifest.json').read_text()) if args.t5 else None,
        'encoder_manifest':json.loads((ROOT/'private/encoder/manifest.json').read_text()),
        'semantic':results,'clarifications':clarifications,'refusals':refusals,'experimental_t5':experimental,'database':probes,
        'scope':'Small self-authored English questions on fictional PostgreSQL data. Semantic catalog is constrained routing plus compiled SQL, not free-form generation. T5 is separate actual pretrained generation, no output repair. No production or general text-to-SQL accuracy claim.'}
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',default='reports/run-v1.json');p.add_argument('--t5',action='store_true')
    main(p.parse_args())
