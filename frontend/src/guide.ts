import type {Experiment,PropertyProfile} from './api';

type Source={schema_version:string;source_id:string;locator:string;method:string;version:string;conditions:Record<string,unknown>};
type Quantity={schema_version:string;value:number;units:string;basis:string};
type Parameter={name:string;quantity:Quantity|null;evidence:string;applicability:string;source:Source|null;[key:string]:unknown};
type Species={species_id:string;charge:number;identity_state:string;identity_source:Source;initial_concentration:Parameter;diffusivity:Parameter;[key:string]:unknown};
type Configuration={species:Species[];reaction:{reaction_id:string;reference_electrode:string;source:Source;stoichiometry:Record<string,number>;potential:Parameter;rate_constant:Parameter;transfer_coefficient:Parameter;[key:string]:unknown};temperature:Parameter;area:Parameter;start:Parameter;vertex:Parameter;end:Parameter;scan_rate:Parameter;cycles:number;[key:string]:unknown};

const units={
  concentration:{M:1000,mM:1,uM:.001,'mol/m3':1},
  distance:{mm:.001,cm:.01,m:1,um:1e-6,nm:1e-9,'Å':1e-10},
  area:{'mm2':1e-6,'cm2':1e-4,'m2':1},
  potential:{V:1,mV:.001},
  rate:{'V/s':1,'mV/s':.001},
  diffusivity:{'m2/s':1,'cm2/s':1e-4},
  kinetic:{'m/s':1,'cm/s':.01},
  temperature:{K:1},
  viscosity:{Pas:1,mPas:.001,cP:.001},
  conductivity:{'S/m':1,'mS/cm':.1},
  energy:{'J/mol':1,'kJ/mol':1000},
  coefficient:{'':1,'1':1}
} as const;
type Kind=keyof typeof units;
export function parseQuantity(input:string,kind:Kind) {
  const match=/^([+\-−]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+\-]?\d+)?)\s*(.*?)$/.exec(input.trim());
  if(!match)return undefined;
  const unit=match[2].replace(/[µμ]/g,'u').replaceAll('³','3').replaceAll('²','2').replace(/\s/g,'').replaceAll('^','');
  const factor=(units[kind] as Record<string,number>)[unit];
  if(!Object.hasOwn(units[kind],unit))return undefined;
  const value=Number(match[1].replace('−','-'))*factor;
  return Number.isFinite(value)?value:undefined;
}

const catalogue=[
  {name:'Lawsone',alias:'2-hydroxy-1,4-naphthoquinone',slug:'lawsone',locator:'https://doi.org/10.1016/j.snb.2012.03.067'},
  {name:'Juglone',alias:'5-hydroxy-1,4-naphthoquinone',slug:'juglone',locator:'https://www.sciencedirect.com/science/article/abs/pii/S0022072805000288'}
];
export const findCompound=(input:string)=>catalogue.find(p=>[p.name,p.alias,p.slug].some(name=>normalize(name)===normalize(input)));
const normalize=(input:string)=>input.trim().toLowerCase().replace(/[‐‑–—]/g,'-');

export const fields={
  compound:['Compound','e.g. juglone'],
  solvent:['Solvent','e.g. acetonitrile'],
  electrolyte:['Supporting electrolyte','e.g. 0.10 M tetrabutylammonium perchlorate'],
  ph:['pH (if applicable)','e.g. 7'],
  buffer:['Buffer (if applicable)','e.g. phosphate'],
  oxidized:['Initial oxidized concentration','e.g. 1 mM'],
  reduced:['Initial reduced concentration','e.g. 0.2 mM'],
  material:['Working-electrode material','e.g. glassy carbon'],
  diameter:['Disk diameter','e.g. 3 mm'],
  area:['Active area','e.g. 0.071 cm²'],
  reference:['Reference electrode','e.g. Ag/AgCl'],
  start:['Start potential','e.g. −0.25 V'],
  vertex:['Turnaround potential','e.g. −0.85 V'],
  scan:['Scan rate','e.g. 50 mV/s'],
  citation:['Source citation or DOI','Source for the declared setup or model inputs'],
  temperature:['Temperature','e.g. 298.15 K'],
  electrolyteConcentration:['Supporting electrolyte concentration','e.g. 0.1 M'],
  redoxDirection:['Identified species undergoes','Oxidation or reduction'],
  viscosity:['Solution viscosity','e.g. 0.001 Pa s'],
  radius:['Effective molecular radius','e.g. 0.3 nm'],
  conductivity:['Conductivity (screening)','e.g. 1 S/m'],
  redoxFreeEnergy:['Reduction free energy vs reference (optional)','e.g. −20 kJ/mol'],
  oxD:['Oxidized diffusivity','e.g. 1e-9 m²/s'],
  redD:['Reduced diffusivity','e.g. 1e-9 m²/s'],
  formal:['Formal potential','e.g. −0.55 V'],
  kinetic:['Heterogeneous rate constant','e.g. 1e-4 m/s'],
  alpha:['Transfer coefficient','e.g. 0.5']
} as const;
export type Field=keyof typeof fields;
export type Guide={values:Partial<Record<Field,string>>;zero:boolean;confirm:boolean;pair:boolean;disk:boolean;sample:boolean;evaluated?:boolean;automatic?:{profile:PropertyProfile;applied:Partial<Record<Field,string>>}};
type Issue={field:Field|'confirm'|'pair';message:string};
const present=(p:Parameter|undefined)=>p?.quantity?String(p.quantity.value)+' '+p.quantity.units:'';

