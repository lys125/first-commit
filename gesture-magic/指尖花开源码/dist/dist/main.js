import * as THREE from './vendor/three.module.js';
import {clamp, damp, handOpenness, palmOnScreen, flowerData} from './bloom-math.js';

const $ = id => document.getElementById(id);
const video = $('camera-feed'), slider = $('bloom-slider');
const COUNT = 80000;
const runtimeErrors = [];
window.addEventListener('error', event => runtimeErrors.push(event.message));
window.addEventListener('unhandledrejection', event => runtimeErrors.push(String(event.reason)));
const state = {mode:'demo', bloom:0, target:0, detected:false, lastSeen:0, camera:'off', x:0, y:0, tx:0, ty:0, tilt:0, targetTilt:0, fps:0, background:true};
Object.defineProperty(window, 'bloomDiagnostics', {get:()=>({...state, particleCount:COUNT, runtimeErrors:[...runtimeErrors], drawCalls:renderer.info.render.calls, gpuPoints:renderer.info.render.points})});

const renderer = new THREE.WebGLRenderer({alpha:true, antialias:false, powerPreference:'high-performance'});
renderer.setClearColor(0x000000, 0);
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
$('scene').appendChild(renderer.domElement);
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(43, innerWidth / innerHeight, .1, 1000);
camera.position.z = 235;
const data = flowerData(COUNT);
const geometry = new THREE.BufferGeometry();
geometry.setAttribute('position', new THREE.BufferAttribute(data.open, 3));
geometry.setAttribute('aClosed', new THREE.BufferAttribute(data.closed, 3));
geometry.setAttribute('aInfo', new THREE.BufferAttribute(data.info, 4));
const palettes = {
  rose: ['#ea388c','#ffc1d3','#ffd18a'],
  violet: ['#7154ec','#d7c6ff','#91e6ff'],
  gold: ['#ce772f','#ffe3a1','#fff5ce']
};
const uniforms = {
  uBloom:{value:0}, uTime:{value:0}, uPixelRatio:{value:Math.min(devicePixelRatio,2)},
  uBase:{value:new THREE.Color(palettes.rose[0])},
  uTip:{value:new THREE.Color(palettes.rose[1])},
  uCore:{value:new THREE.Color(palettes.rose[2])}
};
const material = new THREE.ShaderMaterial({
  uniforms, transparent:true, depthWrite:false, depthTest:false, blending:THREE.AdditiveBlending,
  vertexShader:`
    attribute vec3 aClosed;
    attribute vec4 aInfo;
    uniform float uBloom, uTime, uPixelRatio;
    uniform vec3 uBase, uTip, uCore;
    varying vec3 vColor;
    varying float vAlpha;
    void main(){
      float b = smoothstep(aInfo.w,1.,uBloom);
      vec3 p = mix(aClosed,position,b);
      float seed = aInfo.x * 6.283185;
      float dust = step(1.5,aInfo.y);
      float core = step(.5,aInfo.y) * (1.-dust);
      float flow = .22 + b * .35 + dust * 1.7;
      p.x += sin(uTime * .5 + seed + p.y*.03) * flow;
      p.y += cos(uTime * .4 + seed + p.x*.04) * flow;
      p.z += sin(uTime * .65 + seed) * (.4 + b*.65);
      float spin = dust * uTime * .025;
      p.xy = mat2(cos(spin),sin(spin),-sin(spin),cos(spin)) * p.xy;
      vec4 mv = modelViewMatrix * vec4(p,1.);
      gl_Position = projectionMatrix * mv;
      float sparkle = pow(max(0.,sin(uTime*1.1+seed*7.)),14.);
      float size = (mix(1.7,2.9,aInfo.x) + sparkle*.45) * mix(1.,.72,dust);
      gl_PointSize = clamp(size*uPixelRatio*(235./-mv.z),1.,8.);
      vColor = mix(uBase,uTip,pow(aInfo.z,1.4)*.84);
      vColor = mix(vColor,uCore,core*.85 + (1.-core)*pow(1.-aInfo.z,4.)*.3);
      vAlpha = mix(.87,.22,dust) * mix(1.,.65,core) * (.78 + .22*sin(uTime*1.2+seed));
      // Dense folded petals need lower exposure to preserve their pink detail.
      vAlpha *= mix(.13 + .87*b*b,1.,dust);
    }`,
  fragmentShader:`
    varying vec3 vColor;
    varying float vAlpha;
    void main(){
      float r = length(gl_PointCoord-.5)*2.;
      if(r>1.) discard;
      float glow = exp(-r*r*3.) * (1.-smoothstep(.65,1.,r));
      gl_FragColor = vec4(vColor,glow*vAlpha);
      #include <colorspace_fragment>
    }`
});
const flower = new THREE.Points(geometry, material);
flower.frustumCulled = false;
scene.add(flower);

