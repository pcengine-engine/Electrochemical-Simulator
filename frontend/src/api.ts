export type JobState = 'queued'|'running'|'cancelling'|'cancelled'|'succeeded'|'failed'|'interrupted';
export interface Job { id: string; state: JobState; created_at?: number; failure?: string|null; milestones?: unknown[]; result_sha256?: string|null; elapsed_seconds?: number|null; progress?: unknown; }
export interface JobStorage {
  used_bytes:number;budget_bytes:number;free_bytes:number;pending_jobs:number;
  reserve_bytes:number;min_free_bytes:number;
  jobs:{id:string;state:JobState;created:number;kind:{generalized:boolean;uncertainty:boolean}}[];
  archives:{id:string;bytes:number}[];
}
export interface ChemicalIdentity {canonical_id:string;name:string;formula:string;charge:number;locator:string;confirmation:string;molecular_weight_g_mol?:number;smiles?:string;inchikey?:string;retrieved_at?:string}
export interface ChemicalLookup {status:string;source:string;candidates:ChemicalIdentity[];message?:string;truncated?:boolean}
export interface PropertySuggestion {value:string;evidence:'literature'|'assumed'|'estimated';locator:string;method:string;uncertainty:string;limitations:string[]}
export interface PropertyProfile {chemical_id:string;source:string;context:Record<string,string>;pair:{oxidized:string;reduced:string;charges:[number,number];atoms:Record<string,number>;name:string;locator:string;direction?:'oxidation'|'reduction';evidence?:'literature'|'assumed'}|null;fields:Record<string,PropertySuggestion>;notes:string[];descriptors:Record<string,unknown>;descriptor_locator:string;screening:unknown;version:string}
export interface Experiment {
  configuration: Record<string, unknown>; formulation: string;
  formulation_context?: Record<string,unknown>|null; exploratory_consent: boolean;
  assumed_consent: boolean; estimated_consent?: boolean; stokes_einstein?: unknown[];
  expected_sha256?: string|null; numerics?: 'automatic'|'explicit';
}
export interface Authorization {
  status: string; configuration_json: string; model_version: string; configuration_sha256: string;
  source_sha256: string; scientific_request_sha256: string; qualification_status: string;
  experimental_validity: string; predictive_authorized: boolean;
  numerical_setup: Record<string,unknown>; parameter_evidence: [string,string,string][];
}
export interface Arrays {
  time_s: number[]; potential_V: number[]; current_A: number[]; species_ids: string[]; x_m: number[];
  profiles_mol_m3: number[][][]; surface_mol_m3: number[][]; reaction_flux_mol_m2_s: number[];
  inventory_mol: number[][]; balance_residual_mol: number[][]; roundoff_added_mol: number[];
}
interface Peak {index:number;time_s:number;potential_V:number;current_A:number}
export interface Metrics extends Record<string,unknown> {
  branches:{direction:'increasing'|'decreasing';start_index:number;end_index:number}[];
  peaks:{anodic:Peak|null;cathodic:Peak|null};sampled_peak_separation_V:number|null;
}
export interface Result {
  authorization: Authorization; source_sha256: string; request_sha256: string;
  result: { status:string; route:string; arrays:Arrays; metrics:Metrics;
    verification:{status:string; baseline:{metrics?:Record<string,number>;checks?:Record<string,boolean>;passed?:boolean;limit?:number}; axis_studies:Record<string,unknown>; scope:string};
    thermodynamics:{equilibrium_potential_V:(number|null)[];overpotential_V:(number|null)[]};
    transport:Record<string,unknown>[]; predictive_authorized:boolean };
}
export interface ExperimentalSubmission {
  csv:string; metadata:{dataset_id:string; provenance:string; relationship:'independent'|'fitted'|'source_derived'|'unknown';
    reference_electrode:string; potential_unit:'V'|'mV'; current_unit:string;
    electrode_area_cm2?:number; scan_rate_V_s?:number; simulated_start_cycle?:number};
}
export interface Study {study:'independent'|'correlated'|'sobol'|'conditional';draws:number;seed:number;raw:string;expected_sha256:string;expected_source_sha256:string;exploratory_consent:boolean;assumed_consent:boolean;qualification_consent:boolean}
export class ApiError extends Error {
  constructor(public status:number, public detail:unknown) {
    super('HTTP '+status+' · '+(typeof detail==='string'?detail:JSON.stringify(detail)));
  }
}
async function response(path:string, body?:unknown, signal?:AbortSignal) {
  let res:Response;
  try {
    res = await fetch('/api'+path,{method:body===undefined?'GET':'POST',signal,
      headers:{'X-PHYSIMESH-Client':'workbench',...(body===undefined?{}:{'Content-Type':'application/json'})},
      body:body===undefined?undefined:JSON.stringify(body)});
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new Error('The workbench could not connect to its local API gateway.');
  }
  if (!res.ok) {
    const failure:unknown = await res.json().catch(()=>null);
    const detail = failure && typeof failure==='object' && 'detail' in failure ? failure.detail : res.statusText;
    throw new ApiError(res.status,detail);
  }
  return res;
}
const json = async <T>(path:string, body?:unknown, signal?:AbortSignal):Promise<T> => (await response(path,body,signal)).json();
const general=(id:string)=>'/v1/generalized/jobs/'+encodeURIComponent(id);
const uncertain=(id:string)=>'/v1/uncertainty/jobs/'+encodeURIComponent(id);
const reference=(id:string)=>'/v1/jobs/'+encodeURIComponent(id);
export const active=(state:JobState)=>['queued','running','cancelling'].includes(state);
export const api = {
  storage:()=>json<JobStorage>('/v1/storage'),
  archiveJob:(id:string)=>json<{id:string;bytes:number}>('/v1/storage/archive/'+encodeURIComponent(id),{}),
  purgeFailed:()=>json<{deleted:string[]}>('/v1/storage/purge-failed',{}),
  archivedJob:(id:string)=>response('/v1/storage/archive/'+encodeURIComponent(id)),
  formulationExamples:()=>json<Record<string,unknown>>('/v1/integration/formulation/examples'),
  recognize:(query:string,signal?:AbortSignal)=>json<ChemicalLookup>('/v1/integration/formulation/recognize',{query},signal),
  compoundProperties:(chemical_id:string,context:Record<string,string>,signal?:AbortSignal)=>json<PropertyProfile>('/v1/integration/formulation/properties',{chemical_id,context},signal),
  formulationReview:(request:unknown)=>json<any>('/v1/integration/formulation/review',{request}),
  formulationFreeze:(body:unknown)=>json<any>('/v1/integration/formulation/freeze',body),
  formulationReplay:(bundle_json:string)=>json<any>('/v1/integration/formulation/replay',{bundle_json}),
  heldoutExample:()=>json<any>('/v1/integration/heldout/example'),
  heldoutValidate:(experiment:unknown)=>json<any>('/v1/integration/heldout/validate',{experiment}),
  referenceJob:(id:string)=>json<Job>(reference(id)),
  submitReference:(body:unknown)=>json<Job>('/v1/jobs',body),
  status:(s?:AbortSignal)=>json<Record<string,unknown>>('/v1/status',undefined,s),
  reference:()=>json<{raw:string;configuration_sha256:string}>('/v1/reference'),
  contract:(s?:AbortSignal)=>json<Record<string,unknown>>('/v1/beta/contract',undefined,s),
  openapi:()=>json<{paths:Record<string,unknown>}>('/openapi.json'),
  policy:()=>json<Record<string,unknown>>('/v1/generalized/policy'),
  authorize:(body:Experiment)=>json<Authorization>('/v1/generalized/authorize',body),
  screen:(body:unknown)=>json<unknown>('/v1/generalized/property-screening',body),
  submit:(body:Experiment,a:Authorization)=>json<Job>('/v1/generalized/jobs',{...body,
    expected_configuration_sha256:a.configuration_sha256,expected_source_sha256:a.source_sha256,
    expected_request_sha256:a.scientific_request_sha256}),
  job:(id:string,s?:AbortSignal)=>json<Job>(general(id),undefined,s),
  cancel:(id:string)=>json<Job>(general(id)+'/cancel',{}),
  result:(id:string,s?:AbortSignal)=>json<Result>(general(id)+'/result',undefined,s),
  evidence:(id:string)=>response(general(id)+'/evidence'),
  report:(id:string,format:'json'|'pdf',body?:ExperimentalSubmission)=>response(general(id)+'/report/'+format,body),
  history:(s?:AbortSignal)=>json<{jobs:Job[]}>('/v1/history',undefined,s),
  referenceWaveform:(id:string,role:'baseline'|'optimized')=>response(reference(id)+'/export/'+role+'/csv'),
  referenceComparison:(id:string)=>json<unknown>(reference(id)+'/comparison'),
  measuredComparison:(id:string,role:'baseline'|'optimized',body:ExperimentalSubmission)=>json<unknown>(reference(id)+'/experimental-comparison/'+role,body),
  referenceReport:(id:string,role:'baseline'|'optimized',format:'json'|'pdf')=>response(reference(id)+'/report/'+role+'/'+format),
  uncertaintyPolicy:()=>json<Record<string,unknown>>('/v1/uncertainty/execution-policy'),
  startStudy:(body:Study)=>json<Job>('/v1/uncertainty/jobs',body),
  study:(id:string,s?:AbortSignal)=>json<Job>(uncertain(id),undefined,s),
  studyCommand:(id:string,action:'cancel'|'resume')=>json<Job>(uncertain(id)+'/'+action,{}),
  studyResult:(id:string,s?:AbortSignal)=>json<unknown>(uncertain(id)+'/result',undefined,s),
  studyEvidence:(id:string,signal?:AbortSignal)=>response(uncertain(id)+'/evidence',undefined,signal)
};
export function save(blob:Blob,name:string) {
  const href=URL.createObjectURL(blob);
  const link=document.createElement('a');
  link.href=href; link.download=name; link.click();
  setTimeout(()=>URL.revokeObjectURL(href),1000);
}
export async function download(result:Promise<Response>,name:string) {
  save(await (await result).blob(),name);
}


