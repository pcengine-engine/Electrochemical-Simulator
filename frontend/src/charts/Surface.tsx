import {useEffect,useMemo,useRef,useState} from 'react';
import {Canvas} from '@react-three/fiber';
import {Grid, Line, OrbitControls, GizmoHelper, GizmoViewport} from '@react-three/drei';
import {BufferGeometry,Float32BufferAttribute,Color,DoubleSide,Vector3} from 'three';
import type {Arrays} from '../api';
import {indices} from './data';
import {number} from '../ui';
import {save} from '../api';
import {SurfaceAxes,tickText,type Axis} from './SurfaceAxes';

function extent(profiles:Arrays['profiles_mol_m3'],species?:number) {
  let min=Infinity,max=-Infinity;
  for(const frame of profiles)for(let i=0;i<frame.length;i++){
    if(species!==undefined&&i!==species)continue;
    for(const value of frame[i]){min=Math.min(value,min);max=Math.max(value,max);}
  }
  return {min,max};
}

export default function Surface({arrays,species,index,setIndex,scale}:{arrays:Arrays;species:number;index:number;setIndex:(i:number)=>void;scale:string}) {
  const [reset,setReset]=useState(0);
  const [grid,setGrid]=useState(true);
  const [slice,setSlice]=useState(true);
  const [pres,setPres]=useState<'orbit'|'top'|'section'>('orbit');
  const [point,setPoint]=useState<number>();
  const [autoFit,setAutoFit]=useState(false);
  const [micrometers,setMicrometers]=useState(false);
  const [millimolar,setMillimolar]=useState(false);
  const canvas=useRef<HTMLCanvasElement>(null);
  const shared=useMemo(()=>extent(arrays.profiles_mol_m3),[arrays]);
  const fitted=useMemo(()=>autoFit?extent(arrays.profiles_mol_m3,species):shared,[arrays,species,autoFit,shared]);
  const palette=useMemo(()=>scale==='amber'?['#352618','#ffd477']:['#132241','#61d8cc'],[scale]);
  const model=useMemo(()=>{
    const ts=indices(arrays.time_s.length,150), xs=indices(arrays.x_m.length,110);
    const samples=ts.flatMap(t=>xs.map(x=>arrays.profiles_mol_m3[t][species][x]));
    const {min,max}=fitted;
    const xRange=arrays.x_m.at(-1)!-arrays.x_m[0]||1;
    const tRange=arrays.time_s.at(-1)!-arrays.time_s[0]||1;
    const xPos=(x:number)=>6*(arrays.x_m[x]-arrays.x_m[0])/xRange-3;
    const zPos=(t:number)=>4*(arrays.time_s[t]-arrays.time_s[0])/tRange-2;
    const height=(v:number)=>2.5*(v-min)/(max-min||1);
    const positions:number[]=[],colors:number[]=[],faces:number[]=[];
    const [low,high]=palette.map(value=>new Color(value));
    const shade=new Color();
    ts.forEach((t,r)=>xs.forEach((x,c)=>{
      const i=r*xs.length+c, v=samples[i];
      positions.push(xPos(x),height(v),zPos(t));
      colors.push(...shade.copy(low).lerp(high,(v-min)/(max-min||1)).toArray());
      if(r&&c)faces.push(i,i-1,i-xs.length,i-1,i-xs.length-1,i-xs.length);
    }));
    const geometry=new BufferGeometry();
    geometry.setAttribute('position',new Float32BufferAttribute(positions,3));
    geometry.setAttribute('color',new Float32BufferAttribute(colors,3));
    geometry.setIndex(faces);geometry.computeVertexNormals();
    return {geometry,xPos,zPos,height,min,max,ts,xs};
  },[arrays,species,fitted,palette]);
  useEffect(()=>()=>model.geometry.dispose(),[model]);
  const slicePoints=useMemo(()=>model.xs.map(x=>new Vector3(model.xPos(x),model.height(arrays.profiles_mol_m3[index][species][x])+0.025,model.zPos(index))),[model,arrays,index,species]);
  const t=point===undefined?undefined:model.ts[Math.floor(point/model.xs.length)];
  const x=point===undefined?undefined:model.xs[point%model.xs.length];
  const camera: [number,number,number]=pres==='top'?[0,11,0.01]:pres==='section'?[0,2,10]:[7,5,7];
  const distanceUnit=micrometers?'µm':'m';
  const distanceFactor=micrometers?1e6:1;
  // 1 mol/m³ equals 1 mM.
  const concentrationUnit=millimolar?'mM':'mol/m³';
  const axes=useMemo<Axis[]>(()=>[
    {label:'X · Distance ('+distanceUnit+')',min:arrays.x_m[0],max:arrays.x_m.at(-1)!,factor:distanceFactor,from:[-3,0,2],to:[3,0,2],offset:[0,-.1,.42]},
    {label:'Y · Time (s)',min:arrays.time_s[0],max:arrays.time_s.at(-1)!,factor:1,from:[3,0,-2],to:[3,0,2],offset:[.47,-.1,0]},
    {label:'Z · Concentration ('+concentrationUnit+')',min:model.min,max:model.max,factor:1,from:[3,0,-2],to:[3,2.5,-2],offset:[.57,0,-.12]}
  ],[arrays,distanceUnit,distanceFactor,concentrationUnit,model.min,model.max]);
  const legend=tickText(model.min)+' – '+tickText(model.max)+' '+concentrationUnit;
  function exportImage() {
    const source=canvas.current;
    if(!source)return;
    const output=document.createElement('canvas');
    const footer=Math.max(76,source.width*.071);
    output.width=source.width;output.height=source.height+footer;
    const ctx=output.getContext('2d');
    if(!ctx)return;
    ctx.fillStyle='#121b24';ctx.fillRect(0,0,output.width,output.height);
    ctx.drawImage(source,0,0);
    const textSize=Math.max(14,source.width*.013);
    ctx.font=textSize+'px system-ui';ctx.fillStyle='#d8e7ef';
    ctx.fillText(arrays.species_ids[species]+' · '+axes.map(axis=>axis.label).join('  |  '),16,source.height+textSize+8,output.width-32);
    const gradient=ctx.createLinearGradient(16,0,156,0);
    gradient.addColorStop(0,palette[0]);gradient.addColorStop(1,palette[1]);
    ctx.fillStyle=gradient;ctx.fillRect(16,source.height+textSize+19,140,13);
    ctx.fillStyle='#d8e7ef';ctx.fillText(legend,166,source.height+textSize+31);
    output.toBlob(blob=>{if(blob)save(blob,'physimesh-concentration-surface.png');});
  }
  return <>
    <div className="row surface-controls"><select aria-label="Camera preset" value={pres} onChange={e=>{setPres(e.target.value as typeof pres);setReset(v=>v+1);}}><option value="orbit">Perspective</option><option value="top">Top</option><option value="section">Section</option></select><button onClick={()=>setReset(v=>v+1)}>Reset camera</button><label><input type="checkbox" checked={grid} onChange={e=>setGrid(e.target.checked)}/> Grid</label><label><input type="checkbox" checked={slice} onChange={e=>setSlice(e.target.checked)}/> Time cross-section</label></div>
    <div className="row surface-controls">
      <label><input type="checkbox" checked={autoFit} onChange={e=>setAutoFit(e.target.checked)}/> Auto-fit concentration scale</label>
      <label>Distance <select aria-label="Distance" value={distanceUnit} onChange={e=>setMicrometers(e.target.value==='µm')}><option>m</option><option>µm</option></select></label>
      <label>Concentration <select aria-label="Concentration unit" value={concentrationUnit} onChange={e=>setMillimolar(e.target.value==='mM')}><option>mol/m³</option><option>mM</option></select></label>
      <button onClick={exportImage}>Export 3D image</button>
    </div>
    <div className="surface"><Canvas key={reset} gl={{preserveDrawingBuffer:true}} onCreated={({gl})=>{canvas.current=gl.domElement;}} camera={{position:camera,fov:45}} fallback={<p>WebGL is unavailable on this device.</p>}>
      <color attach="background" args={['#121b24']}/><ambientLight intensity={1.8}/><directionalLight position={[4,8,5]} intensity={1.4}/>
      {grid&&<Grid args={[8,6]} sectionColor="#42606e" cellColor="#293c49" position={[0,-0.04,0]}/>}
      <mesh geometry={model.geometry} onPointerOut={()=>setPoint(undefined)} onPointerMove={e=>setPoint(e.face?.a)} onClick={e=>{if(e.face)setIndex(model.ts[Math.floor(e.face.a/model.xs.length)]);}}>
        <meshStandardMaterial vertexColors side={DoubleSide} roughness={0.82}/>
      </mesh>
      {slice&&<Line points={slicePoints} color="#ffffff" lineWidth={2}/>}
      <SurfaceAxes axes={axes}/>
      <OrbitControls makeDefault target={[0,.6,0]}/>
      <GizmoHelper alignment="bottom-right" margin={[64,64]}><GizmoViewport labels={['X','Z','Y']}/></GizmoHelper>
    </Canvas></div>
    <p className="legend" aria-label="Concentration scale"><span className="color-ramp" style={{background:'linear-gradient(to right,'+palette.join(',')+')'}}/> {legend} · {autoFit?'Auto-fit':'Shared across species'}</p>
    <p className="muted">{t!==undefined&&x!==undefined?'X '+number(arrays.x_m[x]*distanceFactor)+' '+distanceUnit+' · Y '+number(arrays.time_s[t])+' s · Z '+number(arrays.profiles_mol_m3[t][species][x])+' '+concentrationUnit:'Inspect a displayed mesh sample with the pointer. Click to select its time.'}</p>
  </>;
}



