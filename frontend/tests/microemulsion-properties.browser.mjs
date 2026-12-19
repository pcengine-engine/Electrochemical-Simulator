import assert from 'node:assert/strict';
import {chromium} from 'playwright-core';
const base=process.env.PHYSIMESH_TEST_URL??'http://127.0.0.1:5174';
const browser=await chromium.launch({executablePath:process.env.PHYSIMESH_BROWSER,headless:true});
const page=await browser.newPage({viewport:{width:1360,height:768}});
try {
  await page.goto(base);
  await page.getByText('Local API connected',{exact:true}).waitFor();
  await page.getByRole('link',{name:'Microemulsion Studio'}).click();
  assert.equal(await page.getByText('Experiment properties',{exact:true}).count(),0);
  await page.getByLabel('Compound',{exact:true}).fill('TEMPO');
  await page.getByLabel('Oil solvent',{exact:true}).fill('octanol');
  await page.getByLabel('Surfactant',{exact:true}).fill('Tween 80');
  await page.getByText('EXACT_MATCH',{exact:true}).waitFor({timeout:60000});
  await page.getByRole('button',{name:'Evaluate',exact:true}).click();
  await page.getByText('Experiment properties',{exact:true}).waitFor({timeout:120000});
  const species=page.locator('fieldset').filter({has:page.locator('legend').getByText('oxidized',{exact:true})}).last();
  assert.ok(Number(await species.getByLabel('water diffusivity (m2/s)',{exact:true}).inputValue())>0);
  assert.ok(Number(await species.getByLabel('oil diffusivity (m2/s)',{exact:true}).inputValue())>0);
  await page.getByLabel('transfer coefficient (1)',{exact:true}).fill('0.52');
  await page.getByRole('button',{name:'Confirm properties'}).click();
  await page.getByRole('checkbox',{name:'Accept declared assumptions'}).check();
  await page.getByRole('checkbox',{name:'Consent to exploratory execution'}).check();
  const authorization=page.waitForResponse(r=>r.url().endsWith('/v1/generalized/authorize'));
  await page.getByRole('button',{name:'Review with API'}).click();
  const response=await authorization;
  assert.equal(response.ok(),true,await response.text());
  await page.getByText('EXPLORATORY_READY',{exact:true}).waitFor();
  assert.equal(await page.getByRole('button',{name:'Start simulation'}).isEnabled(),true);
  await page.getByRole('button',{name:'Start simulation'}).click();
  await page.getByText('EXECUTED_EXPLORATORY',{exact:true}).waitFor({timeout:320000});
  console.log('TEMPO recognized; aqueous/oil diffusivities autofilled, edited alpha accepted, simulation completed.');
} catch(error) {
  console.error((await page.locator('main').innerText()).slice(0,2500));
  throw error;
} finally {await browser.close();}
