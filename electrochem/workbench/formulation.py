"""Offline formulation panel with an explicit link to the existing job review."""

import json

from electrochem.domain.schemas import Basis, Experiment, PhaseAssessment, Quantity, Reaction, Source, SpeciesTerm
from electrochem.presolver.formulation_intelligence.contracts import (
    EvidenceRecord, FormulationCandidate, FormulationRequest, Ingredient, PropertyScreen,
)
from electrochem.presolver.formulation_intelligence.evidence import screen_property
from electrochem.presolver.formulation_intelligence.examples import historical_request, synthetic_request
from electrochem.presolver.formulation_intelligence.handoff import (
    compile_solver_request, confirm, replay_bundle, review, verify_bundle,
)
from electrochem.presolver.formulation_intelligence.migration import from_legacy_intake
from electrochem.presolver.formulation_intelligence.registry import IDENTITIES, ROLES, recognize
from electrochem.presolver.chemical_lookup import identify
from electrochem.presolver.qualification import digest


def _quantity(value, units, basis=Basis.NONE):
    return Quantity(value=value, units=units, basis=basis)


def _source(st, label, key):
    fields = {field: st.text_input(f'{label} {caption}', key=f'{key}_{field}') for field, caption in (
        ('source_id', 'source ID'), ('locator', 'source locator'), ('method', 'method'), ('version', 'source version'),
    )}
    return Source(**fields) if all(value.strip() for value in fields.values()) else None


def _ingredient(st, index, candidate_key):
    prefix = f'{candidate_key}_ingredient_{index}'
    query = st.text_input(f'Compound {index + 1}', key=f'{prefix}_query')
    if not query.strip():
        return None
    match = recognize(query)
    ids = [entry.canonical_id for entry in match['candidates']]
    if not ids:
        st.caption('No exact registry entry. Add a source before resolving this compound.')
    selected = st.selectbox('Registry identity', ids, index=None, key=f'{prefix}_{query}_identity',
                            format_func=lambda key: f'{IDENTITIES[key].name} · {IDENTITIES[key].formula}',
                            disabled=not ids)
    role = st.selectbox('Experimental role', ROLES, index=len(ROLES) - 1, key=f'{prefix}_role')
    extra_roles = st.multiselect('Additional roles', [choice for choice in ROLES if choice not in (role, 'unknown')],
                                 disabled=role == 'unknown', key=f'{prefix}_{role}_extras')
    if selected:
        identity = IDENTITIES[selected]
        st.caption('Suggested roles · ' + ', '.join(identity.roles))
        if identity.locator.startswith('https://'):
            st.link_button('View identity source', identity.locator)
    value = st.number_input('Amount', min_value=0., value=None, format='%.8g', key=f'{prefix}_amount')
    basis = st.selectbox('Amount basis', [Basis.UNKNOWN, Basis.MASS, Basis.VOLUME, Basis.MOLE, Basis.MIXTURE, Basis.OIL],
                         key=f'{prefix}_basis')
    units = 'mM' if basis in (Basis.MIXTURE, Basis.OIL) else '%'
    st.caption(f'Amount unit · {units}')
    confirmed = st.checkbox('Confirm identity and role', disabled=not selected or role == 'unknown',
                            key=f'{prefix}:{query}:{selected}:{role}:{sorted(extra_roles)}:confirm')
    return Ingredient(query=query, chemical_id=selected, role=role, additional_roles=extra_roles, confirmed=confirmed,
                      amount=_quantity(value, units, basis) if value is not None else None)


def _draft_candidate(st, candidate_id):
    key = f'formula_{candidate_id}'
    temperature = st.number_input('Temperature (K)', min_value=0., value=None, key=f'{key}_temperature')
    preparation = st.text_input('Preparation', key=f'{key}_preparation')
    count = st.number_input('Constituents', min_value=1, max_value=20, step=1, value=1, key=f'{key}_count')
    ingredients = [item for index in range(count) if (item := _ingredient(st, index, key))]
    loading = st.number_input('Electroactive loading (mM)', min_value=0., value=None, key=f'{key}_loading')
    loading_basis = st.selectbox('Loading basis', [Basis.UNKNOWN, Basis.MIXTURE, Basis.ENVIRONMENT, Basis.OIL],
                                 key=f'{key}_loading_basis')
    phase = None
    domain = 'unknown'
    if st.checkbox('Record bulk phase and electrode contact evidence', key=f'{key}_phase'):
        source = _source(st, 'Phase', f'{key}_phase_source')
        single_bulk = st.checkbox('Single liquid phase observed at the working electrode', key=f'{key}_bulk')
        if single_bulk and source:
            domain = 'homogeneous_liquid'
            phase = PhaseAssessment(macroscopic_phase_count=1, observed_phase_fractions={'bulk': 1.},
                                    transport_environment_fractions={'bulk': 1.}, electrode_environment='bulk', source=source)
    if len(ingredients) != count:
        return None
    fractions = [item.amount for item in ingredients if item.amount and item.amount.si_units == '1']
    if len(fractions) == count and len({item.basis for item in fractions}) == 1:
        st.caption(f'Entered composition total · {100 * sum(item.si_value for item in fractions):.6g}%')
    return FormulationCandidate(candidate_id=candidate_id, ingredients=ingredients,
                                temperature=_quantity(temperature, 'K') if temperature is not None else None,
                                preparation=preparation or None, phase=phase, domain=domain,
                                redox_loading=_quantity(loading, 'mM', loading_basis) if loading is not None else None)


