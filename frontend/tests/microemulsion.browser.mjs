import assert from 'node:assert/strict';
import {chromium} from 'playwright-core';

const base=process.env.PHYSIMESH_TEST_URL??'http://127.0.0.1:5183';
const browser=await chromium.launch({executablePath:process.env.PHYSIMESH_BROWSER,headless:true,
  args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']});
const page=await browser.newPage({viewport:{width:1440,height:1000},acceptDownloads:true});
try {
  const errors=[];
  page.on('pageerror',error=>errors.push(error.message));
  await page.goto(base);
  await page.getByText('Local API connected',{exact:true}).waitFor();
  await page.getByRole('link',{name:'Microemulsion Studio'}).click();
  for (const route of ['microemulsion_wo','microemulsion_bicontinuous','microemulsion_ow']) {
    await page.getByLabel('Morphology',{exact:true}).selectOption(route);
    if(!await page.getByRole('button',{name:'Load hypothetical example'}).isVisible())await page.getByText('Advanced configuration',{exact:true}).click();
    await page.getByRole('button',{name:'Load hypothetical example'}).click();
    await page.getByText('Microstructure',{exact:true}).click();
    assert.equal(await page.getByRole('button',{name:'Add bin'}).count(),route==='microemulsion_bicontinuous'?0:1);
    await page.getByRole('button',{name:'Confirm properties'}).click();
    await page.getByRole('checkbox',{name:'Accept declared assumptions'}).check();
    await page.getByRole('checkbox',{name:'Consent to exploratory execution'}).check();
    await page.getByRole('button',{name:'Review with API'}).click();
    await page.getByText('EXPLORATORY_READY',{exact:true}).waitFor();
  }
  const submitted=page.waitForResponse(response=>response.request().method()==='POST'&&response.url().endsWith('/v1/generalized/jobs'));
  await page.getByRole('button',{name:'Start simulation'}).click();
  const submission=await submitted;
  assert.equal(submission.ok(),true,await submission.text());
  await page.getByText('EXECUTED_EXPLORATORY',{exact:true}).waitFor({timeout:320000});
  await page.getByLabel('Plot',{exact:true}).selectOption('profile');
  await page.getByRole('slider').focus();
  await page.keyboard.press('End');
  await page.locator('.scatterlayer .trace path.js-line').first().waitFor();
  await page.getByLabel('Plot',{exact:true}).selectOption('exchange');
  await page.getByLabel('Water → oil transfer (mol/s) versus Time (s)',{exact:true}).waitFor();
  await page.getByLabel('Plot',{exact:true}).selectOption('surface');
  await page.locator('.surface canvas').waitFor();
  await page.getByLabel('Phase',{exact:true}).selectOption('1');
  await page.getByText('Homogenized oil concentration',{exact:false}).waitFor();
  const [file]=await Promise.all([page.waitForEvent('download'),page.getByRole('button',{name:'Report JSON'}).click()]);
  assert.equal(await file.failure(),null);
  assert.deepEqual(errors,[]);
  console.log('Microemulsion Studio reviewed all three routes, started a run, rendered phase and exchange views plus oil 3D, and downloaded a JSON report');
} catch (error) {
  console.error((await page.locator('main').innerText()).slice(0,1600));
  throw error;
} finally {
  await browser.close();
}
