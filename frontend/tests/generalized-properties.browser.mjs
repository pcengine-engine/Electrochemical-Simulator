import assert from 'node:assert/strict';
import {chromium} from 'playwright-core';

const base=process.env.PHYSIMESH_TEST_URL??'http://127.0.0.1:5174';
const browser=await chromium.launch({executablePath:process.env.PHYSIMESH_BROWSER,headless:true});
try {
  const page=await browser.newPage();
  await page.goto(base+'/#experiment');
  await page.locator('#guided-compound').fill('ferrocene');
  await page.locator('#guided-solvent').fill('acetonitrile');
  await page.locator('#guided-electrolyte').fill('0.1 M TBAPF6');
  await page.getByText('EXACT_MATCH',{exact:true}).waitFor({timeout:30000});
  const responsePromise=page.waitForResponse(response=>response.url().endsWith('/v1/integration/formulation/properties'));
  await page.getByRole('button',{name:'Evaluate',exact:true}).click();
  const response=await responsePromise;
  const first=await response.json();
  assert.equal(response.status(),200,JSON.stringify(first).slice(0,400));
  assert.equal(first.chemical_id,'pubchem:7611');
  assert.deepEqual(first.pair.charges,[1,0]);
  assert.equal(first.fields.formal.value,'0 V');
  assert.equal(first.fields.formal.evidence,'literature');
  await page.getByText(/fields automatically filled/).waitFor({timeout:45000});
  for(const field of ['oxidized','reduced','material','reference','area','start','vertex','scan','temperature','oxD','redD','formal','kinetic','alpha']) {
    assert.ok(await page.locator('#guided-'+field).inputValue(),field);
  }
  await page.getByText('Solution and estimation inputs',{exact:true}).click();
  const viscosity=Number.parseFloat(await page.locator('#guided-viscosity').inputValue());
  const redD=Number.parseFloat(await page.locator('#guided-redD').inputValue());
  assert.ok(viscosity>0&&redD>0);
  assert.ok(Number.parseFloat(await page.locator('#guided-conductivity').inputValue())>0);
  const change=page.waitForResponse(r=>r.url().endsWith('/v1/integration/formulation/properties'));
  const manualViscosity=`${viscosity*2} Pa s`;
  await page.locator('#guided-viscosity').fill(manualViscosity);
  await change;
  await page.waitForFunction(original=>Math.abs(Number.parseFloat(document.querySelector('#guided-redD').value)/original-.5)<.001,redD);
  assert.equal(await page.locator('#guided-viscosity').inputValue(),manualViscosity);
  await page.getByRole('button',{name:'Confirm properties',exact:true}).click();
  await page.getByText('Confirmed',{exact:true}).waitFor();
  await page.getByLabel('I consent to exploratory execution').check();
  await page.getByLabel('I accept the declared assumptions').check();
  const review=page.waitForResponse(r=>r.url().endsWith('/v1/generalized/authorize'));
  await page.getByRole('button',{name:'Review with API'}).click();
  const authorization=await review;
  const authorized=await authorization.json();
  assert.equal(authorization.status(),200,JSON.stringify(authorized));
  assert.equal(authorized.status,'EXPLORATORY_READY');
  await page.getByText('EXPLORATORY_READY',{exact:true}).waitFor();
  const submission=page.waitForResponse(r=>r.url().endsWith('/v1/generalized/jobs')&&r.request().method()==='POST');
  await page.getByRole('button',{name:'Start simulation'}).click();
  const submitted=await submission;
  const job=await submitted.json();
  assert.equal(submitted.status(),202,JSON.stringify(job));
  const headers={'X-PHYSIMESH-Client':'workbench'};
  const endpoint=base+'/api/v1/generalized/jobs/'+job.id;
  let status=job;
  const deadline=Date.now()+300000;
  while(['queued','running','cancelling'].includes(status.state)&&Date.now()<deadline){
    await new Promise(resolve=>setTimeout(resolve,1000));
    status=await (await page.request.get(endpoint,{headers})).json();
  }
  assert.equal(status.state,'succeeded',JSON.stringify(status));
  const saved=await (await page.request.get(endpoint+'/result',{headers})).json();
  assert.ok(saved.result.arrays.current_A.some(value=>Math.abs(value)>0));
  const props=chemical_id=>page.request.post(base+'/api/v1/integration/formulation/properties',{headers,data:{chemical_id,context:{solvent:'water',electrolyte:'0.1 M KCl'}}});
  const acetoneResponse=await props('pubchem:180');
  assert.equal(acetoneResponse.status(),200);
  const acetone=await acetoneResponse.json();
  const cached=await (await props('pubchem:180')).json();
  assert.equal(cached.source,'sqlite_cache');
  assert.deepEqual(cached.fields,acetone.fields);
  assert.ok(acetone.screening.solvent.viscosity_Pa_s>0&&acetone.screening.electrolyte_screening.conductivity_S_m>0);
  assert.equal(acetone.fields.formal.evidence,'assumed');
  const verifyForm=async (compound,solvent,electrolyte)=>{
    const other=await browser.newPage();
    await other.goto(base+'/#experiment');
    await other.locator('#guided-compound').fill(compound);
    await other.locator('#guided-solvent').fill(solvent);
    await other.locator('#guided-electrolyte').fill(electrolyte);
    await other.getByText('EXACT_MATCH',{exact:true}).waitFor({timeout:30000});
    const lookup=other.waitForResponse(r=>r.url().endsWith('/v1/integration/formulation/properties'));
    await other.getByRole('button',{name:'Evaluate',exact:true}).click();
    const evaluated=await lookup;
    const proposal=await evaluated.json();
    assert.equal(evaluated.status(),200,JSON.stringify(proposal).slice(0,400));
    await other.getByText(/fields automatically filled/).waitFor({timeout:45000});
    for(const key of ['oxidized','reduced','material','reference','area','start','vertex','scan','temperature','oxD','redD','formal','kinetic','alpha']) {
      assert.ok(await other.locator('#guided-'+key).inputValue(),`${compound}: ${key}`);
    }
    await other.getByText('Solution and estimation inputs',{exact:true}).click();
    for(const key of ['electrolyteConcentration','viscosity','radius','conductivity']) {
      assert.ok(Number.parseFloat(await other.locator('#guided-'+key).inputValue())>0,`${compound}: ${key}`);
    }
    return {other,proposal};
  };
  const acetoneForm=await verifyForm('acetone','water','0.1 M KCl');
  assert.equal(acetoneForm.proposal.source,'sqlite_cache');
  assert.equal(acetoneForm.proposal.fields.formal.evidence,'assumed');
  await acetoneForm.other.close();
  const nmpiForm=await verifyForm('NMPI','dimethyl sulfoxide','0.1 M TBAPF6');
  assert.equal(nmpiForm.proposal.chemical_id,'pubchem:11074');
  assert.notEqual(nmpiForm.proposal.fields.viscosity.value,acetone.fields.viscosity.value);
  await nmpiForm.other.locator('#guided-redoxDirection').selectOption('reduction');
  await nmpiForm.other.waitForFunction(()=>document.querySelector('#guided-oxidized')?.value==='1 mM'&&document.querySelector('#guided-reduced')?.value==='0 mM');
  await nmpiForm.other.close();
  console.log(JSON.stringify({job_id:job.id,compound:'ferrocene',fields:Object.keys(first.fields).length,
    dependent_diffusion_ratio:.5,solver:saved.result.status,points:saved.result.arrays.current_A.length,
    verification:saved.result.verification.status,tested_compounds:{ferrocene:Object.keys(first.fields).length,acetone:Object.keys(acetoneForm.proposal.fields).length,NMPI:Object.keys(nmpiForm.proposal.fields).length},cache:cached.source}));
} finally {await browser.close();}
