import assert from 'node:assert/strict';
import {chromium} from 'playwright-core';

const base=process.env.PHYSIMESH_TEST_URL??'http://127.0.0.1:5174';
const browser=await chromium.launch({executablePath:process.env.PHYSIMESH_BROWSER,headless:true,
  args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
try {
  const page=await browser.newPage();
  let propertyRequests=0;
  page.on('request',request=>{if(request.url().endsWith('/v1/integration/formulation/properties'))propertyRequests++;});
  await page.goto(base+'/#experiment');
  await page.locator('#guided-compound').fill('TEMPO');
  await page.getByText('EXACT_MATCH',{exact:true}).waitFor({timeout:30000});
  assert.equal(await page.locator('#guided-formal').count(),0);
  assert.equal(propertyRequests,0);
  await page.getByRole('button',{name:'Evaluate',exact:true}).click();
  await page.getByText(/fields automatically filled/).waitFor({timeout:45000});
  const expected={solvent:'acetonitrile',electrolyte:'0.1 M TBAPF6',reference:'Fc/Fc+',
    material:'glassy carbon',oxidized:'0 mM',reduced:'1 mM',temperature:'298.15 K',
    oxD:'2.20e-9 m2/s',redD:'2.20e-9 m2/s',formal:'0.17 V',kinetic:'6.74e-7 m/s',
    alpha:'0.5',area:'0.07065 cm2',start:'-0.1 V',vertex:'0.45 V',scan:'50 mV/s'};
  for(const [field,value] of Object.entries(expected))assert.equal(await page.locator('#guided-'+field).inputValue(),value,field);
  const cache=await page.request.post(base+'/api/v1/integration/formulation/properties',{headers:{'X-PHYSIMESH-Client':'workbench'},data:{chemical_id:'pubchem:2724126',context:{}}});
  assert.equal(cache.status(),200);
  const cached=await cache.json();
  assert.equal(cached.source,'sqlite_cache');
  assert.equal(cached.fields.formal.value,expected.formal);
  assert.ok(cached.descriptors.MolecularWeight);
  assert.ok(cached.screening.diffusivity_m2_s>0);
  await page.locator('#guided-redD').fill('2.5e-9 m2/s');
  await page.waitForFunction(()=>document.querySelector('#guided-oxD')?.value==='2.5e-09 m2/s');
  await page.locator('#guided-start').fill('-0.12 V');
  await page.locator('#guided-formal').fill('0.20 V');
  await page.waitForFunction(()=>document.querySelector('#guided-vertex')?.value==='0.48 V');
  assert.equal(await page.locator('#guided-start').inputValue(),'-0.12 V');
  assert.equal(await page.locator('#guided-redD').inputValue(),'2.5e-9 m2/s');
  await page.locator('#guided-temperature').fill('310 K');
  await page.waitForFunction(()=>{const value=document.querySelector('#guided-kinetic')?.value;return !!value&&value!=='6.74e-7 m/s';});
  assert.equal(await page.locator('#guided-formal').inputValue(),'0.20 V');
  await page.locator('#guided-temperature').fill('298.15 K');
  await page.waitForFunction(()=>document.querySelector('#guided-kinetic')?.value==='6.74e-7 m/s');
  await page.getByRole('button',{name:'Confirm properties',exact:true}).click();
  await page.getByText('Confirmed',{exact:true}).waitFor();
  await page.getByLabel('I consent to exploratory execution').check();
  await page.getByLabel('I accept the declared assumptions').check();
  const review=page.waitForResponse(response=>response.url().endsWith('/v1/generalized/authorize'));
  await page.getByRole('button',{name:'Review with API'}).click();
  const authorization=await review;
  const authorized=await authorization.json();
  assert.equal(authorization.status(),200,JSON.stringify(authorized));
  assert.equal(authorized.status,'EXPLORATORY_READY');
  const config=JSON.parse(authorized.configuration_json);
  assert.deepEqual(config.species.map(s=>s.charge),[1,0]);
  assert.equal(config.reaction.potential.evidence,'assumed');
  assert.equal(config.reaction.potential.quantity.value,0.20);
  assert.equal(config.start.quantity.value,-0.12);
  assert.equal(config.species[0].diffusivity.evidence,'assumed');
  assert.equal(config.species[1].diffusivity.evidence,'assumed');
  assert.equal(config.species[0].diffusivity.quantity.value,2.5e-9);
  assert.equal(config.species[1].diffusivity.quantity.value,2.5e-9);
  const submission=page.waitForResponse(response=>response.url().endsWith('/v1/generalized/jobs')&&response.request().method()==='POST');
  await page.getByRole('button',{name:'Start simulation'}).click();
  const submitted=await submission;
  const job=await submitted.json();
  assert.equal(submitted.status(),202,JSON.stringify(job));
  const endpoint=base+'/api/v1/generalized/jobs/'+job.id;
  let state=job;
  const deadline=Date.now()+300000;
  while(['queued','running','cancelling'].includes(state.state)&&Date.now()<deadline){
    await new Promise(resolve=>setTimeout(resolve,1000));
    state=await (await page.request.get(endpoint,{headers:{'X-PHYSIMESH-Client':'workbench'}})).json();
  }
  assert.equal(state.state,'succeeded',JSON.stringify(state));
  const saved=await (await page.request.get(endpoint+'/result',{headers:{'X-PHYSIMESH-Client':'workbench'}})).json();
  assert.ok(saved.result.arrays.current_A.length>1);
  assert.ok(saved.result.arrays.current_A.some(value=>Math.abs(value)>0));
  assert.deepEqual(saved.result.arrays.species_ids,['tempo_oxoammonium','tempo_radical']);
  console.log(JSON.stringify({job_id:job.id,autofilled_fields:Object.keys(expected).length,cache:cached.source,
    solver:saved.result.status,points:saved.result.arrays.current_A.length,verification:saved.result.verification.status}));
} finally {await browser.close();}