def _draft_reaction(st, experiment):
    if not st.checkbox('Describe a single redox pair', key='formula_reaction'):
        return None
    ids = [entry.canonical_id for entry in IDENTITIES.values() if 'electroactive species' in entry.roles
           and not entry.canonical_id.startswith('synthetic')]
    terms = []
    for label, coefficient in (('Oxidized species', -1), ('Reduced species', 1)):
        identity = st.selectbox(label, ids, index=None, format_func=lambda key: IDENTITIES[key].name,
                                key=f'formula_reaction_species_{coefficient}')
        if identity:
            entry = IDENTITIES[identity]
            terms.append(SpeciesTerm(species_id=identity, coefficient=coefficient, charge=entry.charge,
                                     atoms=dict(entry.atoms)))
    electrons = st.number_input('Electrons transferred', min_value=1, step=1, value=1, key='formula_electrons')
    source = _source(st, 'Reaction', 'formula_reaction_source')
    if not experiment or len(terms) != 2 or not source:
        st.caption('Complete the potential program, both species and the reaction source to review this pair.')
        return None
    fingerprint = digest([source.to_dict(), experiment.reference_electrode, electrons, [term.to_dict() for term in terms]])
    confirmed = st.checkbox('Confirm the sourced pair and concentration formal-potential convention',
                            key=f'formula_reaction_confirm_{fingerprint}')
    return Reaction(reaction_id=source.source_id, terms=terms, electrons=electrons, confirmed=confirmed,
                    reference_electrode=experiment.reference_electrode, standard_state='concentration',
                    activity_convention='concentration_formal', phase_applicability='bulk', source=source)


def _draft(st):
    objective = st.text_input('Experiment objective', key='formula_objective')
    count = st.number_input('Candidates to compare', min_value=1, max_value=8, step=1, value=1, key='formula_candidates')
    candidates = []
    for index in range(count):
        with st.container():
            if count > 1:
                st.subheader(f'Candidate {index + 1}')
            candidate = _draft_candidate(st, f'draft-{index + 1}')
            if candidate is not None:
                candidates.append(candidate)
    experiment = None
    if st.checkbox('Describe the potential program', key='formula_program'):
        material = st.text_input('Working electrode material', key='formula_material')
        reference = st.text_input('Reference electrode', key='formula_reference')
        geometry = st.selectbox('Electrode geometry', ['planar_disk', 'planar_rectangle'], key='formula_geometry')
        start = st.number_input('Initial potential (V)', value=None, key='formula_start')
        vertex = st.number_input('Reversal potential (V)', value=None, key='formula_vertex')
        end = st.number_input('Final potential (V)', value=None, key='formula_end')
        rate = st.number_input('Scan rate (V/s)', min_value=0., value=None, format='%.8g', key='formula_rate')
        if all(value is not None for value in (start, vertex, end, rate)) and material.strip() and reference.strip():
            experiment = Experiment(electrode_material=material, geometry=geometry, reference_electrode=reference,
                                    start=_quantity(start, 'V'), vertex=_quantity(vertex, 'V'), end=_quantity(end, 'V'),
                                    scan_rate=_quantity(rate, 'V/s'), cycles=1)
    if not objective.strip() or not candidates:
        return None
    if len(candidates) < count:
        st.caption('Complete constituent entry to include each additional candidate in the comparison.')
    return FormulationRequest(objective=objective, experiment=experiment, reaction=_draft_reaction(st, experiment),
                              candidates=candidates)


