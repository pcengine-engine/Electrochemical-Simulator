import assert from 'node:assert/strict';
import {readFile,writeFile} from 'node:fs/promises';
import {test} from 'node:test';
import {setTimeout as wait} from 'node:timers/promises';
const origin=process.env.PHYSIMESH_TEST_URL??'http://127.0.0.1:5173';
const call=(path,body)=>fetch(origin+'/api'+path,{method:body===undefined?'GET':'POST',headers:{'X-PHYSIMESH-Client':'workbench','Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
async function json(path,body,status=200){
  const response=await call(path,body);
  const value=await response.json();
  assert.equal(response.status,status,JSON.stringify(value).slice(0,500));
  return value;
}
const fixture=async()=>JSON.parse(await readFile(new URL('../../examples/generalized/hypothetical-formal.json',import.meta.url),'utf8'));

test('real Beta contract, OpenAPI, input errors and missing records',async()=>{
  const contract=await json('/v1/beta/contract');
  assert.equal(contract.predictive_authorized,false);
  const open=await json('/openapi.json');
  assert.ok(open.paths['/v1/generalized/jobs'].post);
  assert.ok(open.paths['/v1/uncertainty/jobs'].post);
  await json('/v1/generalized/authorize',{},422);
  await json('/v1/generalized/jobs/unknown',undefined,404);
  const history=await json('/v1/history');
  assert.ok(Array.isArray(history.jobs));
  const properties=JSON.parse(await readFile(new URL('../../examples/generalized/diffusivity-screen.json',import.meta.url),'utf8'));
  const screening=await json('/v1/generalized/property-screening',properties);
  assert.ok(Object.keys(screening).length>0);
});
test('real experiment to canonical report and comparison validation',{timeout:320_000},async()=>{
  const input={...await fixture(),exploratory_consent:true,assumed_consent:true};
  const authorization=await json('/v1/generalized/authorize',input);
  assert.equal(authorization.status,'EXPLORATORY_READY');
  const body={...input,expected_configuration_sha256:authorization.configuration_sha256,expected_source_sha256:authorization.source_sha256,expected_request_sha256:authorization.scientific_request_sha256};
  let job=await json('/v1/generalized/jobs',body,202);
  const path='/v1/generalized/jobs/'+job.id;
  while(['queued','running','cancelling'].includes(job.state)){
    await wait(800);
    job=await json(path);
  }
  assert.equal(job.state,'succeeded',JSON.stringify(job));
  const result=await json(path+'/result');
  assert.equal(result.result.status,'EXECUTED_EXPLORATORY');
  assert.equal(result.authorization.configuration_sha256,authorization.configuration_sha256);
  const {time_s,x_m,profiles_mol_m3,species_ids,current_A}=result.result.arrays;
  assert.ok(time_s.length>1);
  assert.equal(time_s.length,current_A.length);
  assert.equal(profiles_mol_m3[0].length,species_ids.length);
  assert.equal(profiles_mol_m3[0][0].length,x_m.length);
  const evidence=await json(path+'/evidence');
  assert.equal(evidence.job.id,job.id);
  const report=await json(path+'/report/json');
  assert.equal(report.provenance.job_id,job.id);
  assert.equal(report.provenance.result_sha256,evidence.result_sha256);
  const pdf=await call(path+'/report/pdf');
  assert.equal(pdf.status,200);
  assert.equal(Buffer.from(await pdf.arrayBuffer()).subarray(0,5).toString(),'%PDF-');
  await json(path+'/report/json',{csv:'invalid',metadata:{dataset_id:'fixture',provenance:'fixture',relationship:'unknown',reference_electrode:'mismatch',potential_unit:'V',current_unit:'A'}},422);
  if(process.env.PHYSIMESH_TEST_RUN_FILE)await writeFile(process.env.PHYSIMESH_TEST_RUN_FILE,job.id);
});
test('real seeded reference study produces source-bound samples',{timeout:510_000},async()=>{
  const reference=await json('/v1/reference');
  const policy=await json('/v1/uncertainty/execution-policy');
  let job=await json('/v1/uncertainty/jobs',{
    study:'independent',draws:2,seed:12,raw:reference.raw,expected_sha256:reference.configuration_sha256,
    expected_source_sha256:policy.source_sha256,exploratory_consent:true,assumed_consent:true,qualification_consent:true
  },202);
  const path='/v1/uncertainty/jobs/'+job.id;
  while(['queued','running','cancelling'].includes(job.state)){
    await wait(1000);
    job=await json(path);
  }
  assert.equal(job.state,'succeeded',JSON.stringify(job));
  assert.equal(job.completed_evaluations,2);
  const result=await json(path+'/result');
  assert.equal(result.seed,12);
  assert.equal(result.configuration_sha256,reference.configuration_sha256);
  assert.equal(result.estimate.statistics.quantiles.length,3);
  assert.equal((await call(path+'/evidence')).status,200);
});
