"""Cache the official text encoder and vocoder using HTTP, not stalled Xet transfer."""
from pathlib import Path
import hashlib, json, os, time, urllib.request
ROOT=Path(__file__).resolve().parents[1]
os.environ['HF_HOME']=str(ROOT/'.tools/model-cache/huggingface')
os.environ['HF_HUB_DISABLE_XET']='1'
from huggingface_hub import get_hf_file_metadata, hf_hub_url

def fetch(repo, filename, metadata):
    cache=Path(os.environ['HF_HOME'])/'hub'/('models--'+repo.replace('/','--'))
    target=cache/'snapshots'/metadata.commit_hash/filename
    if target.exists() and target.stat().st_size==metadata.size:return target
    partial=cache/'blobs'/(metadata.etag+'.incomplete')
    partial.parent.mkdir(parents=True,exist_ok=True)
    target.parent.mkdir(parents=True,exist_ok=True)
    offset=partial.stat().st_size if partial.exists() else 0
    url=hf_hub_url(repo,filename,revision=metadata.commit_hash)
    while offset<metadata.size:
        end=min(offset+32*1024*1024,metadata.size)-1
        for attempt in range(3):
            try:
                req=urllib.request.Request(url,headers={'Range':f'bytes={offset}-{end}'})
                with urllib.request.urlopen(req,timeout=60) as response:
                    if metadata.size>32*1024*1024:
                        assert response.status==206
                        assert response.headers['Content-Range']==f'bytes {offset}-{end}/{metadata.size}'
                    chunk=response.read(end-offset+1)
                    assert len(chunk)==end-offset+1, 'Incomplete range'
                break
            except (OSError,AssertionError):
                if attempt==2:raise
        with partial.open('ab') as stream:stream.write(chunk)
        offset+=len(chunk)
        print(f'{filename}: {offset/2**30:.2f}/{metadata.size/2**30:.2f} GiB',flush=True)
    h=hashlib.sha256()
    with partial.open('rb') as stream:
        for chunk in iter(lambda:stream.read(4*1024*1024),b''):h.update(chunk)
    if len(metadata.etag)==64:assert h.hexdigest()==metadata.etag, 'Remote SHA256 mismatch'
    partial.replace(target)
    (cache/'refs').mkdir(exist_ok=True)
    (cache/'refs/main').write_text(metadata.commit_hash,encoding='utf8')
    return target

def main():
    assets=[('apple/DFN5B-CLIP-ViT-H-14-384','open_clip_config.json'),
            ('apple/DFN5B-CLIP-ViT-H-14-384','open_clip_pytorch_model.bin'),
            ('nvidia/bigvgan_v2_44khz_128band_512x','config.json'),
            ('nvidia/bigvgan_v2_44khz_128band_512x','bigvgan_generator.pt')]
    records=[]
    for repo,filename in assets:
        print('Fetching',repo,filename,flush=True)
        metadata=get_hf_file_metadata(hf_hub_url(repo,filename))
        p=fetch(repo,filename,metadata)
        h=hashlib.sha256()
        with p.open('rb') as stream:
            for chunk in iter(lambda:stream.read(4*1024*1024),b''):h.update(chunk)
        assert p.stat().st_size==metadata.size
        if len(metadata.etag)==64:assert h.hexdigest()==metadata.etag
        records.append({'repo':repo,'filename':filename,'revision':metadata.commit_hash,
                        'bytes':p.stat().st_size,'sha256':h.hexdigest(),'remote_etag':metadata.etag})
        (ROOT/'evidence/audio-feature-checkpoints.json').write_text(json.dumps(records,indent=2),encoding='utf8')
        print('Cached and verified',filename,p.stat().st_size,flush=True)

if __name__=='__main__':main()
