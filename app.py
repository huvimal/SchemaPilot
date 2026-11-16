import json
from pathlib import Path
import streamlit as st

ROOT=Path(__file__).resolve().parent


@st.cache_resource
def planner():
    from planner import Planner
    return Planner()


@st.cache_resource
def experimental():
    from experimental import T5Proposer
    return T5Proposer()


def main():
    st.set_page_config(page_title='SchemaPilot',layout='wide')
    st.title('SchemaPilot')
    st.caption('English sales question → inspectable SQL proposal → PostgreSQL read-only result')
    st.info('Fictional sales data. Default mode matches eight curated analytics plans with a real local embedding model; it does not generate arbitrary SQL. Review proposals before execution.')
    mode=st.selectbox('Mode',['Semantic catalog','Experimental T5'])
    question=st.text_area('English question','Plot monthly paid sales totals in 2025.',max_chars=500)
    limit=st.slider('Maximum returned rows',1,100,50)
    if st.button('Propose SQL'):
        st.session_state.pop('proposal',None)
        try:
            with st.spinner('Preparing a local proposal...'):
                result=(planner() if mode=='Semantic catalog' else experimental()).propose(question)
            st.session_state.proposal={'question':question,'mode':mode,'value':result}
        except Exception as exc:
            st.error(f'Proposal unavailable: {type(exc).__name__}: {exc}')
    saved=st.session_state.get('proposal')
    if saved:
        result=saved['value']
        if saved['question']!=question or saved['mode']!=mode:
            st.warning('Question/mode changed. Generate a new proposal before executing.')
            return
        if result['status']!='proposed':
            st.warning(result.get('reason','Proposal was not accepted'))
            st.json(result)
            if mode=='Semantic catalog' and result['status']=='clarify':
                from catalog import PLANS,compile_plan
                metric=st.selectbox('Confirm intended metric',list(PLANS))
                period=st.selectbox('Confirm period',['2024','2025','All time']) if metric not in ('products','customer_count') else None
                if period is None:
                    st.caption('Static records have no creation-date field; this selection uses the current snapshot without a period filter.')
                if st.button('Create proposal from my selection'):
                    from database import schema
                    year=None if period is None or period=='All time' else int(period)
                    actual=schema()
                    st.session_state.proposal={'question':question,'mode':mode,'value':{'status':'proposed',
                        'mode':'human-confirmed catalog selection, not automatic model success','plan':metric,'year':year,
                        'sql':compile_plan(metric,year),'retrieved_schema':{t:actual[t] for t in PLANS[metric]['tables']},
                        'business_rule':'Human chose the metric/period. Paid orders only for revenue/spending/units; static product/customer records have no date filter.'}}
                    st.rerun()
        else:
            st.code(result['sql'],language='sql')
            st.caption(result.get('business_rule','Experimental SQL can be semantically wrong even when it passes validation.'))
            with st.expander('Retrieved database schema and proposal evidence'):
                st.json(result)
            if st.button('Run reviewed SQL'):
                try:
                    from database import execute
                    outcome=execute(result['sql'],limit)
                    st.dataframe(outcome['rows'],hide_index=True)
                    st.caption(f"{outcome['row_count']} rows; {outcome['seconds']:.3f} seconds; PostgreSQL READ ONLY transaction. Money is serialized as decimal strings.")
                    if outcome['truncated']:
                        st.warning('Additional rows were omitted by the enforced limit.')
                    st.download_button('Download result JSON',json.dumps(outcome,indent=2),'schemapilot-result.json','application/json')
                except Exception as exc:
                    st.error(f'Query rejected/failed: {type(exc).__name__}: {exc}')
    path=ROOT/'benchmarks/run-v1.json'
    if path.exists():
        with st.expander('Frozen local evaluation'):
            report=json.loads(path.read_text(encoding='utf-8'))
            st.json(report['summary'])
            st.caption('Small authored set, fictional database, no production or universal SQL-accuracy claim.')


if __name__=='__main__':
    main()
