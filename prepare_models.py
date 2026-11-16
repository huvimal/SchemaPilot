"""Pinned open models. Reuse verified local encoder artifacts, or export independently."""
import hashlib
import json
import shutil
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PRIVATE = ROOT / 'private'
ENCODER = 'sentence-transformers/paraphrase-MiniLM-L3-v2'
ENC_REV = '4ca70771034acceecb2e72475f72050fcdde4ddc'
ENC_SHA = 'cf1e4e2d420c664973037c3c73125d7a8fc69952495093ef8f50596f8943a433'
T5 = 'osllmai/text-to-sql'
T5_REV = 'c09153af036a491cafacc27e2ef505bbed66bc49'
T5_SHA = 'df122fa24fb05e57260b5809b5c6a6670f9b1808a1d4dae4b28befe50b6ba93a'


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1024*1024), b''):
            h.update(b)
    return h.hexdigest()


def fetch(model, revision, names, dest, weight_sha):
    dest.mkdir(parents=True, exist_ok=True)
    for name in names:
        path = dest / name
        if path.exists() and (name != 'model.safetensors' or sha(path) == weight_sha):
            continue
        with urllib.request.urlopen(f'https://huggingface.co/{model}/resolve/{revision}/{name}', timeout=120) as r, path.with_suffix('.part').open('wb') as f:
            for chunk in iter(lambda: r.read(1024*1024), b''):
                f.write(chunk)
        path.with_suffix('.part').replace(path)
        print('Downloaded', model, name, flush=True)
    if sha(dest / 'model.safetensors') != weight_sha:
        raise ValueError('Pinned pretrained weight checksum mismatch')
    manifest = {'model': model, 'revision': revision, 'files': {n: sha(dest/n) for n in names}}
    (dest/'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')


def encoder():
    out = PRIVATE/'encoder'
    out.mkdir(parents=True, exist_ok=True)
    source = ROOT.parent/'ServeBench/private'
    if (source/'export.json').exists():
        meta = json.loads((source/'export.json').read_text(encoding='utf-8'))
        base = json.loads((source/'base/manifest.json').read_text(encoding='utf-8'))
        if meta['revision'] != ENC_REV or meta['base_weights_sha256'] != ENC_SHA:
            raise ValueError('Wrong local encoder provenance')
        for src, dst, expected in [(source/'encoder-fp32.onnx', out/'encoder.onnx', meta['files']['encoder-fp32.onnx']),
            (source/'base/tokenizer.json', out/'tokenizer.json', base['files']['tokenizer.json']['sha256'])]:
            if sha(src) != expected:
                raise ValueError('Local encoder checksum mismatch')
            shutil.copy2(src, dst)
        shutil.copy2(source/'base/README.md', out/'UPSTREAM_MODEL_CARD.md')
    else:
        fetch(ENCODER, ENC_REV, ['config.json','model.safetensors','tokenizer.json','tokenizer_config.json','special_tokens_map.json','vocab.txt','README.md'], PRIVATE/'encoder-base', ENC_SHA)
        import torch
        from transformers import AutoModel, AutoTokenizer
        class MeanEncoder(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.model = AutoModel.from_pretrained(PRIVATE/'encoder-base', local_files_only=True, trust_remote_code=False, use_safetensors=True, attn_implementation='eager')
            def forward(self, input_ids, attention_mask, token_type_ids):
                states = self.model(input_ids=input_ids, attention_mask=attention_mask, token_type_ids=token_type_ids).last_hidden_state
                mask = attention_mask.unsqueeze(-1).float()
                return torch.nn.functional.normalize((states*mask).sum(1)/mask.sum(1).clamp(min=1e-9), p=2, dim=1)
        tok = AutoTokenizer.from_pretrained(PRIVATE/'encoder-base', local_files_only=True)
        batch = tok(['A sales question'], return_tensors='pt')
        torch.onnx.export(MeanEncoder().eval(), tuple(batch[k] for k in ('input_ids','attention_mask','token_type_ids')), str(out/'encoder.onnx'),
            input_names=['input_ids','attention_mask','token_type_ids'], output_names=['embeddings'],
            dynamic_axes={k:{0:'batch',1:'sequence'} for k in batch}|{'embeddings':{0:'batch'}}, opset_version=17, dynamo=False, external_data=False)
        shutil.copy2(PRIVATE/'encoder-base/tokenizer.json',out/'tokenizer.json')
        shutil.copy2(PRIVATE/'encoder-base/README.md',out/'UPSTREAM_MODEL_CARD.md')
    (out/'manifest.json').write_text(json.dumps({'model':ENCODER,'revision':ENC_REV,'base_weights_sha256':ENC_SHA,
        'files':{n:sha(out/n) for n in ['encoder.onnx','tokenizer.json']}},indent=2),encoding='utf-8')
    print('Verified encoder artifacts ready',flush=True)


if __name__ == '__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('--t5',action='store_true')
    args=p.parse_args()
    PRIVATE.mkdir(exist_ok=True)
    encoder()
    if args.t5:
        fetch(T5,T5_REV,['config.json','model.safetensors','tokenizer_config.json','special_tokens_map.json','spiece.model','README.md'],PRIVATE/'t5',T5_SHA)