export function seed(input:Experiment,sample=false):Guide {
  const c=input.configuration as unknown as Configuration;
  const context=input.formulation_context;
  const component=(context?.composition as {components?:{name:string}[]}|undefined)?.components;
  const ox=c.species?.find(s=>c.reaction?.stoichiometry?.[s.species_id]===-1);
  const red=c.species?.find(s=>c.reaction?.stoichiometry?.[s.species_id]===1);
  const profile=catalogue.find(p=>ox?.species_id===p.slug+'_neutral');
  const source=ox?.identity_source?.conditions;
  return {sample,evaluated:true,confirm:false,pair:false,zero:false,disk:false,values:{
    compound:sample?'Hypothetical reference pair':profile?.name??(input.formulation_context?'':input.formulation),
    solvent:component?.[0]?.name??String(context?.guided_solvent??source?.solvent??''),
    electrolyte:component?.[1]?.name??String(context?.guided_electrolyte??source?.supporting_electrolyte??''),
    buffer:String(context?.guided_buffer??''),ph:context?.ph==null?'':String(context.ph),
    oxidized:present(ox?.initial_concentration),reduced:present(red?.initial_concentration),
    material:String(context?.electrode_material??source?.electrode_material??''),area:present(c.area),reference:c.reaction?.reference_electrode,
    start:present(c.start),vertex:present(c.vertex),scan:present(c.scan_rate),
    temperature:present(c.temperature),oxD:present(ox?.diffusivity),redD:present(red?.diffusivity),
    formal:present(c.reaction?.potential),kinetic:present(c.reaction?.rate_constant),alpha:present(c.reaction?.transfer_coefficient)
  }};
}

