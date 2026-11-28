"""Export actual official audio-stage candidates to the existing local viewer."""
from pathlib import Path
import copy
import hashlib
import json
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]


def main():
    scene = ROOT / 'outputs/fall-audio-stage'
    execution = json.loads((scene / 'execution.json').read_text(encoding='utf8'))
    assert execution['status'] == 'complete' and all(execution['checks'].values())
    summary = json.loads((scene / 'audio/summary.json').read_text(encoding='utf8'))
    choices = json.loads((scene / 'spatial/choice.json').read_text(encoding='utf8'))
    candidates = summary['items'][0]['candidates']
    assert len(candidates) == 3 and len(choices) == 1
    options, exports = [], []
    for i, candidate in enumerate(candidates):
        relative = f'local-scenes/fall-audio-{i}'
        destination = ROOT / 'app' / relative
        for folder in ['3d', 'audio', 'render_cfg']:
            (destination / folder).mkdir(parents=True, exist_ok=True)
        source_assets = ROOT / 'app/local-scenes/fall'
        for name in ['3d/gaussian.ply', 'input.jpg', 'distant-backdrop.png']:
            shutil.copy2(source_assets / name, destination / name)
        item = copy.deepcopy(choices[0])
        for key in ['pcd', 'pcd_points', 'pcd_points_down', 'pcd_weights']:
            reference = item[key].replace('\\', '/')
            if not reference.startswith('spatial/'):
                reference = 'spatial/' + reference
            target = reference.removeprefix('spatial/')
            (destination / 'render_cfg' / target).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(scene / reference, destination / 'render_cfg' / target)
            item[key] = target
        audio_path = scene / candidate['path']['path']
        item['audio_path'] = audio_path.name
        shutil.copy2(audio_path, destination / 'audio' / audio_path.name)
        (destination / 'render_cfg/choice.json').write_text(json.dumps([item], indent=2), encoding='utf8')
        options.append(f'<option value="{relative}">单图瀑布 · 官方音频候选 {i+1}</option>')
        exports.append({'candidate': i, 'audio_sha256': hashlib.sha256(audio_path.read_bytes()).hexdigest(),
                        'app_scene': relative, 'audio_path': audio_path.name})
    html = (ROOT / 'app/fall.html').read_text(encoding='utf8')
    html = html.replace('local-scenes/fall/', 'local-scenes/fall-audio-0/')
    html = re.sub(r'<select id="GsceneSelect">.*?</select>', '<select id="GsceneSelect">' + ''.join(options) + '</select>', html, flags=re.S)
    html = html.replace('SonoWorld 本机实验 · 单图瀑布', 'SonoWorld 本机实验 · 官方音频阶段')
    html = html.replace('max-height: 500px;', 'max-height: 1500px;')
    html = html.replace('声音由 MMAudio 生成。', '声音经过官方音频阶段生成与处理，可切换三个候选后重新加载。')
    previews = ''.join(f'<div>候选 {i+1} · 不含空间衰减的直接试听<audio controls preload="none" style="width:100%" src="{e["app_scene"]}/audio/{e["audio_path"]}"></audio></div>' for i,e in enumerate(exports))
    html = html.replace('<div id="localNote">', '<details style="font-size:11px;color:#bde4ff"><summary>试听三个生成候选</summary>' + previews + '</details><div id="localNote">')
    (ROOT / 'app/fall-stage.html').write_text(html, encoding='utf8')
    export_report = {'scope': 'Official audio stage on manual local inputs. Candidate 1 is the upstream primary; alternatives are offered for listening, not automatic quality ranking.',
                     'exports': exports, 'page_sha256': hashlib.sha256((ROOT / 'app/fall-stage.html').read_bytes()).hexdigest()}
    (ROOT / 'evidence/audio-stage-viewer-export.json').write_text(json.dumps(export_report, indent=2), encoding='utf8')
    print('Exported three real audio candidates to app/fall-stage.html.')


if __name__ == '__main__':
    main()
