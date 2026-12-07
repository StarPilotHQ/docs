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
  ['Always On Lateral','engaged','aol','Green → cyan','Always On Lateral is steering. StarPilot speed control and factory cruise are both inactive.'],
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
const smooth = value => { const x = Math.max(0,Math.min(1,value)); return x*x*(3-2*x); };
const mix = (a,b,t) => a.map((v,i) => v+(b[i]-v)*t);
function tone(id,fraction) {
  const stops = ramps[id], x = Math.max(0,Math.min(1,fraction))*(stops.length-1);
  return mix(stops[Math.floor(x)],stops[Math.ceil(x)],x%1);
}
let geometry = [], width, height, stroke, frame, start, released, compact=false;
function size() {
  width = edge.clientWidth; height = edge.clientHeight;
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
  const [label,src,dst]=scenes[select.selectedIndex], t=(performance.now()-start)/1000;
  const boost=label==='Boost', curve=label==='Curve slowdown', signal=label==='Turn signal', blind=label.startsWith('Blind'), alert=label==='Critical alert';
  const returning=curve && released!==null && t>=Math.max(3.075,released+2);
  const age=returning?t-Math.max(3.075,released+2):t;
  const phase=t%(2/3);
  let pulse=boost && (released===null || t<Math.ceil(released))? Math.sin(Math.PI*t)**2 :
    curve && released===null && t<19/6 && phase<.5 ? Math.sin(2*Math.PI*phase)**2:0;
  if(reduce.matches) pulse=(boost||curve) && released===null?.55:0;
  ctx.clearRect(0,0,width,height);
  ctx.lineCap='round'; ctx.lineWidth=stroke;
  for(let i=0;i<512;i++){
    const a=geometry[i], b=geometry[i+1], d=1-(.74*a.x/width+.26*a.y/height);
    const half=i<256 && (blind || (signal && (reduce.matches || t%1<.5)));
    const rgb=half?(blind?[201,34,49]:[255,214,0]):sweepColor(returning?'orange':src,returning?'engaged':dst,i/512,d,age,returning);
    ctx.strokeStyle='rgb('+rgb.map(Math.round).join(',')+')';
    ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();
  }
  if(pulse>.001){
    ctx.save();ctx.lineWidth=stroke*.8;ctx.filter='blur('+Math.max(2,height*.014)+'px)';ctx.globalAlpha=pulse*.9;
    const g=ctx.createLinearGradient(0,0,width,height);
    g.addColorStop(0,curve?'#ffec99':'#e0ffa6');g.addColorStop(.5,curve?'#ff792f':'#65ff7c');g.addColorStop(1,curve?'#c23535':'#00a073');ctx.strokeStyle=g;
    ctx.beginPath();ctx.roundRect(stroke,stroke,width-2*stroke,height-2*stroke,height*(compact ? 36.5333/240 : .086)-stroke);ctx.stroke();ctx.restore();
  }
  let still = dst;
  if (boost && (released===null || t<Math.ceil(released))) still='boost';
  if (curve) still=released===null?'curve':'engaged';
  if (signal) still='signal';
  if (blind) still='blind';
  if (alert) still='alert';
  const srcPath='frames/'+(compact?'small':'big')+'-'+still+'.webp?v=4';
  if ($('#hud').getAttribute('src')!==srcPath) $('#hud').src=srcPath;
  if (compact && $('#rail').getAttribute('src')!==srcPath) $('#rail').src=srcPath;
  $('.screen').classList.toggle('critical',alert);
  edge.style.visibility=alert?'hidden':'visible';
  const pending=curve && released!==null && !returning;
  if ((!reduce.matches && (age<(returning?1.28:3.2)||signal||(boost&&(released===null||t<Math.ceil(released))))) || pending)
    frame=requestAnimationFrame(draw);
}
function restart(){
  const [label,,,title,info]=scenes[select.selectedIndex];
  $('#name').textContent=title;$('#meaning').textContent=info;
  $('#finish').hidden=!['Boost','Curve slowdown'].includes(label);
  $('#finish').textContent=label==='Boost'?'End Boost':'End slowdown';$('#finish').disabled=false;
  released=null;start=performance.now();draw();
}
$('#finish').onclick=()=>{ released=(performance.now()-start)/1000;$('#finish').disabled=true;draw(); };
$('#replay').onclick=select.onchange=restart;
function layout(isSmall){
  compact=isSmall;$('.screen').classList.toggle('small',compact);
  $('#small').setAttribute('aria-pressed',compact);$('#big').setAttribute('aria-pressed',!compact);size();
}
$('#big').onclick=()=>layout(false);$('#small').onclick=()=>layout(true);
reduce.addEventListener('change',draw);
restart();
if (new URLSearchParams(location.search).get('layout') === 'small') layout(true);
new ResizeObserver(size).observe(edge);
