"""Run the local formulation workbench browser acceptance checks."""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
from time import sleep, monotonic

import httpx
from playwright.sync_api import TimeoutError, expect, sync_playwright

from electrochem.presolver.formulation_intelligence.handoff import verify_bundle


def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return str(sock.getsockname()[1])


def up(url, **kwargs):
    for _ in range(120):
        try:
            if httpx.get(url, timeout=1, **kwargs).is_success:
                return
        except httpx.TransportError:
            pass
        sleep(.1)
    raise RuntimeError(f'No successful response from {url}')


def select(panel, page, label, option):
    widget = panel.get_by_test_id('stSelectbox').filter(has_text=label)
    combo = widget.get_by_role('combobox')
    target = page.get_by_role('option', name=option, exact=True)
    expect(combo).to_be_enabled()
    for _ in range(5):
        try:
            if not target.is_visible():
                combo.press('ArrowDown')
            target.click(timeout=1800)
            return
        except TimeoutError:
            page.wait_for_timeout(350)
    print('Visible options:', page.get_by_role('option').all_text_contents(), flush=True)
    print('Select DOM:', widget.evaluate('(element) => element.innerHTML.slice(0, 2000)'), flush=True)
    raise AssertionError(f'Could not select {option}')


def download(panel, page):
    expect(page.get_by_role('img', name='Running...', exact=True)).to_have_count(0)
    with page.expect_download() as info:
        panel.get_by_role('button', name='Download formulation evidence').click()
    return verify_bundle(json.loads(info.value.path().read_text()))


def check(panel, name):
    checkbox = panel.get_by_role('checkbox', name=name, exact=True)
    expect(checkbox).to_have_count(1)
    expect(checkbox).to_be_enabled()
    if not checkbox.is_checked():
        label = panel.get_by_text(name, exact=True)
        expect(label).to_have_count(1)
        label.click()
    expect(checkbox).to_be_checked()


expect.set_options(timeout=25000)
started = monotonic()
parser = ArgumentParser(description=__doc__)
parser.add_argument('output', type=Path, help='Directory for browser screenshots and server log')
parser.add_argument('--channel', default='chrome', help='Playwright Chromium channel')
args = parser.parse_args()
result = args.output.resolve()
result.mkdir(parents=True, exist_ok=True)
repo = Path(__file__).resolve().parents[1]
api, ui = port(), port()
token = secrets.token_urlsafe(36)
environment = {**os.environ, 'PHYSIMESH_API_TOKEN': token, 'PHYSIMESH_API_PORT': api,
               'PHYSIMESH_JOB_DB': str(result / 'browser-jobs.sqlite3'),
               'STREAMLIT_BROWSER_GATHER_USAGE_STATS': 'false'}
