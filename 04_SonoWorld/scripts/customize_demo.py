"""Apply documented local usability and audio fixes to the preserved demo."""
from pathlib import Path
import re
ROOT=Path(__file__).resolve().parents[1]
APP=ROOT/'app'
html=(ROOT/'code/official_demo.html').read_text(encoding='utf8')
html=re.sub(r'<link[^>]+href="https://fonts\.googleapis\.com[^>]+>','',html)
html=re.sub(r'<script\b[^>]*>.*?</script>',lambda m:'' if 'googletagmanager.com' in m.group(0) or 'gtag(' in m.group(0) else m.group(0),html,flags=re.S)
html=html.replace('https://unpkg.com/three@0.165.0/build/three.module.js','./vendor/three/build/three.module.js').replace('https://unpkg.com/three@0.165.0/examples/jsm/','./vendor/three/examples/jsm/').replace('https://cdn.jsdelivr.net/npm/@mkkellogg/gaussian-splats-3d@0.4.7/build/gaussian-splats-3d.module.js','./vendor/gaussian-splats-3d/build/gaussian-splats-3d.module.js')
html=re.sub(r'<select id="GsceneSelect">.*?</select>','<select id="GsceneSelect"><option value="real_scenes_eval/fountain-multi">官方喷泉 · Fountain</option></select>',html,flags=re.S)
html=html.replace('Interactive Demo of paper "SonoWorld: From One Image to a 3D Audio-Visual Scene"','SonoWorld · 本地喷泉复现 <small style="font-size:12px;opacity:.75">官方资产 · 本地实时渲染 · 请戴耳机</small>')
html=re.sub(r'<title>.*?</title>','<title>SonoWorld · 本地喷泉复现</title>',html)
translations={
    '>Load Scene<':'>加载喷泉场景<','>Gaussian Scene<':'>演示场景<',
    '>Toggle Centroid Visibility<':'>显示 / 隐藏声源位置<','>Toggle Cluster Visibility<':'>显示 / 隐藏声源范围<',
    '>Reset Camera to Origin<':'>回到起点<','>Volume Audio<':'>区域声源<',
    '>Rendering Method<':'>声源空间化<','>Playback<':'>播放控制<',
    '>Pause<':'>暂停<','>Scene\n':'>场景\n','>Visualization\n':'>显示\n',
    '>Audio\n':'>声音\n','>Stereo Output\n':'>实际输出电平\n',
    '>Performance\n':'>运行状态\n','>Controls\n':'>操作方法\n',
    '>Move Forward/Backward<':'>前进 / 后退<','>Move Left/Right<':'>向左 / 向右<',
    '>Move Up/Down<':'>升高 / 降低<','>Look Around<':'>点击画面后转头；Esc 释放鼠标<',
    '>Play/Pause Audio<':'>暂停 / 继续声音<','>Callback Time (Last):<':'>画面更新（上帧）:<',
    '>Callback Time (Avg):<':'>画面更新（均值）:<','>Sample Rate:<':'>音频采样率:<',
    '>Buffer Size:<':'>名义缓冲长度:<','>Buffer Latency:<':'>估算缓冲时间:<',
    'Loading scene...':'正在加载本地喷泉，请稍候…',
}
for old,new in translations.items():html=html.replace(old,new)
html=html.replace("this.textContent = volumeAudio ? 'Volume Audio' : 'Point Audio';","this.textContent = volumeAudio ? '区域声源' : '点声源';")
html=html.replace("playBtn.textContent = 'Play';","playBtn.textContent = '播放';").replace("? 'Pause' : 'Play';","? '暂停' : '播放';")
html=html.replace("let useHRIR = false;", "let useHRIR = true;")
html=html.replace("let audioCtx = null;", "let audioCtx = null; let masterGain = null; let recordingBus = null; let outputAnalyser = null; let soloLabel = null; let demoTour = null; let nativeMaster = null; let foaMaster = null; let spatialMode = 'native-hrtf'; const frameTimes = []; let previousFrame = 0;")
html=html.replace('        updatePlayButton();\n        updateAudioMetrics();', '''        masterGain = audioCtx.createGain();
        masterGain.gain.value = Number(document.getElementById('masterVolume').value) / 100;
        masterGain.connect(audioCtx.destination);
        nativeMaster = audioCtx.createGain(); nativeMaster.gain.value = spatialMode === 'native-hrtf' ? 1 : 0; nativeMaster.connect(masterGain);
        foaMaster = audioCtx.createGain(); foaMaster.gain.value = spatialMode === 'official-foa' ? 1 : 0; foaMaster.connect(masterGain);
        recordingBus = audioCtx.createMediaStreamDestination();
        masterGain.connect(recordingBus);
        outputAnalyser = audioCtx.createAnalyser();
        outputAnalyser.fftSize = 2048;
        masterGain.connect(outputAnalyser);
        await audioCtx.resume();
        updatePlayButton();
        updateAudioMetrics();''')