export function prepare(guide:Guide,base:Experiment) {
  const issues:Issue[]=[];
  const values=guide.values;
  const text=(field:Field)=>values[field]?.trim()??'';
  const fail=(field:Issue['field'],message:string)=>issues.push({field,message});
  function read(field:Field,kind:Kind,valid:(v:number)=>boolean,expected:string) {
    const value=parseQuantity(text(field),kind);
    if(value===undefined||!valid(value))fail(field,'Enter '+expected+'.');
    return value??0;
  }
  const profile=findCompound(text('compound'));
  const autoPair=guide.automatic?.profile.pair;
  if(base.stokes_einstein?.length&&!profile&&!autoPair)
    fail('compound','This draft has a source-bound diffusivity estimate. Use Advanced → Structured fields to preserve its composition and estimate inputs.');
  const keepPair=!profile&&!guide.sample&&text('compound')===base.formulation;
  if(!profile&&!autoPair&&!guide.sample&&!keepPair)fail('compound','Confirm the compound identity below, then import its supported redox pair in Advanced.');
  if((profile||autoPair)&&!guide.pair)fail('pair','Confirm the proposed one-electron pair for your conditions.');
  if(!text('solvent'))fail('solvent','Enter the solvent.');
  else if(profile&&!autoPair&&!['acetonitrile','acn','mecn','ch3cn','ch₃cn'].includes(normalize(text('solvent'))))
    fail('solvent','This catalogue pair is for an exploratory acetonitrile model. Import a source-backed pair for another medium.');
  if(!text('electrolyte')||parseQuantity(text('electrolyte'),'concentration')!==undefined||
    /^(?:[\d.e+\-]+\s*\S+\s+)?supporting electrolyte$/i.test(text('electrolyte')))
    fail('electrolyte','Name the supporting electrolyte.');
  if(!text('material'))fail('material','Enter the working-electrode material.');
  if(!text('reference'))fail('reference','Enter the reference electrode.');
  const ph=text('ph')?parseQuantity(text('ph'),'coefficient'):undefined;
  if(text('ph')&&(ph===undefined||ph<0||ph>14))fail('ph','Enter a pH from 0 to 14.');
  const ox=read('oxidized','concentration',v=>v>=0,'a nonnegative concentration with units, such as 1 mM');
  const red=guide.zero?0:read('reduced','concentration',v=>v>=0,'a nonnegative concentration with units, or select No reduced species initially');
  if(ox===0&&red===0&&!issues.some(i=>i.field==='oxidized'||i.field==='reduced'))fail('oxidized','At least one starting concentration must be positive.');
  if(!guide.confirm)fail('confirm','Confirm both starting concentrations.');
  const start=read('start','potential',()=>true,'a start potential with units');
  const vertex=read('vertex','potential',v=>v!==start,'a turnaround potential with units different from the start');
  const scan=read('scan','rate',v=>v>0,'a positive scan rate with units');
  const diameter=guide.disk?read('diameter','distance',v=>v>0,'a positive disk diameter with units'):0;
  const calculatedArea=Math.PI*(diameter/2)**2;
  const area=guide.disk&&!text('area')?calculatedArea:read('area','area',v=>v>0,'a positive active area with units');
  if(guide.disk&&text('area')&&area>0&&calculatedArea>0&&Math.abs(area-calculatedArea)/calculatedArea>0.01)
    fail('area','The explicit active area differs from the disk area by more than 1%. Choose one area.');
  const temperature=read('temperature','temperature',v=>v>0,'a temperature in K');
  const oxD=read('oxD','diffusivity',v=>v>0,'a positive oxidized diffusivity with units');
  const redD=read('redD','diffusivity',v=>v>0,'a positive reduced diffusivity with units');
  const formal=read('formal','potential',()=>true,'a formal potential with units');
  const kinetic=read('kinetic','kinetic',v=>v>0,'a positive rate constant with units');
  const alpha=read('alpha','coefficient',v=>v>0&&v<1,'a transfer coefficient between 0 and 1');
  for(const [field,kind,label] of [['electrolyteConcentration','concentration','a positive electrolyte concentration'],['viscosity','viscosity','a positive viscosity'],['radius','distance','a positive molecular radius'],['conductivity','conductivity','a positive conductivity'],['redoxFreeEnergy','energy','a reaction free energy']] as const) {
    if(text(field))read(field,kind,value=>field==='redoxFreeEnergy'||value>0,label+' with units');
  }
  const preview=[['oxidized','Oxidized concentration',text('oxidized'),ox,'mol/m³'],
    ['reduced','Reduced concentration',guide.zero?'No reduced species initially':text('reduced'),red,'mol/m³'],
    ['area','Electrode area',guide.disk&&!text('area')?'Calculated from disk diameter':text('area'),area,'m²'],
    ['start','Start potential',text('start'),start,'V'],['vertex','Turnaround potential',text('vertex'),vertex,'V'],
    ['start','End potential','Set equal to start for one triangular cycle',start,'V'],['scan','Scan rate',text('scan'),scan,'V/s'],
    ['temperature','Temperature',text('temperature'),temperature,'K'],['oxD','Oxidized diffusivity',text('oxD'),oxD,'m²/s'],
    ['redD','Reduced diffusivity',text('redD'),redD,'m²/s'],['formal','Formal potential',text('formal'),formal,'V'],
    ['kinetic','Heterogeneous rate constant',text('kinetic'),kinetic,'m/s'],['alpha','Transfer coefficient',text('alpha'),alpha,'']]
    .filter(([key])=>!issues.some(i=>i.field===key||(key==='area'&&i.field==='diameter')))
    .map(([,label,original,value,unit])=>[label,original,value,unit]);
  if(issues.length)return {issues,preview};
  const result=structuredClone(base);
  const c=result.configuration as unknown as Configuration;
  const formulation=autoPair?autoPair.reduced+'-guided':profile?profile.slug+'-guided':base.formulation;
  if(!Array.isArray(c.species)||c.species.length!==2||!c.reaction?.stoichiometry) {
    fail('compound','Import a valid two-species request before using guided preparation.');
    return {issues,preview};
  }
  const pair=[-1,1].map(sign=>c.species.find(s=>c.reaction.stoichiometry[s.species_id]===sign));
  if(!pair[0]||!pair[1]){
    fail('compound','The selected draft requires a balanced pair with coefficients −1 and +1.');
    return {issues,preview};
  }
  const conditions={formulation,phase:'bulk',temperature_K:temperature,electrode_material:text('material'),
    solvent:text('solvent'),supporting_electrolyte:text('electrolyte'),...(text('electrolyteConcentration')?{supporting_electrolyte_concentration:text('electrolyteConcentration')}:{}),...(text('buffer')?{buffer:text('buffer')}:{}),...(ph!==undefined?{ph}:{})};
  const source:Source={schema_version:'1.1',source_id:'guided-user-inputs',locator:text('citation')||'Guided experiment entries',
    method:'User-declared values for exploratory execution',version:'1',conditions};
  function assign(p:Parameter,value:number,units:string,basis='not_applicable',method=source.method) {
    const mapping:Record<string,Field>={D_ox:'oxD',D_red:'redD',c_ox:'oxidized',c_red:'reduced',E0:'formal',k0:'kinetic',alpha:'alpha',T:'temperature',A:'area',start:'start',vertex:'vertex',scan:'scan'};
    const field=mapping[p.name];
    const automatic=field&&!(field==='reduced'&&guide.zero)&&guide.automatic?.applied[field]===text(field)?guide.automatic?.profile.fields[field]:undefined;
    Object.assign(p,{quantity:{schema_version:'1.1',value,units,basis},evidence:automatic?.evidence==='literature'?'literature':'assumed',origin:'supplied',applicability:'target_conditions',
      uncertainty:{schema_version:'1.1',kind:'unknown',lower:null,upper:null,correlation_group:null},
      source:automatic?{...source,source_id:guide.automatic!.profile.version,locator:automatic.locator,method:automatic.method,conditions:{...conditions,screening_evidence:automatic.evidence,property_context:guide.automatic!.profile.context}}:{...source,method},
      applicability_reason:automatic?'Exploratory source-linked proposal for the reviewed context':'Declared for this experiment',limitations:automatic?.limitations??['User-declared input; citation is not independently verified']});
  }
  const [oxidized,reduced]=pair as [Species,Species];
  if(profile||autoPair){
    const identitySource={...source,source_id:autoPair?guide.automatic!.profile.version:profile!.slug+'-profile',locator:autoPair?.locator??profile!.locator,method:autoPair?.evidence==='assumed'?'Hypothetical electron-only charge-state pair accepted by user':'Candidate one-electron redox pair confirmed by user'};
    [oxidized,reduced].forEach((s,i)=>{
      Object.assign(s,{species_id:autoPair?(i?autoPair.reduced:autoPair.oxidized):profile!.slug+(i?'_radical_anion':'_neutral'),phase:'bulk',charge:autoPair?autoPair.charges[i]:-i,identity_state:'user_confirmed',identity_source:identitySource,atoms:autoPair?.atoms??{C:10,H:6,O:3}});
      s.diffusivity.chemical_id=s.initial_concentration.chemical_id=s.species_id;
    });
    Object.assign(c.reaction,{reaction_id:autoPair?autoPair.reduced+'_one_electron':profile!.slug+'_first_reduction',electrons:1,stoichiometry:{[oxidized.species_id]:-1,[reduced.species_id]:1},source:identitySource});
    Object.assign(c.reaction,{potential_kind:'formal',activity_convention:'concentration_formal',kinetic_model:'concentration_bv'});
    for(const key of ['model_version','standard_state','standard_concentration','activity_coefficients','quotient','waveform_reference'])delete c[key];
    c.assumptions=['closed_outer_boundary','concentration_formal_potential','constant_diffusivity','homogeneous_liquid','no_side_reactions','planar_1d','supporting_electrolyte_no_migration','zero_resistance_and_capacitance'];
    delete result.stokes_einstein;
  }
  assign(oxidized.initial_concentration,ox,'mol/m3','environment_volume');
  assign(reduced.initial_concentration,red,'mol/m3','environment_volume');
  assign(oxidized.diffusivity,oxD,'m2/s');assign(reduced.diffusivity,redD,'m2/s');
  assign(c.area,area,'m2','not_applicable',guide.disk&&!text('area')?'Calculated geometric area from disk diameter':source.method);
  assign(c.temperature,temperature,'K');assign(c.start,start,'V');assign(c.vertex,vertex,'V');
  assign(c.end,start,'V','not_applicable','End set equal to start for the single triangular cycle');
  assign(c.scan_rate,scan,'V/s');assign(c.reaction.potential,formal,'V');
  assign(c.reaction.rate_constant,kinetic,'m/s');assign(c.reaction.transfer_coefficient,alpha,'1');
  c.reaction.reference_electrode=text('reference');
  c.cycles=1;
  result.formulation=formulation;
  result.numerics='automatic';
  result.formulation_context={phase:oxidized.phase,electrode_geometry:'planar',electrode_material:text('material'),
    migration:'neglected_supporting_electrolyte',convection:'none',resistance_ohm:0,
    equilibration:'Uniform initial concentrations',...(ph!==undefined?{ph}:{}),
    phase_assessment:null};
  delete result.expected_sha256;
  return {issues,preview,result};
}


