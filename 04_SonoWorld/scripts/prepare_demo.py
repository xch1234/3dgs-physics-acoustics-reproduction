"""Download the author's Fountain demo and pinned browser libraries locally."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib, io, json, re, tarfile, urllib.request

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / 'app'
ORIGIN = 'https://humathe.github.io/sonoworld/'
SCENE = 'real_scenes_eval/fountain-multi/'
records = []

def fetch(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent':'SonoWorld-local-reproduction'}), timeout=60) as response:
                return response.read()
        except Exception:
            if attempt == 2: raise

def save(url, path):
    data = fetch(url)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return {'path':path.relative_to(ROOT).as_posix(), 'url':url,
            'bytes':len(data), 'sha256':hashlib.sha256(data).hexdigest()}

def main():
    APP.mkdir(parents=True, exist_ok=True)
    record = save(ORIGIN+'demo.html', ROOT/'code/official_demo.html')
    records.append(record)
    config_data = fetch(ORIGIN+SCENE+'render_cfg/choice.json')
    config_path = APP/SCENE/'render_cfg/choice.json'
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_bytes(config_data)
    records.append({'path':config_path.relative_to(ROOT).as_posix(), 'url':ORIGIN+SCENE+'render_cfg/choice.json', 'bytes':len(config_data), 'sha256':hashlib.sha256(config_data).hexdigest()})
    sources = json.loads(config_data)
    assets = {SCENE+'3d/gaussian.compressed.ply'}
    for source in sources:
        assets.add(SCENE+'audio/'+source['audio_path'])
        assets.add(SCENE+'render_cfg/'+source['pcd'])
    assets.update('HRIRs_FOA/FOA_'+channel+'.wav' for channel in 'WXYZ')
    def download(relative):
        result=save(ORIGIN+relative,APP/relative)
        print(f"Downloaded {relative}: {result['bytes']} bytes",flush=True)
        return result
    with ThreadPoolExecutor(max_workers=4) as pool:
        records.extend(pool.map(download, sorted(assets)))
    packages = [
        ('three','https://registry.npmjs.org/three/-/three-0.165.0.tgz'),
        ('gaussian-splats-3d','https://registry.npmjs.org/@mkkellogg/gaussian-splats-3d/-/gaussian-splats-3d-0.4.7.tgz'),
    ]
    for name,url in packages:
        data=fetch(url)
        with tarfile.open(fileobj=io.BytesIO(data),mode='r:gz') as archive:
            for member in archive.getmembers():
                if not member.isfile():continue
                relative=member.name.removeprefix('package/')
                allowed=relative in {'LICENSE','LICENSE.txt','package.json'} or relative.startswith('build/') or (name=='three' and relative.startswith('examples/jsm/'))
                if not allowed:continue
                dest=APP/'vendor'/name/relative
                assert dest.resolve().is_relative_to((APP/'vendor'/name).resolve())
                dest.parent.mkdir(parents=True,exist_ok=True)
                content=archive.extractfile(member).read()
                dest.write_bytes(content)
        records.append({'package':name,'url':url,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
        print('Installed local browser library '+name,flush=True)
    html=(ROOT/'code/official_demo.html').read_text(encoding='utf8')
    html=re.sub(r'<link[^>]+href="https://fonts\.googleapis\.com[^>]+>','',html)
    html=re.sub(r'<script\b[^>]*>.*?</script>',lambda m:'' if 'googletagmanager.com' in m.group(0) or 'gtag(' in m.group(0) else m.group(0),html,flags=re.S)
    html=html.replace('https://unpkg.com/three@0.165.0/build/three.module.js','./vendor/three/build/three.module.js')
    html=html.replace('https://unpkg.com/three@0.165.0/examples/jsm/','./vendor/three/examples/jsm/')
    html=html.replace('https://cdn.jsdelivr.net/npm/@mkkellogg/gaussian-splats-3d@0.4.7/build/gaussian-splats-3d.module.js','./vendor/gaussian-splats-3d/build/gaussian-splats-3d.module.js')
    (APP/'index.html').write_text(html,encoding='utf8')
    (ROOT/'docs/asset-manifest.json').write_text(json.dumps({'upstream_commit':'83e8ae8b738fb0a2d56d8cf15fe814c632adedcf','source_count':len(sources),'assets':records},ensure_ascii=False,indent=2),encoding='utf8')
    print('Local official demo assets ready.',flush=True)

if __name__=='__main__':main()
