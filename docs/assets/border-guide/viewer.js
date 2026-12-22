'use strict';
const $ = selector => document.querySelector(selector);
const ramps = {
  off:['122839'], aol:['07364D','007FA4','00CFD7','77FFF0'],
  engaged:['0A3F25','07863C','65D527','D7FF60'], long:['832667','B84088','F16BB3','FFACDA'],
  orange:['B92B0C','F34B0D','FF9718','FFDA65'], traffic:['520D36','882047','BD2055','EC4372'],
  switchback:['482B91','7549B5','AF87EB','D4BCFF'], override:['919B95'],
};
for (const key in ramps) ramps[key] = ramps[key].map(hex => hex.match(/../g).map(n => parseInt(n,16)));
const scenes = [
  ['Disengaged','engaged','off','Dark blue','Neither StarPilot steering nor StarPilot speed assistance is active.'],
  ['Always On Lateral','off','aol','Dark blue → cyan','Always On Lateral is steering. StarPilot speed control and factory cruise are both inactive.'],
  ['Engaged','aol','engaged','Cyan → green','Steering and speed assistance are active together. You also see green when StarPilot steers with factory cruise.'],
  ['Model Wants to Slow','engaged','orange','Flame orange','The model wants to slow down. In this example it is slowing for a lead vehicle. When cruise resumes, the border returns to green.'],
  ['Override','engaged','override','Solid grey','A manual override of steering or speed takes effect immediately. An initial handoff into engaged or Always On Lateral can skip grey.'],
  ['Speed control only','off','long','Pink','StarPilot controls speed while the driver steers.'],
  ['Traffic mode','engaged','traffic','Berry red','Traffic Mode is active with speed control. Its gradient surrounds the whole road view.'],
  ['Switchback Mode','engaged','switchback','Violet','Switchback Mode is active while StarPilot is steering.'],
  ['Boost','engaged','engaged','Breathing green','Boost is active during speed control. End Boost below to see the current breath finish over the engaged gradient.'],
  ['Curve slowdown','engaged','orange','Orange with five warm pulses','Curve speed control is slowing the car. End the slowdown to see the short hold and the single green return lap.'],
  ['Turn signal','engaged','engaged','Flashing yellow half','The right turn signal is on and signal borders are enabled. The other half keeps its driving-state color.'],
  ['Blind spot','engaged','engaged','Solid red half','The car detects a vehicle in the right blind spot. The right half stays solid red while the detection is active. The left half keeps its driving-state color.'],
  ['Critical alert','engaged','off','Alert takes priority','The critical alert replaces the decorative border and suppresses the optional side indicators.'],
];
const select = $('#scene');
const modes = document.createElement('optgroup');
modes.label = 'Driving states';
const effects = document.createElement('optgroup');
effects.label = 'Pulses and warnings';
select.append(modes, effects);
for (const [index, [label]] of scenes.entries()) {
  const group = index < 8 ? modes : effects;
  group.append(new Option(label, label));
}
const edge = $('.edge'), ctx = edge.getContext('2d'), reduce = matchMedia('(prefers-reduced-motion: reduce)');
const torque = $('#torque');
const smooth = value => { const x = Math.max(0,Math.min(1,value)); return x*x*(3-2*x); };
const mix = (a,b,t) => a.map((v,i) => v+(b[i]-v)*t);
function tone(id,fraction) {
  const stops = ramps[id], x = Math.max(0,Math.min(1,fraction))*(stops.length-1);
  return mix(stops[Math.floor(x)],stops[Math.ceil(x)],x%1);
}
let geometry = [], width, height, stroke, frame, start, released, compact=false;
let driving = false, steering = false, cruise = false, maxSpeed = 55, maxSaved = false;
let driveFrom = 'off', driveTo = 'off', speedFrom = 46, speedTo = 46, speedStart = 0, maxUntil = 0, gpuUntil = 0;
const driveLabels = {off:'Disengaged',aol:'Always On Lateral',engaged:'Engaged',long:'Speed control only',orange:'Model Wants to Slow'};
const scenarios = {
  clear: {limit:Infinity,color:'green'},
  lead: {limit:37,color:'amber'},
  stoplight: {limit:0,color:'red'},
  curve: {limit:35,color:'amber'},
};
const scenarioButtons = [...document.querySelectorAll('[data-scenario]')];
let scenario = 'clear', curveStart = null;
scenarioButtons.forEach(button => button.onclick = () => {
  scenario = button.dataset.scenario;
  scenarioButtons.forEach(choice => choice.setAttribute('aria-pressed',choice === button));
  updateDrive();
});

