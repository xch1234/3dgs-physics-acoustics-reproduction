"""Check stage records and files; this is not a paper-quality evaluation."""
from pathlib import Path
import argparse, json

STAGES=('outpainting','understanding','visual_scene','segmentation','audio_generation','spatial_config')

def inspect(scene):
    source=scene/'scene_manifest.json'
    manifest=json.loads(source.read_text(encoding='utf8')) if source.exists() else {}
    results={}
    for name in STAGES:
        record=manifest.get('stages',{}).get(name,{})
        files={}
        for key,ref in record.get('outputs',{}).items():
            value=ref.get('path') if isinstance(ref,dict) else None
            path=Path(value) if value else None
            if path and not path.is_absolute():path=scene/path
            files[key]=bool(path and path.is_file() and path.stat().st_size>0)
        results[name]={'status':record.get('status','missing'),'outputs':files,
                       'record_and_outputs_present':record.get('status')=='done' and bool(files) and all(files.values())}
    return {'scene':str(scene),'manifest_present':source.exists(),'stages':results,
            'structural_complete':all(r['record_and_outputs_present'] for r in results.values()),
            'scope':'Necessary structural checks only. Output provenance, rendering, listening and paper metrics require separate validation.'}

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('scene',type=Path)
    parser.add_argument('--report',type=Path)
    args=parser.parse_args()
    result=inspect(args.scene.resolve())
    if args.report:
        args.report.parent.mkdir(parents=True,exist_ok=True)
        args.report.write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['structural_complete'] else 1)
