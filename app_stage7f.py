"""Opt-in Stage 7F workbench; launch only on loopback."""
import os, io
import pandas as pd
import streamlit as st
import httpx
from electrochem.frontend_client import Backend
from electrochem.guided_input import fields, edit, review_key, eligible, evidence_rows

beta = os.environ.get('PHYSIMESH_BETA_WORKBENCH') == '1'

st.set_page_config(page_title='PHYSIMESH | Scientific workbench',layout='wide')
st.title('PHYSIMESH · Electrochemical workbench')
from electrochem.workbench.formulation import panel as formulation_panel
formulation_panel(st)
st.warning('Exploratory only • NOT_VALIDATED • Predictive authorization: False')
if beta:
    mode = st.radio('Workbench', ['Reference qualification', 'Generalized electrolyte'], horizontal=True)
    if mode == 'Generalized electrolyte':
        from electrochem.generalized.workbench import panel as generalized_panel
        generalized_panel(st)
        st.stop()
if beta:
    from electrochem.beta.workbench import project_panel, uncertainty_panel, result_panels
    st.caption('Electrochemical Beta 0.1 · Internal release candidate')
st.caption('Scientific decisions and numerical calculations are performed by the authenticated backend.')
try:
    with Backend(os.environ.get('PHYSIMESH_API_TOKEN',''),int(os.environ.get('PHYSIMESH_API_PORT','8000'))) as api:
        st.caption(api.status()['scope'])
        if beta:
            with st.expander('Model and applicability'):
                scope = api.request('GET', '/v1/beta/contract').json()
                st.write(scope['model'], scope['execution_scope'])
                st.write(scope['open_scientific_limits'])
            project_panel(st)
        from electrochem.formulation_ui import panel
        panel(st)
        if st.button('Load synthetic reference'):
            st.session_state.raw=api.reference()['raw']; st.session_state.fmt='json'; st.session_state.pop('review',None)
        with st.expander('Guided hypothetical experiment editor'):
            template=api.reference()['raw']
            st.caption('Starts from the synthetic reference. Changed values lose their evidence and require scientific review; they cannot authorize execution.')
            with st.form('guided'):
                changes={k:st.number_input(f'{k} ({u})',value=float(v),format='%.12g',key='guided_'+k) for k,(v,u) in fields(template).items()}
                if st.form_submit_button('Apply guided inputs'):
                    st.session_state.raw=edit(template,changes); st.session_state.fmt='json'; st.session_state.pop('review',None)
        raw=st.text_area('Scientific request',key='raw',height=260)
        fmt=st.selectbox('Input format',['json','yaml','text'],key='fmt')
        if st.button('Interpret and review'):
            st.session_state.review=(raw,fmt,api.interpret(raw,fmt))
            st.session_state.review_generation=st.session_state.get('review_generation',0)+1
        review=st.session_state.get('review')
        if review and review[:2]==(raw,fmt):
            q=review[2]
            st.subheader('Scientific input review')
            st.json({k:v for k,v in q.items() if k!='original_input'})
            ref=api.reference()
            if q.get('normalized_request_json'):
                st.subheader('Physical property evidence')
                st.dataframe(evidence_rows(q['normalized_request_json']))
            for question in q.get('questions',[]): st.info(question)
            consent_key=review_key(raw,fmt)+str(st.session_state.get('review_generation',0))
            if eligible(q,ref):
                a=st.checkbox('I consent to exploratory simulation only',key='explore_'+consent_key)
                b=st.checkbox('I accept the hypothetical assumed inputs',key='assume_'+consent_key)
                c=st.checkbox('I request numerical qualification',key='qualify_'+consent_key)
                if st.button('Submit scientific job',disabled=not(a and b and c)):
                    st.session_state.selected_job=api.submit(q['normalized_request_json'],q['configuration_sha256'],a,b,c)['id']
                    st.success('Job submitted. Refresh history to track progress.')
            else: st.info('Execution unavailable for this request. Review the backend findings.')
        elif review: st.info('Input changed. Interpret again before submission.')
        if beta:
            uncertainty_panel(st)
        st.subheader('Simulation history')
        from electrochem.workbench_monitor_ui import panel as monitor_panel
        monitor_panel(st)
        result = st.session_state.get('result_selection')
        if beta and result and api.job(result)['state'] == 'succeeded':
            role = st.selectbox('Interpretation and report solution', ['baseline', 'optimized'])
            result_panels(st, api, result, role)
except (httpx.HTTPError,ValueError,KeyError) as exc:
    st.error('Backend request unavailable or rejected. Check local server, credentials and scientific inputs.')
