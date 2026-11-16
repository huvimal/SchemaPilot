"""Actual UI clarification and stale-proposal binding, against the dedicated database."""
import json
from streamlit.testing.v1 import AppTest
from local_runtime import local_database
from dbctl import ROOT


if __name__=='__main__':
    with local_database():
        app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=120).run()
        app.text_area[0].set_value('What is total paid revenue?')
        next(b for b in app.button if b.label=='Propose SQL').click().run(timeout=120)
        assert not app.exception and not app.error
        next(s for s in app.selectbox if s.label=='Confirm intended metric').set_value('revenue').run()
        next(s for s in app.selectbox if s.label=='Confirm period').set_value('2025').run()
        next(b for b in app.button if b.label=='Create proposal from my selection').click().run(timeout=120)
        next(b for b in app.button if b.label=='Run reviewed SQL').click().run(timeout=120)
        assert not app.exception and not app.error
        rows=app.dataframe[-1].value.to_dict(orient='records')
        from evaluate import expected
        assert rows==expected('revenue',2025)
        app.text_area[0].set_value('Show the product catalog.').run()
        assert not any(b.label=='Run reviewed SQL' for b in app.button)
        assert any('changed' in w.value for w in app.warning)
        path=ROOT/'reports/clarification-ui.json'
        path.write_text(json.dumps({'human_confirmed_result':rows,'stale_proposal_blocked':True,
            'scope':'Actual UI/model/database. Human-selected result is not automatic model accuracy.'},indent=2),encoding='utf-8')
        print('Actual human clarification and stale-proposal checks passed.',flush=True)
