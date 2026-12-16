import {useEffect,useMemo} from 'react';
import {Line} from '@react-three/drei';
import {CanvasTexture,LinearFilter} from 'three';

type Point=[number,number,number];
export type Axis={label:string; min:number; max:number; factor:number; from:Point; to:Point; offset:Point; titleOffset?:Point};
export const tickText=(value:number)=>String(Number(value.toPrecision(5)));
const fractions=[0,.25,.5,.75,1];
const translate=(p:Point,offset:Point,multiplier=1):Point=>
  [p[0]+offset[0]*multiplier,p[1]+offset[1]*multiplier,p[2]+offset[2]*multiplier];

function Label({label,position,title=false}:{label:string;position:Point;title?:boolean}) {
  const {texture,ratio}=useMemo(()=>{
    const canvas=document.createElement('canvas');
    const context=canvas.getContext('2d')!;
    const font=(title?'600':'400')+' 36px system-ui';
    context.font=font;
    canvas.width=Math.ceil(context.measureText(label).width)+20;
    canvas.height=56;
    context.font=font;
    context.fillStyle='#121b24';
    context.fillRect(0,0,canvas.width,canvas.height);
    context.fillStyle=title?'#d8e7ef':'#a9becb';
    context.textBaseline='middle';
    context.fillText(label,10,28);
    const texture=new CanvasTexture(canvas);
    texture.minFilter=LinearFilter;
    texture.generateMipmaps=false;
    return {texture,ratio:canvas.width/canvas.height};
  },[label,title]);
  useEffect(()=>()=>texture.dispose(),[texture]);
  const h=title?.29:.23;
  return <sprite scale={[ratio*h,h,1]} position={position} renderOrder={3}>
    <spriteMaterial map={texture} depthTest={false} depthWrite={false} toneMapped={false}/>
  </sprite>;
}

export function SurfaceAxes({axes}:{axes:Axis[]}) {
  return <>{axes.map(axis=><group key={axis.label}>
    <Line points={[axis.from,axis.to]} color="#9ab5c7" lineWidth={1.5}/>
    {(axis.min===axis.max?[0]:fractions).map(f=>{
      const point=axis.from.map((start,i)=>start+(axis.to[i]-start)*f) as Point;
      const text=tickText((axis.min+(axis.max-axis.min)*f)*axis.factor);
      return <group key={f}><Line points={[point,translate(point,axis.offset,.33)]} color="#9ab5c7"/>
        <Label label={text} position={translate(point,axis.offset)}/></group>;
    })}
    <Label label={axis.label} title position={translate(axis.from.map((p,i)=>(p+axis.to[i])/2) as Point,axis.titleOffset??axis.offset,2.4)}/>
  </group>)}</>;
}
