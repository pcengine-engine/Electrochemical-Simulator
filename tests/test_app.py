from pathlib import Path
import pytest
AppTest = pytest.importorskip("streamlit.testing.v1").AppTest

def test_conventional_end_to_end():
    at=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py'),default_timeout=60).run()
    assert not at.exception
    next(b for b in at.button if b.label=='Run scientific CV simulation').click().run()
    assert not at.exception
    assert 'run' in at.session_state
    assert len(at.session_state['run'][2])>10000
    at.run();assert 'run' in at.session_state

def test_microemulsion_basis_gate():
    at=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py'),default_timeout=60).run()
    next(s for s in at.selectbox if s.label=='Example').select('NMPI 80/5/15')
    next(b for b in at.button if b.label=='Load example').click().run()
    assert not at.exception
    assert next(b for b in at.button if b.label=='Run scientific CV simulation').disabled
    next(s for s in at.selectbox if s.label=='Recipe basis').select('volume_fraction').run()
    next(b for b in at.button if b.label=='Run scientific CV simulation').click().run()
    assert not at.exception
    assert 'run' in at.session_state


def test_coupled_mvp02_and_ne_ui():
    at=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py'),default_timeout=60).run()
    next(s for s in at.selectbox if s.label=='Example').select('NMPI MVP 0.2 coupled')
    next(b for b in at.button if b.label=='Load example').click().run()
    assert not at.exception
    next(s for s in at.selectbox if s.label=='Recipe basis').select('volume_fraction').run()
    next(s for s in at.selectbox if s.label=='Conductivity source').select('Nernst–Einstein estimate').run()
    assert not at.exception
    next(i for i in at.number_input if i.label=='Constant double-layer capacitance (F/m²); 0 disables').set_value(.1).run()
    next(b for b in at.button if b.label=='Run scientific CV simulation').click().run()
    assert not at.exception
    r,c,bundle=at.session_state['run']
    assert 'phase_profiles' in r and len(r['phase_names'])==3
    assert c['electrolyte']['conductivity_model']['mode']=='nernst_einstein'
    assert c['cell']['resistance_mode']=='conductivity'
    assert r['capacitive_current_A'].max()>0
    import zipfile,io,json
    with zipfile.ZipFile(io.BytesIO(bundle)) as z:
        assert 'phase_profiles.csv' in z.namelist()
        assert json.loads(z.read('manifest.json'))['model_version']=='0.2.0'


def test_loading_example_resets_existing_controls():
    at=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py'),default_timeout=60).run()
    next(i for i in at.number_input if i.label=='Temperature (K)').set_value(333.).run()
    next(s for s in at.selectbox if s.label=='Example').select('NMPI MVP 0.2 coupled')
    next(b for b in at.button if b.label=='Load example').click().run()
    assert not at.exception
    assert next(i for i in at.number_input if i.label=='Temperature (K)').value==298.15
    assert next(s for s in at.selectbox if s.label=='Recipe basis').value=='Select basis'


def test_volume_recipe_reload_preserves_explicit_total_redox_concentration():
    from electrochem.model import concentration_molm3, load_config

    root = Path(__file__).resolve().parents[1]
    config = load_config(root / 'examples/nmpi_mvp02.yaml')
    config['electrolyte']['redox_concentration_M_total'] = .003
    config['numerics'].update(grid_points=30, time_step_s=.25)
    app = AppTest.from_file(str(root / 'app.py'), default_timeout=60)
    app.session_state['config'] = config
    app.run()
    next(s for s in app.selectbox if s.label == 'Recipe basis').select('volume_fraction').run()
    assert next(s for s in app.selectbox if s.label == 'Volume recipe redox loading').value == 'Total prepared molarity'
    next(b for b in app.button if b.label == 'Run scientific CV simulation').click().run()
    assert not app.exception
    result, resolved, _ = app.session_state['run']
    assert concentration_molm3(resolved['electrolyte']) == 3.
    area = 3.141592653589793 * (resolved['electrode']['radius_mm'] * 1e-3)**2
    assert abs(result['total_inventory_mol'][0] - 3. * area * resolved['cell']['diffusion_domain_um'] * 1e-6) < 1e-18
