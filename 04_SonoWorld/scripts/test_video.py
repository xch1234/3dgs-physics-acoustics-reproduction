"""Decode the saved walkthrough in Edge and check both real media tracks."""
from pathlib import Path
import argparse, hashlib, json, sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.tools/python'))
from playwright.sync_api import sync_playwright

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--video',type=Path,default=ROOT/'evidence/fountain-walkthrough.webm')
    parser.add_argument('--report',type=Path,default=ROOT/'evidence/video-validation.json')
    args=parser.parse_args()
    video=args.video.resolve()
    assert video.read_bytes().startswith(bytes.fromhex('1a45dfa3'))
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=True)
        page=browser.new_page()
        page.route('**/walkthrough-check.webm', lambda route:route.fulfill(path=str(video),content_type='video/webm'))
        page.goto('http://127.0.0.1:8767/health')
        page.set_content('<video id="v" muted controls src="/walkthrough-check.webm"></video>')
        page.wait_for_function('document.querySelector("video").readyState >= 2')
        result=page.evaluate('''async () => {
          const bytes=await (await fetch('/walkthrough-check.webm')).arrayBuffer();
          const ctx=new AudioContext();
          const audio=await ctx.decodeAudioData(bytes);
          const rms=Array.from({length:audio.numberOfChannels},(_,i)=>{
            const data=audio.getChannelData(i);let sum=0;
            for(const x of data) sum+=x*x;
            return Math.sqrt(sum/data.length);
          });
          await ctx.close();
          const video=document.querySelector('video');
          await video.play();
          await new Promise((resolve,reject)=>{
            video.onended=resolve;video.onerror=()=>reject(new Error('Video decode failed'));
            setTimeout(()=>reject(new Error('Video playback did not finish')),25000);
          });
          return {width:video.videoWidth,height:video.videoHeight,
            decodedFrames:video.getVideoPlaybackQuality().totalVideoFrames,
            videoSeconds:video.currentTime,audioSeconds:audio.duration,
            audioChannels:audio.numberOfChannels,audioSampleRate:audio.sampleRate,rms};
        }''')
        checks={'video_decoded':result['decodedFrames']>100,
                'video_resolution':result['width']>=1000 and result['height']>=600,
                'video_duration':15<result['videoSeconds']<18,
                'audio_duration':15<result['audioSeconds']<18,
                'stereo_audio':result['audioChannels']==2,
                'audible_samples':min(result['rms'])>1e-5}
        report={'checks':checks,'all_passed':all(checks.values()),'measurements':result,
                'video_sha256':hashlib.sha256(video.read_bytes()).hexdigest()}
        args.report.write_text(json.dumps(report,indent=2),encoding='utf8')
        print(json.dumps(report,indent=2))
        browser.close()
        assert report['all_passed']

if __name__=='__main__':main()