def _candidate_details(st, report):
    candidates = report['candidates']
    row = candidates[0]
    if len(candidates) > 1:
        st.dataframe([{'Candidate': item['candidate_id'], 'Decision': item['status'], 'Score': item['score']}
                      for item in candidates], hide_index=True)
        selected = st.selectbox('Candidate to inspect', [item['candidate_id'] for item in candidates], key='formula_inspect')
        row = next(item for item in candidates if item['candidate_id'] == selected)
    st.write('Decision · ' + row['status'])
    st.dataframe([
        {'Constituent': item['input']['query'], 'Identity': item['status'],
         'Registry matches': ', '.join(match['name'] for match in item['matches']),
         'Suggested roles': ', '.join(dict.fromkeys(role for match in item['matches'] for role in match['roles'])),
         'Roles': ', '.join([item['input']['role'], *item['input']['additional_roles']]),
         'Confirmation': item['confirmation'],
         'Amount': (item['input']['amount'] or {}).get('value'),
         'Unit': (item['input']['amount'] or {}).get('units'), 'Basis': (item['input']['amount'] or {}).get('basis')}
        for item in row['constituents']
    ], hide_index=True)
    findings = (*row['reasons'], *row['missing'])
    if findings:
        st.markdown('\n'.join(f'- {reason}' for reason in findings))
    if row['unresolved_properties']:
        st.write('Unresolved properties · ' + ', '.join(row['unresolved_properties']))
    if row['conflicts']:
        st.error('Conflicting evidence · ' + ', '.join(row['conflicts']))
    if row['ranking_vector']:
        st.dataframe([{'Property': item['name'], 'Value': item['value'], 'Units': item['units'],
                       'Weight': item['weight'], 'Score': item['normalized_score']} for item in row['ranking_vector']],
                     hide_index=True)
    if row['evidence']:
        table = []
        for item in row['evidence']:
            prop = item['property']
            quantity, source, interval = prop['quantity'] or {}, prop['source'], prop['uncertainty']
            locator = source['locator']
            table.append({'Property': prop['name'], 'Evidence': prop['evidence'], 'Applicability': prop['applicability'],
                          'Value': str(quantity.get('value', prop['categorical_value'])), 'Units': quantity.get('units'),
                          'Basis': quantity.get('basis'), 'Decision': item['decision'],
                          'Uncertainty': f"{interval['lower']:g} to {interval['upper']:g}" if interval['kind'] == 'interval' else 'Unknown',
                          'Method': source['method'], 'Source': locator,
                          'Source link': locator if locator.startswith(('https://', 'http://')) else None,
                          'Limitations': ' · '.join((*prop['limitations'], *item['contradictory_conditions']))})
        st.dataframe(table, hide_index=True, column_config={'Source link': st.column_config.LinkColumn('Source link')})
    if row['property_screens']:
        st.dataframe([{'Target': item['target'], 'Method': item['method'], 'Status': item['status'],
                       'Value': str((item.get('record', {}).get('quantity') or {}).get('value', item.get('value', ''))),
                       'Units': (item.get('record', {}).get('quantity') or {}).get('units', item.get('units')),
                       'Limitations': item.get('reason', 'Proxy estimate with unknown model uncertainty')}
                      for item in row['property_screens']], hide_index=True)
    reaction = report['request']['reaction']
    if reaction:
        st.write(f"Reaction · {reaction['reaction_id'] or 'unconfirmed'} · {reaction['electrons']} e⁻")
        st.caption(f"Reference · {reaction['reference_electrode']}")
        st.table([{'Species': term['species_id'], 'Coefficient': term['coefficient'], 'Charge': term['charge']}
                  for term in reaction['terms']])
    if st.checkbox('Show registry alternatives', key='formula_alternatives'):
        st.caption('These identities are available for comparison. Each formulation needs its own compatibility evidence.')
        st.table([{'Role': role, 'Identities': ', '.join(IDENTITIES[identity].name for identity in identities)}
                  for role, identities in report['identity_options'].items()])
    return row


def _handoff(st, report, row):
    if row['status'] != 'READY_FOR_REVIEW':
        return None
    key = report['manifest_sha256'] + row['candidate_id']
    consent = st.checkbox('Confirm this formulation for exploratory review', key=f'formula_consent_{key}')
    assumptions = st.checkbox('Accept the declared hypothetical inputs', key=f'formula_assumptions_{key}')
    if st.button('Freeze formulation', disabled=not consent, key=f'formula_freeze_{key}'):
        st.session_state.formulation_selection = confirm(report, row['candidate_id'],
                                                         expected_sha256=report['manifest_sha256'],
                                                         consent=consent, assumed_consent=assumptions)
        st.session_state.formulation_selection_key = (key, assumptions)
    if not consent or st.session_state.get('formulation_selection_key') != (key, assumptions):
        return None
    selection = st.session_state.formulation_selection
    handoff = compile_solver_request(selection, expected_sha256=selection.sha256)
    if handoff['status'] == 'EXPLORATORY_READY':
        st.success('The closed synthetic reference is ready for solver review.')
        if st.button('Open in solver review', key=f'formula_open_{key}'):
            st.session_state.raw = handoff['raw']
            st.session_state.fmt = 'json'
            st.session_state.pop('review', None)
    else:
        st.info(handoff['reason'])
    return selection