servers = []
with (result / 'browser-server.log').open('w') as log:
    try:
        servers.append(subprocess.Popen([sys.executable, '-m', 'uvicorn', 'electrochem.api.secure_app:factory',
                     '--factory', '--host', '127.0.0.1', '--port', api], cwd=repo, env=environment, stdout=log, stderr=log))
        up(f'http://127.0.0.1:{api}/openapi.json', headers={'Authorization': f'Bearer {token}'})
        servers.append(subprocess.Popen([sys.executable, '-m', 'streamlit', 'run', 'app_stage7f.py',
                        '--server.address', '127.0.0.1', '--server.port', ui, '--server.headless', 'true'],
                        cwd=repo, env=environment, stdout=log, stderr=log))
        url = f'http://127.0.0.1:{ui}'
        up(url + '/_stcore/health')
        with sync_playwright() as engine:
            browser = engine.chromium.launch(channel=args.channel, headless=True)
            page = browser.new_page(viewport={'width': 1440, 'height': 1050}, accept_downloads=True)
            page.set_default_timeout(25000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(url)
            page.get_by_text('Chemical formulation presolver', exact=True).click()
            panel = page.get_by_test_id('stExpander').filter(has_text='Chemical formulation presolver')
            expect(panel.get_by_text('Decision · UNRESOLVED', exact=True)).to_be_visible()
            expect(panel.get_by_role('button', name='Freeze formulation')).to_have_count(0)
            historical = download(panel, page)
            assert historical['report']['candidates'][0]['status'] == 'UNRESOLVED'
            page.locator('[data-testid=stMain]').evaluate('(el) => { el.scrollTop = 0 }')
            page.screenshot(path=result / 'historical-desktop.png')
            print('Historical recipe stayed unresolved and downloaded bundle replayed', flush=True)

            panel.get_by_text('New formulation', exact=True).click()
            panel.get_by_label('Experiment objective', exact=True).fill('Browser draft')
            panel.get_by_label('Compound 1', exact=True).fill('C3H8O')
            panel.get_by_label('Compound 1', exact=True).press('Tab')
            select(panel, page, 'Registry identity', '1-Propanol · C3H8O')
            expect(panel.get_by_text('Suggested roles · solvent, cosolvent', exact=True)).to_be_visible()
            select(panel, page, 'Experimental role', 'solvent')
            check(panel, 'Confirm identity and role')
            page.wait_for_timeout(600)
            expect(panel.get_by_text('Decision · UNRESOLVED', exact=True)).to_be_visible()
            draft = download(panel, page)
            ingredient = draft['report']['candidates'][0]['constituents'][0]
            assert ingredient['input']['chemical_id'] == 'cas:71-23-8' and ingredient['confirmation'] == 'user_confirmed', ingredient
            print('Ambiguous formula resolved through explicit identity and role selection', flush=True)

            check(panel, 'Show registry alternatives')
            expect(panel.get_by_text('These identities are available for comparison.', exact=False)).to_be_visible()
            check(panel, 'Record bulk phase and electrode contact evidence')
            expect(panel.get_by_role('textbox', name='Phase source locator', exact=True)).to_be_visible()
            check(panel, 'Describe a single redox pair')
            expect(panel.get_by_text('Complete the potential program, both species', exact=False)).to_be_visible()
            check(panel, 'Screen uniform-path resistance')
            for label, value in (('Conductivity (S/m)', '2'), ('Path length (mm)', '2'),
                                 ('Electrode area (cm²)', '1'), ('Geometry factor', '1')):
                field = panel.get_by_role('spinbutton', name=label, exact=True)
                field.fill(value)
                field.press('Tab')
            check(panel, 'Uniform current path is applicable')
            expect(panel.get_by_text('Calculated resistance · 10 Ω', exact=True)).to_be_visible()
            print('Guided phase and reaction inputs opened and the resistance screen returned 10 Ω', flush=True)

            panel.get_by_text('Upload request or evidence bundle', exact=True).click()
            bundle_path = repo / 'examples/formulation_intelligence/synthetic.json'
            panel.locator('input[type=file]').first.set_input_files(bundle_path)
            expect(panel.get_by_text('Evidence bundle replay verified.', exact=False)).to_be_visible()
            assert 'selection' not in download(panel, page)
            print('Upload verified the frozen source bundle and requested fresh consent', flush=True)

            panel.get_by_text('Synthetic reference', exact=True).click()
            expect(panel.get_by_text('Decision · READY_FOR_REVIEW', exact=True)).to_be_visible()
            freeze = panel.get_by_role('button', name='Freeze formulation')
            expect(freeze).to_be_disabled()
            check(panel, 'Confirm this formulation for exploratory review')
            expect(freeze).to_be_enabled()
            freeze.click()
            expect(panel.get_by_text('both consents required', exact=True)).to_be_visible()
            refused = download(panel, page)
            assert refused['handoff']['status'] == 'BLOCKED'
            check(panel, 'Accept the declared hypothetical inputs')
            expect(panel.get_by_text('both consents required', exact=True)).to_have_count(0)
            freeze.click()
            expect(panel.get_by_text('The closed synthetic reference is ready for solver review.')).to_be_visible()
            accepted = download(panel, page)
            assert accepted['handoff']['status'] == 'EXPLORATORY_READY'
            panel.get_by_role('button', name='Open in solver review').click()
            expect(page.get_by_role('textbox', name='Scientific request')).to_have_value(accepted['handoff']['raw'])
            page.get_by_role('button', name='Interpret and review').click()
            expect(page.get_by_role('heading', name='Scientific input review')).to_be_visible()
            expect(page.get_by_role('button', name='Submit scientific job')).to_be_disabled()
            assert not errors, errors
            print('Synthetic handoff replayed and reached authenticated review with job consent pending', flush=True)

            mobile = browser.new_page(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
            mobile.goto(url)
            mobile.get_by_text('Chemical formulation presolver', exact=True).tap()
            decision = mobile.get_by_text('Decision · UNRESOLVED', exact=True)
            expect(decision).to_be_visible()
            decision.scroll_into_view_if_needed()
            expect(decision).to_be_in_viewport()
            assert mobile.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
            mobile.screenshot(path=result / 'historical-mobile.png')
            print('Mobile historical review displayed without page overflow', flush=True)
            print(f'Browser verification passed in {monotonic() - started:.2f}s', flush=True)
            browser.close()
    finally:
        for server in reversed(servers):
            server.terminate()
            server.wait(timeout=10)
