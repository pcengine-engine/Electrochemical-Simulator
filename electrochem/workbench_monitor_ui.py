"""Streamlit monitoring fragment; never reruns or submits a solver."""
import os,io
import pandas as pd
import httpx
from .frontend_client import Backend
from .workbench_monitor import progress,view,VIEWS

def panel(st):
    @st.fragment(run_every=2)
    def monitor():
        try:
            with Backend(os.environ.get('PHYSIMESH_API_TOKEN',''),int(os.environ.get('PHYSIMESH_API_PORT','8000'))) as api:
                jobs=api.history()
                if not jobs: st.info('No retained jobs.'); return
                ids=[j['id'] for j in jobs]; selected=st.session_state.get('selected_job')
                if st.session_state.get('monitor_selection') not in ids: st.session_state.monitor_selection=selected if selected in ids else ids[0]
                key=st.selectbox('Inspect retained job',ids,key='monitor_selection')
                j=api.job(key); p=progress(j)
                st.write(f"{p['state']} · {p['elapsed_s']:.1f} s · {p['completed']}/5 scientific milestones")
                for name,done in p['milestones']: st.write(('✓ ' if done else '○ ')+name.replace('_',' '))
                st.info(p['message'])
                if j['state'] in ('queued','running') and st.button('Cancel selected job',key='monitor_cancel'): api.job(key,'cancel','POST'); st.rerun(scope='fragment')
        except (httpx.HTTPError,ValueError,KeyError): st.error('Monitoring unavailable; retrying automatically. No job was resubmitted.')
    monitor()
    key=st.session_state.get('monitor_selection')
    if key and st.button('Open completed scientific results'):
        st.session_state.result_selection=key
    key=st.session_state.get('result_selection')
    if not key:return
    try:
        with Backend(os.environ.get('PHYSIMESH_API_TOKEN',''),int(os.environ.get('PHYSIMESH_API_PORT','8000'))) as api:
            if api.job(key)['state']!='succeeded': st.info('Results not available.'); return
            st.caption('Results for '+key+' · NOT_VALIDATED')
            role=st.radio('Solution',['baseline','optimized'],horizontal=True)
            m=api.request('GET',f'/v1/jobs/{key}/solutions/{role}').json()
            st.json(api.job(key,'metrics/'+role)); st.json(api.job(key,'comparison'))
            data=api.job(key,'export/'+role+'/csv'); df=pd.read_csv(io.BytesIO(data))
            st.scatter_chart(df,x='potential_V',y='current_A'); st.line_chart(df,x='time_s',y='current_A')
            st.download_button('Scientific CSV',data,file_name=f'{key}-{role}.csv')
            name=st.selectbox('Scientific view',VIEWS); start=st.number_input('First time sample',0,m['arrays']['time_s']['shape'][0]-1,0)
            species=st.selectbox('Species',m['metadata']['species_ids']) if name in ('profile','contour') else None
            r=view(api,key,role,name,start,100,species)
            if name=='profile': st.line_chart(pd.DataFrame({'distance (m)':r['distance']['values'],'concentration (mol/m³)':r['concentration']['values'][0]}),x='distance (m)')
            elif name=='contour':
                import matplotlib.pyplot as plt
                fig,ax=plt.subplots(); z=ax.pcolormesh(r['time']['values'],r['distance']['values'],list(zip(*r['concentration']['values'])),shading='nearest'); ax.set(xlabel='Time (s)',ylabel='Distance (m)'); fig.colorbar(z,label='mol/m³'); st.pyplot(fig); plt.close(fig)
            else: st.json(r)
    except (httpx.HTTPError,ValueError,KeyError): st.error('Scientific results unavailable or rejected.')
