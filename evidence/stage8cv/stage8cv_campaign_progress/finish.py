from electrochem.uncertainty_resume import *
q=reference_request().to_json()
for _ in range(7):
 o=batch('/mnt/data/8cvnext/campaign.sqlite',q,sha(q),consent=True,limit=16)
 print(json.dumps(o),flush=True)
 if o['status']=='COMPLETE': break