html=html.replace('binauralMerger.connect(audioCtx.destination);','binauralMerger.connect(foaMaster);')
html=html.replace('srcNode.connect(gain).connect(stereoPan).connect(audioCtx.destination);','srcNode.connect(gain).connect(stereoPan).connect(foaMaster);')
html=html.replace("          // useHRIR = true;", "          useHRIR = true;")
html=html.replace("        } else {\n          // hrirBtn.textContent = 'HRIR Unavailable';", "        } else {\n          throw new Error('双耳滤波器加载失败，停止加载；未自动退回普通声像。');\n          // hrirBtn.textContent = 'HRIR Unavailable';")
html=html.replace("          pos: new THREE.Vector3(...centroid),", "          class_label, audio_path, pos: new THREE.Vector3(...centroid),")
html=html.replace('        staticSources.push({', '''        const nativeGain = audioCtx.createGain();
        const nativePanner = audioCtx.createPanner();
        nativePanner.panningModel = 'HRTF';
        nativePanner.distanceModel = 'inverse';
        nativePanner.rolloffFactor = 0; // distance weighting is applied exactly once in nativeGain
        nativePanner.positionX.value = centroid[0];
        nativePanner.positionY.value = centroid[1];
        nativePanner.positionZ.value = centroid[2];
        srcNode.connect(nativeGain).connect(nativePanner).connect(nativeMaster);
        staticSources.push({ nativeGain, nativePanner,''')
# Three.js local axes: right +X, up +Y, forward -Z. FOA: front X, left Y, up Z.
html=html.replace('X: x,                // X channel (left-right)','X: -z,               // FOA front').replace('Y: y,                // Y channel (front-back)','Y: -x,               // FOA left').replace('Z: z,                // Z channel (up-down)','Z: y,                // FOA up')
# Cluster coefficients already contain distance weighting; avoid applying it twice.
html=html.replace('s.gain.gain.value = foa.gain;', 's.gain.gain.value = 1.0; // attenuation is already in the FOA coefficients')
# The original camera up vector disagreed with its own yaw/pitch controls.
html=html.replace('camera.up = new THREE.Vector3().fromArray([0, 0, 1]).normalize();','camera.up = new THREE.Vector3(0, 1, 0);')
# Keep the full 2M-splat scene; avoid a second copy solely for the minimap.
html=html.replace('scheduleMinimapLoad(selectedScene, 0);','setMinimapLoading(false); // local low-memory mode: no duplicate minimap scene')
html=html.replace('<style>','<style>\n#minimap{display:none!important} #localStatus{font-size:12px;line-height:1.65;color:#bde4ff;margin:8px 0} .local-actions{display:flex;gap:8px;margin:8px 0} .local-actions button{flex:1} #localNote{font-size:11px;line-height:1.6;color:#aab3c5} #fatalError{position:fixed;bottom:18px;left:330px;right:25px;padding:12px;background:#6b2020;z-index:100;display:none}\n',1)
html=html.replace('<button id="loadGaussianScene">加载喷泉场景</button>', '''<button id="loadGaussianScene">加载喷泉场景</button>
        <div id="localStatus" role="status">点击加载。模型与声音都来自本地。</div>
        <div id="localNote">WASD 移动，点击画面后用鼠标转头，Esc 释放。<br>这是官方预生成资产的渲染复现；尚未执行单图生成或物体接触发声。</div>
        <div class="local-actions"><button id="localTour">自动走近 / 转头</button><button id="localSolo">只听喷泉</button></div>
        <label for="spatialMode">双耳渲染方式</label>
        <select id="spatialMode"><option value="native-hrtf">浏览器 HRTF · 默认试听</option><option value="official-foa">官方 FOA 滤波器 · 实验对照</option></select>
        <div id="modeNote" style="font-size:11px;color:#aab3c5;margin:6px 0">默认使用原生双耳定位；原始 FOA 滤波器有饱和样本，仅保留对照。</div>
        <label for="masterVolume">总音量 <span id="volumeValue">35%</span></label>
        <input id="masterVolume" type="range" min="0" max="100" value="35" style="width:100%">
        <div id="localFps" class="small">尚未加载</div>''')
html=html.replace('<body>','<body><div id="fatalError" role="alert"></div>')
html=html.replace('    function update() {\n      const cbStart', '''    function update() {
      const now = performance.now();
      if (previousFrame) { frameTimes.push(now - previousFrame); if (frameTimes.length > 600) frameTimes.shift(); }
      previousFrame = now;
      if (demoTour) applyDemoTour(now);
      const cbStart''')
html=html.replace('      prevPos.copy(camera.position);\n\n      if (hasScene)', '''      for (const source of staticSources) {
        if (soloLabel && source.class_label !== soloLabel) source.gain.gain.value = 0;
      }
      updateNativeSpatialization();
      updateOutputMeter();
      prevPos.copy(camera.position);

      if (hasScene)''')
html=html.replace('        setMainLoading(false);\n      } catch (err)', '''        setMainLoading(false);
        document.getElementById('localStatus').textContent = `已加载 · ${staticSources.length} 路声源 · ${spatialMode === 'native-hrtf' ? '浏览器 HRTF 双耳' : '官方 FOA 滤波器对照'} · 本地资源`;
      } catch (err)''')
html=html.replace("        console.error('Failed to load scene:', err);", "        console.error('Failed to load scene:', err); showFatal(err.message);")
html=html.replace('if (s.stereoPan) {', 'if (s.nativeGain) s.nativeGain.disconnect();\n        if (s.nativePanner) s.nativePanner.disconnect();\n        if (s.stereoPan) {')
html=html.replace('FOA encoding for a point source (N3D normalization)', 'FOA encoding for a point source (W=1/sqrt(2), unit directional components)')
extension=(ROOT/'scripts/viewer_extensions.js').read_text(encoding='utf8')
position=html.rfind('</script>')
html=html[:position]+extension+'\n'+html[position:]
(APP/'index.html').write_text(html,encoding='utf8')
print('Customized local viewer written.')
