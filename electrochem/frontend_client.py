"""Local frontend transport. All scientific decisions remain in the API."""
import re
import httpx

class Backend:
    def __init__(self, token, port=8000):
        if not isinstance(token,str) or len(token)<32 or not token.isascii() or any(c.isspace() for c in token):
            raise ValueError('Local API token required')
        if type(port) is not int or not 1<=port<=65535: raise ValueError('Invalid port')
        self.client=httpx.Client(base_url=f'http://127.0.0.1:{port}',headers={'Authorization':'Bearer '+token},timeout=20,trust_env=False,follow_redirects=False)
    def close(self): self.client.close()
    def __enter__(self): return self
    def __exit__(self,*args): self.close()
    def request(self,method,path,**kwargs):
        r=self.client.request(method,path,**kwargs); r.raise_for_status(); return r
    def status(self): return self.request('GET','/v1/status').json()
    def reference(self): return self.request('GET','/v1/reference').json()
    def interpret(self,raw,format): return self.request('POST','/v1/interpret',json=dict(raw=raw,format=format)).json()
    def submit(self,raw,digest,exploratory,assumed,qualification):
        if not all(x is True for x in (exploratory,assumed,qualification)): raise ValueError('All three explicit consents required')
        if not isinstance(digest,str) or not re.fullmatch('[0-9a-f]{64}',digest): raise ValueError('Interpret input first')
        return self.request('POST','/v1/jobs',json=dict(raw=raw,expected_sha256=digest,exploratory_consent=exploratory,assumed_consent=assumed,qualification_consent=qualification)).json()
    def history(self): return self.request('GET','/v1/history').json()['jobs']
    def job(self,key,action='',method='GET'):
        if not re.fullmatch('[0-9a-f]{32}',key): raise ValueError('Invalid job ID')
        if action not in ('','cancel','result','metrics/baseline','metrics/optimized','comparison','export/baseline/csv','export/optimized/csv'): raise ValueError('Invalid action')
        r=self.request(method,'/v1/jobs/'+key+('/'+action if action else ''))
        return r.content if action.startswith('export/') else r.json()