def panel(st):
    with st.expander('Chemical formulation presolver'):
        with st.container():
            query = st.text_input('Find compound identity (name, CAS, CID, or formula:/smiles: prefix)', key='formula_lookup_query')
            if st.button('Recognize compound', disabled=not query.strip(), key='formula_lookup_button'):
                try:
                    st.session_state['formula_lookup_result'] = identify(query)
                except ValueError as error:
                    st.error(str(error))
            result = st.session_state.get('formula_lookup_result')
            if result and result['raw'] == query.strip():
                st.write(result['status'], result['source'])
                st.json(result)
        input_mode = st.radio('Formulation input',
                              ['Historical NMPI', 'New formulation', 'Upload request or evidence bundle', 'Synthetic reference'],
                              key='formula_mode')
        try:
            if input_mode == 'New formulation':
                request = _draft(st)
            elif input_mode == 'Upload request or evidence bundle':
                upload = st.file_uploader('Formulation JSON', type=['json'], key='formula_upload')
                raw = json.loads(upload.getvalue()) if upload else None
                if raw is None:
                    request = None
                elif raw.get('status') == 'INTAKE_ONLY':
                    request = from_legacy_intake(raw)
                elif 'bundle_sha256' in raw:
                    raw = verify_bundle(raw)
                    request = FormulationRequest.from_dict(raw['report']['request'])
                    st.caption('Evidence bundle replay verified. Confirm the formulation here to open a fresh solver review.')
                else:
                    request = FormulationRequest.from_dict(raw)
            else:
                request = historical_request() if input_mode == 'Historical NMPI' else synthetic_request()
            if request is not None:
                if input_mode in ('New formulation', 'Upload request or evidence bundle'):
                    if st.checkbox('Attach property evidence or screens', key='formula_attach'):
                        st.caption('Upload a JSON array of records for the selected candidate. The review records the required context digest.')
                        target = st.selectbox('Evidence candidate', [item.candidate_id for item in request.candidates],
                                              key='formula_evidence_candidate')
                        candidate = next(item for item in request.candidates if item.candidate_id == target)
                        evidence = st.file_uploader('Property evidence records', type=['json'], key='formula_evidence_upload')
                        screens = st.file_uploader('Property screen requests', type=['json'], key='formula_screens_upload')
                        if evidence:
                            candidate.evidence.extend(EvidenceRecord.from_dict(item) for item in json.loads(evidence.getvalue()))
                        if screens:
                            candidate.screens.extend(PropertyScreen.from_dict(item) for item in json.loads(screens.getvalue()))
                report = review(request)
                st.write(request.objective)
                for observation in request.observations:
                    st.caption(observation)
                row = _candidate_details(st, report)
                if input_mode in ('New formulation', 'Upload request or evidence bundle') and st.checkbox(
                    'Show evidence context digest', key='formula_context_display',
                ):
                    st.code(row['context_sha256'])
                selection = _handoff(st, report, row)
                bundle_json = json.dumps(replay_bundle(report, selection), indent=2)

                @st.fragment
                def download():
                    st.download_button('Download formulation evidence', bundle_json, 'formulation-evidence.json',
                                       'application/json', key='formula_download')

                download()
        except (ValueError, KeyError, TypeError, ArithmeticError, AttributeError) as exc:
            st.error(str(exc))

        if st.checkbox('Screen uniform-path resistance', key='formula_resistance'):
            conductivity = st.number_input('Conductivity (S/m)', min_value=0., value=None, key='formula_screen_k')
            length = st.number_input('Path length (mm)', min_value=0., value=None, key='formula_screen_l')
            area = st.number_input('Electrode area (cm²)', min_value=0., value=None, key='formula_screen_a')
            factor = st.number_input('Geometry factor', min_value=0., value=None, key='formula_screen_g')
            declared = st.checkbox('Uniform current path is applicable', key='formula_screen_path')
            if declared and all(value is not None for value in (conductivity, length, area, factor)):
                result = screen_property('resistance', 'uniform_path', {
                    'conductivity': _quantity(conductivity, 'S/m').to_dict(), 'length': _quantity(length, 'mm').to_dict(),
                    'area': _quantity(area, 'cm2').to_dict(), 'geometry_factor': _quantity(factor, '1').to_dict(),
                    'uniform_current_path': True,
                })
                if result['status'] == 'SCREENING_ONLY':
                    st.write(f"Calculated resistance · {result['value']:.6g} Ω")
                    st.caption('Uniform-path estimate. Model uncertainty is unresolved.')
                else:
                    st.error(result['reason'])
