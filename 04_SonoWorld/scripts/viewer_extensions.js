
    // Local controls and instrumentation; no learned model is run in the viewer.
    let stereoAnalysers = null;
    let meterArrays = null;
    let lastMeterUpdate = 0;
    let observedPeak = 0;
    let lastRms = [0, 0];

    function updateNativeSpatialization() {
      if (!audioCtx || !nativeMaster) return;
      const listener=audioCtx.listener;
      const forward=new THREE.Vector3(0,0,-1).applyQuaternion(camera.quaternion);
      const up=new THREE.Vector3(0,1,0).applyQuaternion(camera.quaternion);
      for (const [name,value] of Object.entries({positionX:camera.position.x,positionY:camera.position.y,positionZ:camera.position.z,
        forwardX:forward.x,forwardY:forward.y,forwardZ:forward.z,upX:up.x,upY:up.y,upZ:up.z})) listener[name].value=value;
      for (const source of staticSources) {
        const attenuation=volumeAudio ? computeFOACluster(camera,source.points.geometry).gain : 1/Math.max(1,source.pos.distanceTo(camera.position));
        source.nativeGain.gain.setTargetAtTime(soloLabel && source.class_label!==soloLabel ? 0 : attenuation,audioCtx.currentTime,0.015);
      }
    }
    document.getElementById('spatialMode').addEventListener('change', event=>{
      spatialMode=event.target.value;
      if(nativeMaster)nativeMaster.gain.setTargetAtTime(spatialMode==='native-hrtf'?1:0,audioCtx.currentTime,0.03);
      if(foaMaster)foaMaster.gain.setTargetAtTime(spatialMode==='official-foa'?1:0,audioCtx.currentTime,0.03);
      document.getElementById('localStatus').textContent=`${staticSources.length} 路声源 · ${spatialMode==='native-hrtf'?'浏览器 HRTF 双耳':'官方 FOA 滤波器对照'} · 本地资源`;
    });

    function showFatal(message) {
      const node = document.getElementById('fatalError');
      node.textContent = '加载失败：' + message;
      node.style.display = 'block';
      document.getElementById('localStatus').textContent = '加载未完成，请查看错误与运行说明。';
    }
    window.addEventListener('error', event => showFatal(event.message));
    window.addEventListener('unhandledrejection', event => showFatal(String(event.reason)));

    function setLocalPose(position, rotationYaw = 0, rotationPitch = 0) {
      camera.position.fromArray(position);
      yaw = rotationYaw; pitch = rotationPitch;
      camera.rotation.order = 'YXZ';
      camera.rotation.set(pitch, yaw, 0);
      camera.updateMatrixWorld(true);
      prevPos.copy(camera.position);
      velocity.set(0, 0, 0);
    }

    function applyDemoTour(now) {
      const elapsed = (now - demoTour.started) / 1000;
      if (elapsed >= 16) {
        demoTour = null;
        setLocalPose([0, 0, 0]);
        document.getElementById('localTour').textContent = '自动走近 / 转头';
        return;
      }
      const z = elapsed < 4 ? -elapsed * 0.35 : elapsed < 12 ? -1.4 : -1.4 + (elapsed - 12) * 0.35;
      const angle = elapsed >= 4 && elapsed < 12 ? Math.sin((elapsed - 4) * Math.PI / 4) * 1.15 : 0;
      setLocalPose([0, 0, z], angle);
    }

    document.getElementById('localTour').addEventListener('click', () => {
      if (!hasScene || isSceneLoading) return;
      demoTour = demoTour ? null : {started: performance.now()};
      document.getElementById('localTour').textContent = demoTour ? '停止自动演示' : '自动走近 / 转头';
    });
    document.getElementById('localSolo').addEventListener('click', () => {
      soloLabel = soloLabel ? null : 'fountain';
      document.getElementById('localSolo').textContent = soloLabel ? '恢复全部声音' : '只听喷泉';
    });
    document.getElementById('masterVolume').addEventListener('input', event => {
      const value = Number(event.target.value) / 100;
      if (masterGain) masterGain.gain.setTargetAtTime(value, audioCtx.currentTime, 0.03);
      document.getElementById('volumeValue').textContent = event.target.value + '%';
    });
    document.getElementById('goToOrigin').addEventListener('click', () => {
      demoTour = null; setLocalPose([0, 0, 0]);
    });

    function updateOutputMeter() {
      if (!audioCtx || !masterGain) return;
      if (!stereoAnalysers) {
        const splitter = audioCtx.createChannelSplitter(2);
        masterGain.connect(splitter);
        stereoAnalysers = [audioCtx.createAnalyser(), audioCtx.createAnalyser()];
        meterArrays = stereoAnalysers.map(node => { node.fftSize = 2048; return new Float32Array(2048); });
        stereoAnalysers.forEach((node, index) => splitter.connect(node, index));
      }
      lastRms = stereoAnalysers.map((node, index) => {
        node.getFloatTimeDomainData(meterArrays[index]);
        let squared = 0;
        for (const sample of meterArrays[index]) { squared += sample * sample; observedPeak = Math.max(observedPeak, Math.abs(sample)); }
        return Math.sqrt(squared / meterArrays[index].length);
      });
      ['leftVolume', 'rightVolume'].forEach((id, index) => {
        document.getElementById(id).style.width = Math.min(100, 100 * Math.sqrt(lastRms[index])) + '%';
      });
      if (performance.now() - lastMeterUpdate > 500) {
        lastMeterUpdate = performance.now();
        const average = frameTimes.reduce((a,b)=>a+b,0) / Math.max(1, frameTimes.length);
        document.getElementById('localFps').textContent = `${(1000/average).toFixed(1)} 帧/秒 · ${staticSources.length} 路声源 · ${audioCtx.state === 'running' ? '播放中' : '已暂停'}`;
      }
    }

    function localSnapshot() {
      const sorted = [...frameTimes].sort((a,b)=>a-b);
      const average = sorted.reduce((a,b)=>a+b,0) / Math.max(1,sorted.length);
      return {
        ready: hasScene && !isSceneLoading, sourceCount: staticSources.length,
        binaural: useHRIR, filterCount: hrirBuffers ? Object.keys(hrirBuffers).length : 0,
        spatialMode, masterVolume: masterGain?.gain.value,
        routeGains: {native: nativeMaster?.gain.value, foa: foaMaster?.gain.value},
        sampleRate: audioCtx?.sampleRate, audioState: audioCtx?.state,
        baseLatency: audioCtx?.baseLatency, outputLatency: audioCtx?.outputLatency,
        // Browser-reported latencies are not input-to-audio latency measurements.
        fps: sorted.length ? 1000/average : null,
        frameTimeP95Ms: sorted[Math.floor(sorted.length*0.95)] ?? null,
        rms: lastRms, peak: observedPeak, pose: camera.position.toArray(), yaw,
        solo: soloLabel, areaMode: volumeAudio,
        renderedSplats: viewer.splatMesh?.getSplatCount?.(),
        sources: staticSources.map(s => ({label:s.class_label, position:s.pos.toArray(),
          points:s.points.geometry.attributes.position.count, gain:s.gain.gain.value,nativeGain:s.nativeGain.gain.value,
          foa:s.foaGains ? Object.fromEntries(Object.entries(s.foaGains).map(([k,v])=>[k,v.gain.value])) : null}))
      };
    }

    window.sonoDebug = {
      snapshot: localSnapshot,
      setPose: (position, rotationYaw=0, rotationPitch=0) => { demoTour=null; setLocalPose(position,rotationYaw,rotationPitch); },
      solo: label => { soloLabel=label; },
      resetStats: () => { frameTimes.length=0; observedPeak=0; },
      setArea: value => { volumeAudio=Boolean(value); },
      encoding: (source, listener=[0,0,0], rotationYaw=0) => {
        const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(0,rotationYaw,0,'YXZ'));
        return computeFOAEncoding(new THREE.Vector3(...source), new THREE.Vector3(...listener), q);
      },
      async recordTour(seconds=16, video=true) {
        if (!recordingBus || !hasScene) throw new Error('Load the scene before recording.');
        await audioCtx.resume();
        setLocalPose([0,0,0]);
        const stream = video ? renderer.domElement.captureStream(24) : new MediaStream();
        for (const track of recordingBus.stream.getAudioTracks()) stream.addTrack(track.clone());
        const mimeType = video ? 'video/webm;codecs=vp8,opus' : 'audio/webm;codecs=opus';
        const recorder = new MediaRecorder(stream, {mimeType, videoBitsPerSecond:3000000});
        const chunks=[];
        const stopped=new Promise(resolve=>{recorder.onstop=resolve;});
        recorder.ondataavailable=event=>{if(event.data.size)chunks.push(event.data);};
        recorder.start(250);
        demoTour={started:performance.now()};
        await new Promise(resolve=>setTimeout(resolve,seconds*1000));
        recorder.stop(); await stopped;
        demoTour=null; setLocalPose([0,0,0]);
        stream.getTracks().forEach(track=>track.stop());
        const blob=new Blob(chunks,{type:mimeType});
        return await new Promise(resolve=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.readAsDataURL(blob);});
      }
    };