function resize(){
  camera.aspect = innerWidth/innerHeight;
  camera.position.z = 235 * Math.max(1, 1 / camera.aspect);
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth,innerHeight);
  renderer.setPixelRatio(Math.min(devicePixelRatio,2));
  uniforms.uPixelRatio.value = Math.min(devicePixelRatio,2);
}
addEventListener('resize',resize);resize();

let noticeTimer;
function notice(message, error=false, duration=5000){
  clearTimeout(noticeTimer);
  $('notice').textContent=message;
  $('notice').classList.remove('hidden');
  $('notice').classList.toggle('error',error);
  if(duration) noticeTimer=setTimeout(()=>$('notice').classList.add('hidden'),duration);
}
function modeUI(){
  $('demo-btn').classList.toggle('active',state.mode==='demo');
  $('demo-btn').setAttribute('aria-pressed',String(state.mode==='demo'));
  if(state.mode==='camera'){
    $('hint').textContent='一只手，一朵花';
    $('subhint').textContent='张开手掌 · 花开　收拢手指 · 花合';
  } else if(state.mode==='manual') {
    $('hint').textContent='花开，由你';
    $('subhint').textContent='拖动滑块调节开合 · 移动鼠标改变视角';
  } else {
    $('hint').textContent='让花先开一会儿';
    $('subhint').textContent='开启摄像头，用一只手控制花开';
  }
}
let stream = null, detector = null, cameraGeneration=0;
let lastVideoTime=-1, lastInference=0;
function stopCamera(){
  cameraGeneration++;
  stream?.getTracks().forEach(track=>track.stop());
  stream=null;video.srcObject=null;
  state.camera='off';state.detected=false;
  document.body.classList.remove('camera-visible');
  $('camera-btn').disabled=false;
  $('camera-btn').innerHTML='<span class="camera-icon">◉</span> 开启摄像头';
  state.tx=0;state.ty=0;state.targetTilt=0;
}
function cameraError(error){
  const messages={
    NotAllowedError:'摄像头权限未允许。可在地址栏授权后重试，也可以继续拖动滑块体验。',
    NotFoundError:'没有找到摄像头。可以继续使用自动演示或滑块控制花开。',
    NotReadableError:'摄像头暂时无法使用，可能被其他程序占用。关闭占用后重试。',
    SecurityError:'浏览器未允许摄像头访问。请通过本地预览地址打开。'
  };
  return messages[error.name] || '手势识别暂时无法启动。请重试，或使用滑块控制花开。';
}
async function startCamera(){
  const generation=++cameraGeneration;
  state.camera='starting';
  $('camera-btn').disabled=true;
  $('camera-btn').textContent='正在开启…';
  notice('请允许摄像头访问，然后将一只手放入画面。',false,0);
  let nextStream;
  try {
    if(!navigator.mediaDevices?.getUserMedia) throw Object.assign(new Error(),{name:'SecurityError'});
    nextStream=await navigator.mediaDevices.getUserMedia({video:{facingMode:'user',width:{ideal:960},height:{ideal:540}},audio:false});
    if(generation!==cameraGeneration){nextStream.getTracks().forEach(t=>t.stop());return;}
    stream=nextStream;video.srcObject=stream;
    await video.play();
    notice('摄像头已开启，正在加载本地手势模型…',false,0);
    if(!detector){
      const {FilesetResolver,HandLandmarker}=await import('./vendor/vision/vision_bundle.mjs');
      const vision=await FilesetResolver.forVisionTasks('./vendor/vision/wasm');
      const options={baseOptions:{modelAssetPath:'./models/hand_landmarker.task',delegate:'GPU'},runningMode:'VIDEO',numHands:1,minHandDetectionConfidence:.55,minHandPresenceConfidence:.55,minTrackingConfidence:.55};
      try {detector=await HandLandmarker.createFromOptions(vision,options);}
      catch {options.baseOptions.delegate='CPU';detector=await HandLandmarker.createFromOptions(vision,options);}
    }
    if(generation!==cameraGeneration) return;
    state.camera='on';state.mode='camera';state.detected=false;state.lastSeen=0;
    state.tx=0;state.ty=0;lastVideoTime=-1;
    document.body.classList.toggle('camera-visible',state.background);
    $('camera-btn').disabled=false;
    $('camera-btn').innerHTML='<span class="camera-icon">◉</span> 关闭摄像头';
    modeUI();
    notice('张开手掌让花舒展，收拢手指让花合拢。');
    stream.getVideoTracks()[0].addEventListener('ended',()=>{
      if(state.camera==='on') {stopCamera();state.mode='demo';modeUI();notice('摄像头连接已断开，已切换自动演示。',true);}
    });
  } catch(error){
    nextStream?.getTracks().forEach(t=>t.stop());
    if(generation!==cameraGeneration)return;
    console.warn('Camera unavailable:',error.name,error.message);
    stopCamera();state.mode='demo';modeUI();
    notice(cameraError(error),true,0);
  }
}

