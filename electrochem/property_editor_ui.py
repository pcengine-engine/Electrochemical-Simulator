"""Guided property declaration panel for the last reviewed draft."""
from .domain.schemas import UNITS, Basis
from .formulation_evidence import assess
from .property_editor import record, append
import json

def panel(st,draft):
    context=assess(draft,[])['context_sha256']
    key='property_records_'+context
    records=st.session_state.get(key,[])
    st.caption('Declarations for the last reviewed formulation only. Review a changed formulation before adding evidence. Applicability remains unknown.')
    with st.form('property_editor_'+context):
        name=st.text_input('Parameter name')
        identity=st.text_input('Chemical identifier (optional)')
        evidence=st.selectbox('Evidence class',['unresolved','measured','literature','calculated','estimated','assumed'])
        value=st.text_input('Value (blank if unresolved)')
        units=st.selectbox('Units',list(UNITS))
        basis=st.selectbox('Quantity basis',[b.value for b in Basis])
        source=st.text_input('Source identifier')
        locator=st.text_input('Source locator / citation')
        method=st.text_input('Measurement or calculation method')
        version=st.text_input('Source version')
        phase=st.text_input('Declared transport environment')
        lower=st.text_input('Uncertainty lower bound (optional)')
        upper=st.text_input('Uncertainty upper bound (optional)')
        bind=st.checkbox('Bind my declaration to this reviewed context (not proof of applicability)')
        submit=st.form_submit_button('Add property declaration')
    if submit:
        try:
            number=lambda s: float(s) if s.strip() else None
            new=record(draft,name=name,evidence=evidence,chemical_id=identity,value=number(value),units=units,basis=basis,source_id=source,locator=locator,method=method,version=version,phase=phase,bind=bind,lower=number(lower),upper=number(upper))
            records=append(draft,records,new); st.session_state[key]=records
        except (ValueError,TypeError) as exc: st.error(str(exc))
    if records and st.button('Clear declarations for this context',key='clear_'+context):
        records=[]; st.session_state[key]=records
    report=assess(draft,records)
    for question in report['questions']: st.info(question)
    st.dataframe([dict(name=r['record']['name'],evidence=r['record']['evidence'],value=r['normalized_value'],units=r['normalized_units'],context_bound=r['context_bound'],applicability=r['record']['applicability']) for r in report['properties']])
    st.download_button('Download guided evidence review',json.dumps(report,indent=2),file_name='guided-evidence.json',mime='application/json',key='download_'+context)
