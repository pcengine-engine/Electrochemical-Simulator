from pathlib import Path
from playwright.sync_api import sync_playwright
ARTIFACTS=Path(__file__).resolve().parents[1]/'results'/'browser'
ARTIFACTS.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1440,'height':1000})
    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://127.0.0.1:8501');page.get_by_role('heading',name='PHYSIMESH Electrochemical Simulation',exact=True).wait_for()
    page.get_by_role('button',name='Run scientific CV simulation',exact=True).click()
    page.get_by_role('heading',name='8 · Results',exact=True).wait_for(timeout=60000)
    page.screenshot(path=str(ARTIFACTS/'results.png'),full_page=True)
    with page.expect_download() as dl:
        page.get_by_role('button',name='Download report, configuration, CSV and PNG/SVG figures').click()
    dl.value.save_as(str(ARTIFACTS/'download.zip'))
    assert not errors, errors
    print('Browser simulation, results rendering and ZIP download passed; no page errors.')
    browser.close()