$('camera-btn').addEventListener('click',()=>{
  if(state.camera==='on'){stopCamera();state.mode='manual';slider.value=state.bloom;modeUI();notice('摄像头已关闭，可以拖动滑块继续体验。');}
  else startCamera();
});
$('demo-btn').addEventListener('click',()=>{
  if(state.camera!=='off')stopCamera();
  state.mode='demo';state.tx=state.ty=state.targetTilt=0;modeUI();
  $('notice').classList.add('hidden');
});
slider.addEventListener('input',()=>{
  if(state.camera!=='off')stopCamera();
  state.mode='manual';state.target=Number(slider.value);modeUI();
  $('notice').classList.add('hidden');
});
$('scene').addEventListener('pointermove',event=>{
  if(state.mode==='camera')return;
  state.tx=(event.clientX/innerWidth-.5)*12;
  state.ty=-(event.clientY/innerHeight-.5)*10;
  state.targetTilt=(event.clientX/innerWidth-.5)*.18;
});
$('background-btn').addEventListener('click',()=>{
  state.background=!state.background;
  $('background-btn').setAttribute('aria-pressed',String(state.background));
  document.body.classList.toggle('camera-visible',state.background&&state.camera==='on');
  notice(state.background?'摄像头开启时显示背景画面':'已隐藏摄像头背景，手势控制仍然有效',false,2200);
});
$('fullscreen-btn').addEventListener('click',async()=>{
  try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen();}
  catch{notice('当前浏览器暂不支持全屏。',true);}
});
document.querySelectorAll('[data-palette]').forEach(button=>button.addEventListener('click',()=>{
  const colors=palettes[button.dataset.palette];
  uniforms.uBase.value.set(colors[0]);uniforms.uTip.value.set(colors[1]);uniforms.uCore.value.set(colors[2]);
  document.querySelectorAll('[data-palette]').forEach(other=>{
    other.classList.toggle('selected',other===button);other.setAttribute('aria-pressed',String(other===button));
  });
}));