let speedDuration = 850, boostStart = 0, boostUntil = 0, followingGap = 1;
const gapLabels = ['Aggressive','Standard','Relaxed'];
const distance = $('#distance'), distanceBars = [...distance.querySelectorAll('.gap-bar')];
const gapGlows = [...distance.querySelectorAll('.gap-glow')], lead = $('#lead-detected');
let gapFlash;

lead.onchange = draw;
const gpuConnected = $('#gpu-connected');
gpuConnected.onchange = draw;
const stock = $('#stock-acc');
stock.onchange = () => {
  document.body.classList.toggle('stock',stock.checked);
  gapFlash?.cancel();
  showGap();
  draw();
};

function showGap() {
  const label = gapLabels[followingGap];
  distance.disabled = !driving || stock.checked;
  distance.title = stock.checked ? 'Stock ACC' : 'Change driving personality';
  distance.setAttribute('aria-label',stock.checked ? 'Stock ACC' : 'Driving personality: '+label+'. Tap to change.');
  $('#gap-readout').textContent = label;
  distanceBars.forEach((bar,index) => bar.classList.toggle('selected',index<=followingGap));
}

// Keep this independent of the border canvas. No extra draws while waiting to tuck.
const railGroup = $('.rail-group'), pair = $('.compact-pair');
let railX=64, pairX=64, railOpen=false, held=false, lastEvent='', closeTimer, slideFrame;
const dock = $('.dock'), cueArt = $('.cue'), dividers = document.querySelectorAll('.horizon .divider');
function paintHorizon(x) {
  const p=1-x/64, w=p<=1?p:1+(p-1)*.45;
  dock.style.height=(168+310*w)/10.8+'%';
  dock.style.opacity=Math.min(1,w*3);
  [cueArt,$('#confidence')].forEach((el,i)=>{
    el.style.top=(920-155*Math.min(i+1,2*w)-(i?40:50))/10.8+'%';
    el.style.opacity=dividers[i].style.opacity=smooth((2*w-i-.68)/.32);
  });
}
function slide(show, immediate=false) {
  if (show===railOpen && !immediate) return;
  cancelAnimationFrame(slideFrame);
  railOpen=show;
  const startX=railX, startPair=pairX, began=performance.now();
  function paint(now) {
    const ms=immediate || reduce.matches ? 500 : now-began, ease=smooth(ms/250);
    pairX=startPair+((show?0:64)-startPair)*ease;
    railX=!show ? startX+(64-startX)*ease : startX<64 ? startX*(1-ease) :
      ms<=250 ? 64-70*ease : -6*(1-smooth((ms-250)/180));
    if (!compact) {
      if(show && startX===64) railX=ms<=340?64-70*smooth(ms/340):-6*(1-smooth((ms-340)/140));
      paintHorizon(railX);
      if(ms<(show?480:250)) slideFrame=requestAnimationFrame(paint);
      return;
    }
    railGroup.style.transform='translateX('+100*railX/536+'%)';
    pair.style.transform='translateX('+100*(22+pairX*.875)/536+'%)';
    railGroup.inert=railX>=54;
    if(ms<(show?430:250)) slideFrame=requestAnimationFrame(paint);
  }
  paint(began);
}
function updateRail(event, hold, alert) {
  if (alert) {
    clearTimeout(closeTimer);
    slide(false,true);
    lastEvent=''; held=false;
    return;
  }
  if (event===lastEvent && hold===held) return;
  const wake=lastEvent || hold || (driving && cruise) || (!driving && !settledExample && select.selectedIndex!==0);
  lastEvent=event; held=hold;
  if (!wake) return;
  clearTimeout(closeTimer);
  slide(true);
  if (!hold) closeTimer=setTimeout(()=>slide(false),5000);
}

