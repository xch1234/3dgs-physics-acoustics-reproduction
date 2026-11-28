"""Build a separate, clearly labelled viewer for the local single-view result."""
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[1]
html = (ROOT / 'app/index.html').read_text(encoding='utf8')
html = html.replace('SonoWorld · 本地喷泉复现', 'SonoWorld 本机实验 · 单图瀑布')
html = html.replace('官方资产 · 本地实时渲染 · 请戴耳机', '可见表面估计 · 新生成音频 · 请戴耳机')
html = html.replace('real_scenes_eval/fountain-multi', 'local-scenes/fall')
html = html.replace('官方喷泉 · Fountain', '单图瀑布 · 本机生成的可见表面')
html = html.replace('gaussian.compressed.ply', 'gaussian.ply')
html = html.replace('加载喷泉场景', '加载单图瀑布').replace('正在加载本地喷泉', '正在加载单图瀑布')
html = html.replace('只听喷泉', '只听瀑布').replace("soloLabel ? null : 'fountain'", "soloLabel ? null : 'waterfall'")
html = html.replace('这是官方预生成资产的渲染复现；尚未执行单图生成或物体接触发声。',
    '这张照片的可见表面由 MoGe 估计，声音由 MMAudio 生成。瀑布区域为人工标注，天空等无深度部分使用原图远景贴图。<br>仅支持原视角附近的小幅移动；侧后方没有补全。不是完整 SonoWorld 六阶段结果。')
html = html.replace('const nativeGain = audioCtx.createGain();', 'const nativeGain = audioCtx.createGain(); nativeGain.gain.value = 0;')
html = html.replace('const speed = 0.5;', 'const speed = 0.08;')
html = html.replace('const angle = elapsed >= 4 && elapsed < 12 ? Math.sin((elapsed - 4) * Math.PI / 4) * 1.15 : 0;',
    'const angle = elapsed >= 4 && elapsed < 12 ? Math.sin((elapsed - 4) * Math.PI / 4) * 0.24 : 0;')
html = html.replace('new THREE.PerspectiveCamera(65,', 'new THREE.PerspectiveCamera(57,')
html = html.replace('new THREE.SphereGeometry(0.3, 32, 32)', 'new THREE.SphereGeometry(0.06, 16, 16)')
build = json.loads((ROOT / 'outputs/fall-local/local-build.json').read_text(encoding='utf8'))
fx, fy = build['intrinsics'][0][0], build['intrinsics'][1][1]
backdrop_js = '''
    // Original-image background only: it has no measured or inferred depth.
    const backdropTexture = await new THREE.TextureLoader().loadAsync('local-scenes/fall/distant-backdrop.png');
    backdropTexture.colorSpace = THREE.SRGBColorSpace;
    const backdropMaterial = new THREE.MeshBasicMaterial({map:backdropTexture, alphaTest:0.5, depthWrite:false, toneMapped:false});
    const backdropMesh = new THREE.Mesh(new THREE.PlaneGeometry(WIDTH,HEIGHT), backdropMaterial);
    backdropMesh.position.z = -400;
    scene.add(backdropMesh);
'''.replace('WIDTH', str(400 / fx)).replace('HEIGHT', str(400 / fy))
html = html.replace("    const viewer = new GaussianSplats3D.Viewer({", backdrop_js + "\n    const viewer = new GaussianSplats3D.Viewer({", 1)
# An explicit link lets the user compare the image with its depth-derived view.
html = html.replace('<div id="localNote">', '<a href="local-scenes/fall/input.jpg" target="_blank" style="color:#bde4ff">查看原始照片</a><div id="localNote">')
(ROOT / 'app/fall.html').write_text(html, encoding='utf8')
print('Built app/fall.html with visible-surface and manual-mask disclosure.')
