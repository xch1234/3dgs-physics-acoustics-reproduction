"""Download and verify the official large-v2 MMAudio checkpoints."""
from pathlib import Path
import ast, hashlib, json, time, urllib.request
ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/'.tools/model-cache/mmaudio'

def digest(path, algorithm):
    h=hashlib.new(algorithm)
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(4*1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def main():
    module=ast.parse((ROOT/'code/MMAudio/mmaudio/utils/download_utils.py').read_text(encoding='utf8'))
    links=next(ast.literal_eval(n.value) for n in module.body if isinstance(n,ast.Assign)
               and any(isinstance(t,ast.Name) and t.id=='links' for t in n.targets))
    CACHE.mkdir(parents=True,exist_ok=True)
    records=[]
    for item in links:
        if item['name'] not in {'mmaudio_large_44k_v2.pth','v1-44.pth','synchformer_state_dict.pth'}:continue
        target=CACHE/item['name']
        partial=target.with_suffix(target.suffix+'.partial')
        if not target.exists() or digest(target,'md5')!=item['md5']:
            for attempt in range(3):
                offset=partial.stat().st_size if partial.exists() else 0
                req=urllib.request.Request(item['url'],headers={'Range':f'bytes={offset}-'} if offset else {})
                print(f"Downloading {item['name']} from {offset} bytes",flush=True)
                try:
                    with urllib.request.urlopen(req,timeout=60) as response:
                        resumed=response.status==206
                        if resumed:
                            assert response.headers['Content-Range'].startswith(f'bytes {offset}-')
                            expected=int(response.headers['Content-Range'].split('/')[-1])
                        else:
                            offset=0
                            expected=int(response.headers['Content-Length'])
                        previous=time.monotonic()
                        with partial.open('ab' if resumed else 'wb') as output:
                            while chunk:=response.read(4*1024*1024):
                                output.write(chunk)
                                offset+=len(chunk)
                                if time.monotonic()-previous>30:
                                    print(f"{item['name']}: {offset/2**30:.2f}/{expected/2**30:.2f} GiB",flush=True)
                                    previous=time.monotonic()
                    if partial.stat().st_size!=expected:continue
                    if digest(partial,'md5')!=item['md5']:raise ValueError('Official MD5 mismatch')
                    partial.replace(target)
                    break
                except OSError as error:
                    print(f'Transfer attempt {attempt+1}: {type(error).__name__}',flush=True)
                    if attempt==2:raise
            else:raise RuntimeError(f"Incomplete checkpoint: {item['name']}")
        assert digest(target,'md5')==item['md5']
        records.append({**item,'bytes':target.stat().st_size,'sha256':digest(target,'sha256'),'md5_verified':True})
        (ROOT/'evidence/mmaudio-checkpoints.json').write_text(json.dumps(records,indent=2),encoding='utf8')
        print(f"Verified {item['name']}",flush=True)

if __name__=='__main__':main()