$('#gap-control').onclick = distance.onclick = () => {
  followingGap = (followingGap+1)%gapLabels.length;
  showGap();
  draw();
  gapFlash?.cancel();
  if (!reduce.matches) {
    gapFlash = gapGlows[followingGap].animate([
      {opacity:0}, {opacity:1,offset:.12}, {opacity:1,offset:.86}, {opacity:0}
    ],2500);
  }
};
showGap();
const shownSpeed = now => speedFrom + (speedTo-speedFrom)*smooth((now-speedStart)/speedDuration);

function updateDrive(raisingMax = false) {
  const now = performance.now();
  const {limit} = scenarios[scenario];
  const slowing = cruise && limit < maxSpeed;
  const next = slowing ? 'orange' : cruise ? (steering ? 'engaged' : 'long') : (steering ? 'aol' : 'off');
  curveStart = slowing && scenario === 'curve' ? (curveStart ?? now) : null;
  if (next !== driveTo) {
    driveFrom = driveTo; driveTo = next; start = now;
  }
  const target = cruise ? Math.min(maxSpeed,limit) : shownSpeed(now);
  if (next !== 'engaged') boostUntil = 0;
  if (target !== speedTo) {
    speedFrom = shownSpeed(now);
    const speedingUp = target > speedFrom;
    const boosting = raisingMax && next === 'engaged' && speedingUp;
    speedTo = target; speedStart = now;
    // Keep larger changes from jumping to the new speed as quickly as small adjustments.
    speedDuration = Math.max(600,Math.abs(target-speedFrom)*(speedingUp ? 650 : 500));
    if (boosting) {
      if (now >= boostUntil) boostStart = now;
      boostUntil = boostStart+1000*Math.ceil((now+speedDuration-boostStart)/1000);
    } else if (now < boostUntil) {
      boostUntil = boostStart+1000*Math.ceil((now-boostStart)/1000);
    }
  }
  $('#drive-state').textContent = driveLabels[next];
  $('#lkas').setAttribute('aria-pressed',steering);
  $('#engage').disabled = cruise && steering;
  $('#resume').disabled = cruise || !maxSaved;
  $('#cancel').disabled = $('#disengage').disabled = !cruise;
  $('#minus').disabled = !cruise || maxSpeed === 25;
  $('#plus').disabled = !cruise || maxSpeed === 85;
  $('#max-readout').textContent = maxSaved ? maxSpeed+' mph' : '—';
  $('#scenario-info').textContent = !cruise ? 'Cruise is off. You control the speed.' :
    !slowing ? 'Cruising toward MAX.' :
    target === 0 ? 'Slowing to a stop. MAX is saved.' : 'Slowing toward '+target+' mph. MAX is saved.';
  draw();
}

function changeMax(direction) {
  if (!cruise) return;
  const step = $('#five-mph').checked ? 5 : 1;
  maxSpeed = Math.max(25,Math.min(85,maxSpeed+step*direction));
  maxUntil = performance.now()+2500;
  updateDrive(direction>0);
}

function guideMode(mode) {
  const fromDrive = driving;
  driving = mode === 'drive';
  if (driving !== fromDrive) lastEvent='';
  $('#drive-tab').setAttribute('aria-pressed',driving);
  $('#examples-tab').setAttribute('aria-pressed',!driving);
  $('#examples').hidden = driving;
  $('#drive-demo').hidden = !driving;
  showGap();
  if (driving) {
    driveFrom = driveTo; start = performance.now(); released = null; updateDrive();
  } else {
    if (fromDrive) select.selectedIndex = scenes.findIndex(([, , dst]) => dst === driveTo);
    restart(fromDrive);
  }
}

