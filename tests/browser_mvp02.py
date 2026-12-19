"""Real-browser MVP 0.2 smoke test; start local server on port 8502 first.
Uses separately installed Playwright and system Chromium (not runtime requirements).
"""
import json,zipfile
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'results/mvp02/browser';OUT.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda err:errors.append(str(err)))
    page.goto('http://127.0.0.1:8502')
    page.get_by_role('heading',name='PHYSIMESH Electrochemical Simulation',exact=True).wait_for()
    page.get_by_label('Example',exact=True).click();page.get_by_role('option',name='NMPI MVP 0.2 coupled',exact=True).click()
    page.get_by_role('button',name='Load example',exact=True).click()
    page.get_by_label('Recipe basis',exact=True).click();page.get_by_role('option',name='volume_fraction',exact=True).click()
    page.get_by_role('button',name='Run scientific CV simulation',exact=True).click()
    page.get_by_role('heading',name='8 · Results',exact=True).wait_for(timeout=60000)
    page.get_by_role('heading',name='8 · Results',exact=True).evaluate("el=>el.scrollIntoView({block:'start'})");page.screenshot(path=str(OUT/'desktop-results.png'))
    with page.expect_download() as download:
        page.get_by_role('button',name='Download report, configuration, CSV and PNG/SVG figures').click()
    download.value.save_as(str(OUT/'download.zip'))
    with zipfile.ZipFile(OUT/'download.zip') as z:
        assert 'phase_profiles.csv' in z.namelist()
        assert json.loads(z.read('manifest.json'))['model_version']=='0.2.0'
        assert json.loads(z.read('config.json'))['transport']['mode']=='phase_resolved'
        (OUT/'reload-config.json').write_bytes(z.read('config.json'))
    # Reload configuration through actual browser upload and rerun.
    page.get_by_label('Reload exported configuration JSON',exact=True).locator('input[type=file]').set_input_files(str(OUT/'reload-config.json'))
    page.get_by_role('button',name='Load configuration',exact=True).click()
    page.get_by_role('heading',name='8 · Results',exact=True).wait_for(state='hidden',timeout=30000)
    control=page.get_by_label('Recipe basis',exact=True)
    control.press('ArrowDown')
    page.get_by_role('option',name='volume_fraction',exact=True).click()
    page.get_by_role('button',name='Run scientific CV simulation',exact=True).click()
    page.get_by_role('heading',name='8 · Results',exact=True).wait_for(timeout=60000)
    # iPad-sized layout is a browser viewport check, not native iPadOS testing.
    page.set_viewport_size({'width':1024,'height':1366})
    page.get_by_role('heading',name='8 · Results',exact=True).evaluate("el=>el.scrollIntoView({block:'start'})");page.screenshot(path=str(OUT/'ipad-sized-results.png'))
    assert not errors,errors
    (OUT/'check.json').write_text(json.dumps({'browser':'system Chromium / Playwright','simulation':True,'report_download':True,'phase_export':True,'configuration_reload':True,'desktop_viewport':[1440,1000],'ipad_sized_viewport':[1024,1366],'native_iPadOS_tested':False,'page_errors':errors},indent=2))
    print('MVP 0.2 browser: coupled simulation, download, config reload and iPad-sized layout passed.')
    browser.close()