let previous=performance.now(), start=previous, frames=0, fpsStart=previous, hudTime=0;
function animate(now){
  requestAnimationFrame(animate);
  const dt=Math.min((now-previous)/1000,.1);previous=now;
  const seconds=(now-start)/1000;
  if(state.mode==='demo'){
    // Pause at both ends so the petal unfolding remains legible.
    state.target=clamp((.5-.5*Math.cos(seconds*.42))*1.28-.12);
  }
  if(state.camera==='on'&&video.readyState>=2&&video.currentTime!==lastVideoTime&&now-lastInference>60){
    lastInference=now;lastVideoTime=video.currentTime;
    try{
      const result=detector.detectForVideo(video,now);
      const hand=result.landmarks?.[0];
      state.detected=!!hand;
      if(hand){
        state.lastSeen=now;
        state.target=handOpenness(hand,video.videoWidth/video.videoHeight);
        const palm={x:(hand[0].x+hand[5].x+hand[9].x+hand[13].x+hand[17].x)/5,y:(hand[0].y+hand[5].y+hand[9].y+hand[13].y+hand[17].y)/5};
        const screen=palmOnScreen(palm,video.videoWidth,video.videoHeight,innerWidth,innerHeight);
        const worldHeight=2*camera.position.z*Math.tan(THREE.MathUtils.degToRad(camera.fov/2));
        state.tx=clamp(screen.x,.12,.88)*worldHeight*camera.aspect-worldHeight*camera.aspect/2;
        state.ty=(.5-clamp(screen.y,.15,.8))*worldHeight;
        state.targetTilt=clamp((hand[5].y-hand[17].y)*3,-.55,.55);
      }else if(now-state.lastSeen>900){
        state.target=.28;state.tx=0;state.ty=0;state.targetTilt=0;
      }
    }catch(error){
      runtimeErrors.push(String(error));
      stopCamera();state.mode='demo';modeUI();notice('手势识别已中断，请重新开启摄像头。',true,0);
    }
  }
  state.bloom=damp(state.bloom,state.target,6,dt);
  state.x=damp(state.x,state.tx,5,dt);state.y=damp(state.y,state.ty,5,dt);
  state.tilt=damp(state.tilt,state.targetTilt,5,dt);
  flower.position.set(state.x,state.y,0);
  flower.rotation.set(-.13+Math.sin(seconds*.2)*.065,Math.sin(seconds*.16)*.16,state.tilt+Math.sin(seconds*.13)*.045);
  uniforms.uBloom.value=state.bloom;uniforms.uTime.value=seconds;
  renderer.render(scene,camera);
  frames++;
  if(now-fpsStart>1000){state.fps=Math.round(frames*1000/(now-fpsStart));frames=0;fpsStart=now;}
  if(now-hudTime>100){
    hudTime=now;
    $('openness').textContent=state.bloom.toFixed(2);
    $('spread').textContent=Math.round(state.bloom*100)+'%';
    $('fps').textContent=(state.fps||'—')+' FPS';
    if(document.activeElement!==slider)slider.value=state.bloom;
    $('bloom-state').textContent=state.bloom<.25?'含苞 · 聚拢':state.bloom<.75?'过渡 · 舒展':'盛放 · 绽开';
    const status=state.mode==='camera'?(state.detected?'单手 · 已锁定':'等待手掌进入画面'):state.mode==='manual'?'手动控制':'自动演示';
    $('hand-status').innerHTML='<i></i> '+status;
  }
}
renderer.domElement.addEventListener('webglcontextlost',event=>{event.preventDefault();notice('图形渲染暂时中断，请刷新页面重试。',true,0);});
addEventListener('pagehide',()=>{stopCamera();detector?.close();});
modeUI();notice('张开手掌，花会为你盛放。也可以拖动左下角滑块体验。',false,6500);
requestAnimationFrame(animate);
