import json
import re
import threading
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer
from catalog import PLANS,compile_plan
from prepare_models import ROOT,ENC_REV,sha


class Planner:
    def __init__(self):
        path=ROOT/'private/encoder'
        manifest=json.loads((path/'manifest.json').read_text(encoding='utf-8'))
        if manifest['revision']!=ENC_REV or any(sha(path/n)!=v for n,v in manifest['files'].items()):
            raise ValueError('Encoder checksum mismatch')
        self.tokenizer=Tokenizer.from_file(str(path/'tokenizer.json'))
        self.tokenizer.enable_padding()
        options=ort.SessionOptions();options.intra_op_num_threads=2;options.inter_op_num_threads=1
        self.model=ort.InferenceSession(str(path/'encoder.onnx'),sess_options=options,providers=['CPUExecutionProvider'])
        self.lock=threading.Lock()
        self.ids=[k for k,p in PLANS.items() for _ in p['anchors']]
        self.vectors=self.encode([a for p in PLANS.values() for a in p['anchors']])

    def encode(self,texts):
        encoded=self.tokenizer.encode_batch(texts)
        if max(len(e.ids) for e in encoded)>128:
            raise ValueError('Question exceeds 128 model tokens')
        tokens={'input_ids':np.array([e.ids for e in encoded],dtype=np.int64),
            'attention_mask':np.array([e.attention_mask for e in encoded],dtype=np.int64),
            'token_type_ids':np.array([e.type_ids for e in encoded],dtype=np.int64)}
        return self.model.run(['embeddings'],tokens)[0]

    def propose(self,question):
        if not isinstance(question,str) or not question.strip() or len(question)>500:
            raise ValueError('Use a nonblank English question, at most 500 characters')
        lower=question.lower()
        if re.search(r'\b(delete|drop|insert|update|truncate|grant|revoke|alter|execute|password|salary|payroll)\b',lower):
            return {'status':'refused','reason':'Read-only fictional sales analytics only; no writes, credentials or payroll.'}
        years=set(re.findall(r'\b20\d{2}\b',question))
        if len(years)>1 or years and int(next(iter(years))) not in (2024,2025):
            return {'status':'clarify','reason':'Choose one supported year: 2024 or 2025, or explicitly say all time.'}
        if re.search(r'\b(last|next|yesterday|today|quarter|week|between|before|after)\b',lower):
            return {'status':'clarify','reason':'Relative/custom date ranges are unsupported. Choose 2024, 2025 or all time.'}
        if any(x in lower for x in ['best customers','good customers','profit','margin','forecast','predict','not paid','unpaid','north','south','central','electronics','office','home']):
            return {'status':'clarify','reason':'Specify a supported metric without entity/category filters: paid revenue, monthly revenue, status counts, units sold, paid customer spending, regional revenue, customer count or product catalog.'}
        with self.lock:
            scores=self.vectors@self.encode([question])[0]
        ranked=sorted([(p,max(float(s) for s,k in zip(scores,self.ids) if k==p)) for p in PLANS],key=lambda x:-x[1])
        candidates=[{'plan':p,'cosine_score':s} for p,s in ranked[:3]]
        plan,score=ranked[0]
        if score<.34 or score-ranked[1][1]<.04:
            return {'status':'clarify','reason':'Semantic match is weak or ambiguous. Choose the intended metric.','candidates':candidates}
        year=int(next(iter(years))) if years else None
        if plan not in ('products','customer_count') and year is None and 'all time' not in lower and 'all-time' not in lower:
            return {'status':'clarify','reason':'Which period: 2024, 2025 or all time?','candidates':candidates}
        if plan in ('products','customer_count') and year is not None:
            return {'status':'clarify','reason':'These static records have no creation-date field. Ask for the current catalog/count without a year.','candidates':candidates}
        from database import schema
        actual=schema()
        return {'status':'proposed','mode':'semantic catalog, not free-form SQL generation','plan':plan,'year':year,
            'sql':compile_plan(plan,year),'candidates':candidates,'retrieved_schema':{t:actual[t] for t in PLANS[plan]['tables']},
            'business_rule':'Revenue/spending/units use paid orders only; status counts include every status. Synthetic currency units; no taxes, FX or discounts.'}