$('#drive-tab').onclick = () => guideMode('drive');
$('#examples-tab').onclick = () => guideMode('examples');
$('#engage').onclick = $('#resume').onclick = () => {
  if (!cruise) gpuUntil = performance.now()+2500;
  steering = cruise = maxSaved = true;
  maxUntil = performance.now()+2500;
  updateDrive();
};
$('#lkas').onclick = () => { steering = !steering; updateDrive(); };
$('#cancel').onclick = $('#disengage').onclick = () => { cruise = false; updateDrive(); };
$('#minus').onclick = () => changeMax(-1);
$('#plus').onclick = () => changeMax(1);
function size() {
  width = edge.clientWidth; height = edge.clientHeight;
  if (!width || !height) { geometry = []; return; }
  const dpr = Math.min(devicePixelRatio,4);
  edge.width = Math.round(width*dpr); edge.height = Math.round(height*dpr);
  ctx.setTransform(dpr,0,0,dpr,0,0);
  stroke = height*(compact ? .025 : .028);
  const pad=stroke/2, r=height*(compact ? 36.5333/240 : .086)-pad, right=width-pad, bottom=height-pad;
  const path=document.createElementNS('http://www.w3.org/2000/svg','path');
  path.setAttribute('d',`M ${width/2} ${pad} H ${right-r} a ${r} ${r} 0 0 1 ${r} ${r} V ${bottom-r} a ${r} ${r} 0 0 1 -${r} ${r} H ${pad+r} a ${r} ${r} 0 0 1 -${r} -${r} V ${pad+r} a ${r} ${r} 0 0 1 ${r} -${r} Z`);
  const length=path.getTotalLength();
  geometry=Array.from({length:513},(_,i)=>path.getPointAtLength(length*i/512));
  draw();
}
function sweepColor(src,dst,p,d,t,single) {
  const base=tone(src,d), rest=tone(dst,d);
  let n=t/1.025;
  if(reduce.matches || ramps[dst].length===1 || src===dst || n>=(single?1.24:3)) return rest;
  if(single){
    const age=n-.16*Math.sin(Math.PI*Math.min(n,1))**2-p;
    return mix(base,mix(tone(dst,smooth(age/.035)*(1-smooth(age/.24))),rest,smooth(age/.24)),smooth(age/.025));
  }
  let head=n-.24*.82*(1-Math.exp(-n/.3))*(1-n/3)**2;
  const dock=Math.max(0,Math.min(1,(head-2.55)/.45));
  head+=.45*dock**2*(1-dock)*(3-2*dock);
  const age=head-p, last=age>=2, behind=last?age-2:((age%1)+1)%1;
  const incoming=age>=1?smooth((p-.9)/.1):0, closing=last?1:incoming, w=.48*(1-.85*closing*smooth(head-2));
  const body=1-smooth(behind/w), heat=smooth(behind/Math.min(.036,.18*w))*(body+(1-body)*closing);
  let settle=closing*(1-body);
  if(last) settle+=(1-settle)*Math.max(incoming,1-(1-smooth(dock))**2);
  const sw=smooth(p/.024), alpha=smooth(age/.018)*(sw+(1-sw)*smooth((age-1)/.018));
  return mix(base,mix(tone(dst,heat),rest,settle),alpha);
}
function draw(){
  cancelAnimationFrame(frame);
  if(!geometry.length) return;
  const now = performance.now();
  const t = (now-start)/1000;
  const [label,src,dst] = driving ? ['',driveFrom,driveTo] : scenes[select.selectedIndex];
  const boost=label==='Boost', exampleCurve=label==='Curve slowdown', signal=label==='Turn signal', blind=label.startsWith('Blind'), alert=label==='Critical alert';
  const driveCurve = driving && curveStart !== null;
  const curve = exampleCurve || driveCurve;
  const returning=exampleCurve && released!==null && t>=Math.max(3.075,released+2);
  const age=returning?t-Math.max(3.075,released+2):t;
  const curveAge=driveCurve ? (now-curveStart)/1000 : t;
  const phase=curveAge%(2/3);
  const driveBoost = driving && now < boostUntil;
  const exampleBoost = boost && (released===null || t<Math.ceil(released));
  const boostAge = driveBoost ? (now-boostStart)/1000 : t;
  let pulse=(driveBoost || exampleBoost) ? Math.sin(Math.PI*boostAge)**2 :
    curve && released===null && curveAge<19/6 && phase<.5 ? Math.sin(2*Math.PI*phase)**2:0;
  if(reduce.matches) pulse=driveBoost || exampleBoost || (curve && released===null && curveAge<19/6) ? .55 : 0;
  ctx.clearRect(0,0,width,height);
  ctx.lineCap='round'; ctx.lineWidth=stroke;
  for(let i=0;i<512;i++){
    const a=geometry[i], b=geometry[i+1], d=1-(.74*a.x/width+.26*a.y/height);
    const half=i<256 && (blind || (signal && (reduce.matches || t%1<.5)));
    const rgb=half?(blind?[201,34,49]:[255,214,0]):sweepColor(returning?'orange':src,returning?'engaged':dst,i/512,d,age,returning || (driving && src==='orange' && dst==='engaged'));
    ctx.strokeStyle='rgb('+rgb.map(Math.round).join(',')+')';
    ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();
  }
  if(pulse>.001){
    ctx.save();ctx.lineWidth=stroke*.8;ctx.filter='blur('+Math.max(2,height*.014)+'px)';ctx.globalAlpha=pulse*.9;
    const g=ctx.createLinearGradient(0,0,width,height);
    g.addColorStop(0,curve?'#ffec99':'#e0ffa6');g.addColorStop(.5,curve?'#ff792f':'#65ff7c');g.addColorStop(1,curve?'#c23535':'#00a073');ctx.strokeStyle=g;
    ctx.beginPath();ctx.roundRect(stroke,stroke,width-2*stroke,height-2*stroke,height*(compact ? 36.5333/240 : .086)-stroke);ctx.stroke();ctx.restore();
  }
  let still = driving && cruise ? (steering?'engaged':'long') : dst;
  if (driveBoost || exampleBoost) still='boost';
  if (exampleCurve) still=released===null?'curve':'engaged';
  if (signal) still='signal';
  if (blind) still='blind';
  if (alert) still='alert';
  const slowdown = driving && driveTo==='orange';
  const shareDriveFrame = driving || ['off','aol','engaged','long','boost'].includes(still);
  const frameName = slowdown ? 'scenario-'+(steering?'':'long-')+scenario :
    (shareDriveFrame?'drive-':'')+still;
  // Small UI keeps the road and the floating status icons on separate layers.
  const road = alert ? 'alert' : 'drive-'+(['off','aol','long'].includes(still) ? still : 'engaged');
  const srcPath = compact ? 'frames/small-'+road+'.webp?v=25' :
    'frames/big-'+frameName+'.webp?v=27';
  const showSlowerLead = driving ? scenario==='lead' : label==='Model Wants to Slow';
  if (!alert) {
    const cue = showSlowerLead ? 'lead' : driving && scenario==='stoplight' ? 'stop' :
      still==='curve' || (driving && scenario==='curve') ? 'curve' : still==='boost' ? 'boost' : 'gibbous';
    if (!compact) cueArt.style.backgroundPositionX = 100*['lead','gibbous','curve','stop','boost'].indexOf(cue)/7+'%';
    else {
      const railPath = 'frames/small-cue-'+cue+'.webp';
      $('.rail').classList.toggle('lead',showSlowerLead);
      if ($('#rail').getAttribute('src')!==railPath) $('#rail').src=railPath;
    }
  }
  {
    const event=driving ? [driveTo,cruise?maxSpeed:'',followingGap].join('/') : label+'/'+start;
    const hold=driving ? scenario!=='clear' || driveBoost : showSlowerLead || exampleBoost || (exampleCurve && released===null);
    updateRail(event+'/'+stock.checked,hold,alert);
  }
  const confidence = $('#confidence');
  confidence.hidden = alert;
  confidence.dataset.color = driving ? scenarios[scenario].color : showSlowerLead || exampleCurve ? 'amber' : 'green';
  if(!driving && !compact && ['off','override'].includes(still)) confidence.dataset.color=still==='off'?'idle':'override';
  const tracked = lead.checked || showSlowerLead;
  const exampleCruise = !['off','aol','alert'].includes(still);
  const cruiseVisible = driving ? cruise : exampleCruise;
  $('.drive-hud').hidden = alert;
  distance.hidden = alert;
  distance.classList.toggle('active',stock.checked && cruiseVisible);
  distance.classList.toggle('lead',tracked);
  distance.classList.toggle('tracking',tracked && cruiseVisible);
  if (!alert) {
    const current = Math.round(driving || settledExample ? shownSpeed(now) : exampleCruise ? 55 : 46);
    const selectedMax = driving || settledExample ? maxSpeed : 55;
    const hasMax = driving || settledExample ? maxSaved : exampleCruise;
    $('#hud-max').textContent = hasMax ? selectedMax : '—';
    const cell = selectedMax-25;
    $('#compact-max').style.backgroundPosition = (cell%8)*100/7+'% '+Math.floor(cell/8)*100/7+'%';
    const torqueVisible = current>0 && (driving ? steering : !['off','long'].includes(still));
    torque.hidden = !torqueVisible;
    if (torqueVisible) {
      const path = 'frames/'+(compact?'small':'big')+'-torque.'+(reduce.matches?'png':'webp')+'?v=3';
      if (torque.getAttribute('src') !== path) torque.src = path;
    }
    $('#hud-speed').textContent = current;
    if (driving) $('#current-readout').textContent = current;
    $('#boost-readout').hidden = !driveBoost;
    const revealMax = driving || settledExample ? cruise && now<maxUntil : exampleCruise && t<2.5;
    $('#compact-max').classList.toggle('visible',revealMax);
  }
  const showGpu = driving || settledExample ? cruise && now<gpuUntil : src==='aol' && dst==='engaged' && t<2.5;
  $('.compact-pair .gpu').classList.toggle('visible',compact && gpuConnected.checked && !alert && showGpu);
  if ($('#hud').getAttribute('src')!==srcPath) $('#hud').src=srcPath;
  $('.screen').classList.toggle('critical',alert);
  edge.style.visibility=alert?'hidden':'visible';
  const pending=curve && released!==null && !returning;
  const speedChanging = (driving || settledExample) && (now < speedStart+speedDuration || (compact && cruise && now < maxUntil));
  if (driveBoost || speedChanging || (driveCurve && curveAge<19/6) || (compact && !driving && t<2.5 && exampleCruise) || (!reduce.matches && (age<(returning?1.28:3.2)||signal||exampleBoost)) || pending)
    frame=requestAnimationFrame(draw);
}
let settledExample = false;
function restart(settled = false){
  settledExample = settled === true;
  const [label,,,title,info]=scenes[select.selectedIndex];
  $('#name').textContent=title;$('#meaning').textContent=info;
  $('#finish').hidden=!['Boost','Curve slowdown'].includes(label);
  $('#finish').textContent=label==='Boost'?'End Boost':'End slowdown';$('#finish').disabled=false;
  released=null;start=performance.now()-(settledExample?3200:0);draw();
}
$('#finish').onclick=()=>{ released=(performance.now()-start)/1000;$('#finish').disabled=true;draw(); };
$('#replay').onclick=select.onchange=restart;
function layout(isSmall){
  if (compact!==isSmall) {
    clearTimeout(closeTimer); cancelAnimationFrame(slideFrame);
    lastEvent=''; held=false;
    compact=isSmall;
    $('#confidence').removeAttribute('style');
    if(isSmall) slide(false,true);
    else { railGroup.style.transform=''; railGroup.inert=false; slide(false,true); }
  }
  document.body.classList.toggle('small-mode',isSmall);
  compact=isSmall;$('.screen').classList.toggle('small',compact);
  $('#small').setAttribute('aria-pressed',compact);$('#big').setAttribute('aria-pressed',!compact);size();
}
$('#big').onclick=()=>layout(false);$('#small').onclick=()=>layout(true);
reduce.addEventListener('change',()=>{ slide(railOpen,true); draw(); });
guideMode('examples');
const query = new URLSearchParams(location.search);
if (query.get('layout') === 'small') layout(true);
if (['drive','scenarios'].includes(query.get('demo'))) guideMode('drive');
new ResizeObserver(size).observe(edge);
