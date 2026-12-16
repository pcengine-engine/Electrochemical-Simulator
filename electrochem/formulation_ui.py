"""Streamlit intake panel; never populates the executable request editor."""
from electrochem.formulation_intake import review

def panel(st):
    with st.expander('Chemical formulation builder — intake only'):
        st.caption('Feed composition is not phase morphology. This panel cannot authorize a simulation.')
        def q(v,u,b='not_applicable'): return dict(value=v,units=u,basis=b)
        n=st.number_input('Number of feed components',1,20,3,key='fi_n')
        m=st.number_input('Number of reaction species',2,20,2,key='fi_m')
        with st.form('formulation_intake'):
            basis=st.selectbox('Feed fraction basis',['mass_fraction','volume_fraction','mole_fraction'])
            components=[]
            for i in range(n):
                name=st.text_input(f'Component {i+1} name',key=f'fi_name{i}')
                identity=st.text_input(f'Component {i+1} chemical identifier (optional)',key=f'fi_id{i}')
                amount=st.number_input(f'Component {i+1} feed percentage',0.,100.,key=f'fi_amt{i}')
                components.append(dict(name=name,chemical_id=identity or None,amount=q(amount,'%',basis)))
            temperature=st.number_input('Temperature (K)',value=298.15)
            prep=st.text_area('Preparation and equilibration details')
            loading=st.text_input('Redox loading (optional numeric value)')
            unit=st.selectbox('Loading unit',['M','mM','mol/m3','mol/kg'])
            lb=st.selectbox('Loading basis',['mixture_volume','oil_volume','environment_volume','mixture_mass'])
            electrode=st.text_input('Working electrode material')
            geometry=st.text_input('Electrode geometry')
            reference=st.text_input('Reference electrode')
            start=st.number_input('Start potential (V)',value=0.)
            vertex=st.number_input('Reversal potential (V)',value=0.)
            end=st.number_input('End potential (V)',value=0.)
            scan=st.number_input('Scan rate (V/s)',value=0.)
            cycles=st.number_input('Cycles',1,100,1)
            terms=[]
            for i in range(m):
                species=st.text_input(f'Reaction species {i+1} identifier',key=f'fi_sp{i}')
                coeff=st.number_input(f'Signed stoichiometric coefficient {i+1}',value=0,key=f'fi_coef{i}')
                terms.append(dict(species_id=species,coefficient=coeff))
            electrons=st.number_input('Electrons transferred',1,100,1)
            submitted=st.form_submit_button('Review formulation draft')
        if submitted:
            st.session_state.pop('formulation_draft',None)
            try:
                if any(not t['species_id'].strip() for t in terms): raise ValueError('Species identifiers required')
                draft=review(dict(components=components,temperature=q(temperature,'K'),preparation=prep or None,redox_loading=q(float(loading),unit,lb) if loading.strip() else None),dict(electrode_material=electrode,geometry=geometry,reference_electrode=reference,start=q(start,'V'),vertex=q(vertex,'V'),end=q(end,'V'),scan_rate=q(scan,'V/s'),cycles=cycles),dict(terms=terms,electrons=electrons,reference_electrode=reference),[])
                st.session_state.formulation_draft=draft
            except (ValueError,TypeError) as exc: st.error(str(exc))
        if 'formulation_draft' in st.session_state:
            import json
            draft=st.session_state.formulation_draft
            st.info('Last reviewed draft only; not an executable request.')
            for question in draft['questions']: st.info(question)
            st.json(draft)
            st.download_button('Download intake draft',json.dumps(draft,indent=2),file_name='formulation-intake.json',mime='application/json')
            from electrochem.formulation_evidence import assess
            st.subheader('Physical property evidence — review only')
            from electrochem.property_editor_ui import panel as property_panel
            property_panel(st,draft)
            st.caption('Enter typed evidence records. A context fingerprint binds a declaration, not its scientific validity.')
            st.code(assess(draft,[])['context_sha256'])
            st.caption('Use this fingerprint in source.conditions.formulation_context_sha256. Screening assumptions are user declarations, not inferred phase evidence.')
            evidence_text=st.text_area('Property records (JSON array)',value='[]',key='fi_evidence')
            from electrochem.orchestration.property_models import REGISTRY
            model=st.selectbox('Conditional screening model',list(REGISTRY),key='fi_model')
            st.caption('Required dependencies: '+', '.join(REGISTRY[model].dependencies))
            screening_text=st.text_area('Optional typed screening request (JSON)',key='fi_screening')
            if st.button('Review property evidence',key='fi_review_evidence'):
                try:
                    report=assess(draft,json.loads(evidence_text),json.loads(screening_text) if screening_text.strip() else None,model=model)
                    st.json(report)
                    st.download_button('Download evidence review',json.dumps(report,indent=2),file_name='formulation-evidence.json',mime='application/json')
                except (ValueError,TypeError,KeyError) as exc: st.error(str(exc))
