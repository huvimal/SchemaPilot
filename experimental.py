"""Optional actual pretrained T5 SQL proposal. Raw text is never silently repaired."""
import json
import threading
from prepare_models import ROOT,T5_SHA,T5_REV,sha


class T5Proposer:
    def __init__(self):
        import torch
        from transformers import T5Tokenizer,AutoModelForSeq2SeqLM
        path=ROOT/'private/t5'
        manifest=json.loads((path/'manifest.json').read_text(encoding='utf-8'))
        if manifest['revision']!=T5_REV or sha(path/'model.safetensors')!=T5_SHA or any(sha(path/n)!=s for n,s in manifest['files'].items()):
            raise ValueError('T5 source/checksum mismatch')
        torch.set_num_threads(2)
        self.tok=T5Tokenizer.from_pretrained(path,local_files_only=True)
        self.model=AutoModelForSeq2SeqLM.from_pretrained(path,local_files_only=True,trust_remote_code=False,use_safetensors=True).eval()
        self.lock=threading.Lock()

    def propose(self,question):
        import torch
        from database import schema
        from guard import validate
        if not question.strip() or len(question)>500:
            raise ValueError('Use 1–500 characters')
        actual=schema()
        context='; '.join('sales.'+t+' ('+', '.join(c['column']+' '+c['type'] for c in cs)+')' for t,cs in actual.items())
        prompt='translate English to SQL: '+question+' | schema: '+context
        inputs=self.tok(prompt,return_tensors='pt',truncation=False)
        if inputs.input_ids.shape[1]>512:
            raise ValueError('Experimental prompt too long')
        with self.lock,torch.inference_mode():
            output=self.model.generate(**inputs,max_new_tokens=96,num_beams=1,do_sample=False)
        raw=self.tok.decode(output[0],skip_special_tokens=True)
        try:
            checked=validate(raw)
            return {'status':'proposed','mode':'experimental pretrained T5; no output repair','sql':checked,'raw_output':raw,'retrieved_schema':actual}
        except ValueError as exc:
            return {'status':'rejected','mode':'experimental pretrained T5; no output repair','raw_output':raw,'reason':str(exc)}
