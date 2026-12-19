import assert from 'node:assert/strict';
import {mkdir} from 'node:fs/promises';
import {join} from 'node:path';
import {chromium} from 'playwright-core';

const base=process.env.PHYSIMESH_TEST_URL??'http://127.0.0.1:5173';
const target=process.env.PHYSIMESH_SCREENSHOTS;
if(target)await mkdir(target,{recursive:true});
const browser=await chromium.launch({
  executablePath:process.env.PHYSIMESH_BROWSER,
  headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']
});
try{
  const page=await browser.newPage({viewport:{width:1512,height:1000},acceptDownloads:true});
  const errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  const screenshot=async name=>{
    if(!target)return;
    await page.evaluate(()=>window.scrollTo(0,0));
    await page.screenshot({path:join(target,name+'.png'),fullPage:true,animations:'disabled'});
  };
  await page.goto(base);
  await page.getByText('Local API connected',{exact:true}).waitFor();
  await page.getByText('No generalized runs yet.',{exact:false}).waitFor();
  await screenshot('overview');
  await page.getByRole('link',{name:'Create experiment'}).click();
  assert.equal(await page.getByRole('button',{name:'Evaluate',exact:true}).isDisabled(),true);
  await page.getByText('Advanced',{exact:true}).click();
  await page.getByRole('button',{name:'Formal potential',exact:true}).click();
  await page.getByLabel('Initial oxidized concentration').fill('1 mM');
  await page.getByRole('checkbox',{name:'No reduced species initially'}).check();
  await page.getByRole('checkbox',{name:'Confirm starting concentrations for this pair'}).check();
  await page.getByRole('button',{name:'Prepare experiment'}).click();
  await page.getByRole('checkbox',{name:'I consent to exploratory execution'}).check();
  await page.getByRole('checkbox',{name:'I accept the declared assumptions'}).check();
  await page.getByRole('button',{name:'Review with API'}).click();
  await page.getByText('EXPLORATORY_READY',{exact:true}).waitFor();
  await page.getByLabel('Initial oxidized concentration').fill('1.1 mM');
  await page.getByRole('button',{name:'Start simulation'}).waitFor({state:'hidden'});
  await page.getByLabel('Initial oxidized concentration').fill('1 mM');
  await page.getByRole('checkbox',{name:'Confirm starting concentrations for this pair'}).check();
  await page.getByRole('button',{name:'Prepare experiment'}).click();
  await page.getByRole('button',{name:'Review with API'}).click();
  await page.getByText('EXPLORATORY_READY',{exact:true}).waitFor();
  await screenshot('experiment-readiness');
  await page.getByRole('button',{name:'Start simulation'}).click();
  await page.getByRole('button',{name:'Play',exact:true}).waitFor({timeout:310000});
  const id=await page.getByLabel('Generalized run ID').inputValue();
  assert.ok(id);
  await page.locator('.surface canvas').waitFor();
  const shared=await page.getByLabel('Concentration scale',{exact:true}).innerText();
  await page.getByLabel('Species',{exact:true}).selectOption({index:1});
  assert.equal(await page.getByLabel('Concentration scale',{exact:true}).innerText(),shared);
  await page.getByLabel('Auto-fit concentration scale').check();
  await page.getByLabel('Concentration scale',{exact:true}).filter({hasText:'Auto-fit'}).waitFor();
  await page.getByLabel('Auto-fit concentration scale').uncheck();
  await page.getByLabel('Species',{exact:true}).selectOption({index:0});
  await page.getByLabel('Distance',{exact:true}).selectOption('µm');
  const [png]=await Promise.all([page.waitForEvent('download'),page.getByRole('button',{name:'Export 3D image'}).click()]);
  assert.equal(png.suggestedFilename(),'physimesh-concentration-surface.png');
  if(target)await png.saveAs(join(target,'labeled-surface-export.png'));
  await screenshot('labeled-surface-workbench');
  await page.getByRole('checkbox',{name:'Time cross-section'}).uncheck();
  await page.getByRole('checkbox',{name:'Time cross-section'}).check();
  await page.getByRole('button',{name:'Play',exact:true}).click();
  await page.waitForFunction(()=>Number(document.querySelector('.timeline').value)>0);
  await page.getByRole('button',{name:'Pause playback'}).click();
  await screenshot('simulation-studio');
  await page.getByRole('button',{name:'Heatmap',exact:true}).click();
  await page.locator('.heatmaplayer image').waitFor();
  await screenshot('concentration-heatmap');
  await page.getByRole('button',{name:'Cyclic voltammetry'}).click();
  await page.locator('.scatterlayer .trace').first().waitFor();
  await screenshot('cyclic-voltammetry');
  await page.getByRole('button',{name:'Phase transport',exact:true}).click();
  await page.getByLabel('Species inventory (mol) versus Simulation time (s)',{exact:true}).waitFor();
  await page.getByRole('button',{name:'Current components',exact:true}).click();
  await page.getByText('Capacitive and background currents are unavailable.',{exact:false}).waitFor();
  await page.getByRole('link',{name:'Diagnostics',exact:true}).click();
  await page.getByText('Baseline checks',{exact:true}).waitFor();
  await screenshot('numerical-diagnostics');
  await page.getByRole('link',{name:'Reports',exact:true}).click();
  await page.getByRole('button',{name:'Open report'}).click();
  await page.getByRole('heading',{name:'provenance',exact:true}).waitFor();
  const [file]=await Promise.all([page.waitForEvent('download'),page.getByRole('button',{name:'Download PDF'}).click()]);
  assert.equal(file.suggestedFilename(),'physimesh-report.pdf');
  await screenshot('canonical-report');
  await page.getByRole('link',{name:'Comparisons',exact:true}).click();
  const response=await page.request.get(base+'/api/v1/generalized/jobs/'+id+'/result',{headers:{'X-PHYSIMESH-Client':'workbench'}});
  assert.equal(response.status(),200);
  const saved=await response.json();
  const arrays=saved.result.arrays;
  const comparison={csv:'potential,current\n'+arrays.potential_V.map((v,i)=>v+','+arrays.current_A[i]).join('\n'),
    metadata:{dataset_id:'source-derived-browser-check',provenance:'Saved solver waveform used to verify UI wiring',relationship:'source_derived',
      reference_electrode:JSON.parse(saved.authorization.configuration_json).reaction.reference_electrode,potential_unit:'V',current_unit:'A'}};
  await page.getByLabel('Experimental submission JSON').fill(JSON.stringify(comparison));
  await page.getByRole('button',{name:'Compare with API'}).click();
  await page.locator('.scatterlayer .trace').first().waitFor();
  await screenshot('comparison');
  await page.getByRole('link',{name:'Uncertainty',exact:true}).click();
  await page.getByRole('button',{name:'Load exact reference'}).click();
  await page.getByText('Source-bound reference configuration',{exact:true}).waitFor();
  assert.deepEqual(errors,[]);
  console.log('Browser workflow passed: empty state, authorization, simulation, WebGL, heatmap, CV, missing current components, playback, diagnostics, download and validated comparison.');
}finally{await browser.close();}

