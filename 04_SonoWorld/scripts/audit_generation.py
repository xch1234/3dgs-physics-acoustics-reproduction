"""Record the full-generation prerequisites without exposing credentials."""
from pathlib import Path
import datetime, importlib.util, json, os, subprocess, urllib.error, urllib.request

ROOT=Path(__file__).resolve().parents[1]

def main():
    import torch
    dependencies={name:bool(importlib.util.find_spec(name)) for name in
                  ['geocalib','moge','diffusers','sam3','mmaudio','gsplat','soundfile','plyfile']}
    access={}
    for model,filename in [('black-forest-labs/FLUX.1-Fill-dev','model_index.json'),('facebook/sam3','config.json')]:
        request=urllib.request.Request(f'https://huggingface.co/{model}/resolve/main/{filename}',method='HEAD')
        try:
            with urllib.request.urlopen(request,timeout=30) as response: status=response.status
        except urllib.error.HTTPError as exc:status=exc.code
        except OSError as exc:status=type(exc).__name__
        access[model]={'unauthenticated_http_status':status}
    wsl=subprocess.run(['wsl','-d','Ubuntu1','--','true'],capture_output=True,timeout=30)
    raw=wsl.stdout+wsl.stderr
    text=raw.decode('utf-16-le',errors='replace') if b'\x00' in raw else raw.decode(errors='replace')
    result={
        'timestamp_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'full_generation_complete':False,
        'six_official_generation_stages':['outpainting','understanding','visual_scene','segmentation','audio_generation','spatial_config'],
        'runtime':{'torch':torch.__version__,'cuda_available':torch.cuda.is_available(),
                   'wsl_exit_code':wsl.returncode,'wsl_diagnostic':text.strip()},
        'dependencies':dependencies,'model_access':access,
        'credentials_present':{key:bool(os.environ.get(key)) for key in ['OPENAI_API_KEY','HF_TOKEN','HUGGING_FACE_HUB_TOKEN']},
        'default_visual_backend':{'name':'Marble','mode':'manual','requires_returned_asset':'visual_scene/representation/marble/gaussian.ply'},
        'evidence_paths':['code/sonoworld/generate.py','code/sonoworld/configs/default.yaml',
                          'code/sonoworld/sonoworld/stages/visual_scene/marble.py'],
        'scope':'Browser demo checks do not establish any of the six generation stages as complete.'
    }
    path=ROOT/'evidence/generation-prerequisites.json'
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result,ensure_ascii=True,indent=2))

if __name__=='__main__':main()
