"""Extract published Figure 2 vector traces; requires optional PyMuPDF.

Source: https://arxiv.org/pdf/2106.10791 (author manuscript incl. SI).
No smoothing, baseline subtraction, fitting or model-generated measurements.
"""
import csv,json,hashlib,sys
from pathlib import Path
import fitz
ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'reports/mvp03_alpha/sources/2106.10791.pdf'
SHA='3c0ca21bcb60e97a05552af75fe0fc5182d8a4f1a69640c55235e04587a4424a'
# Tick-line coordinates in PDF points: axes and zero/unit ordinate ticks.
AXES={
 'ME2':{'box':[90.9146,406.3491,268.1779,529.6581],'E_min':-.1,'E_max':.7,'y_zero':468.0197,'points_per_mA_cm2':49.3305},
 'ME2h':{'box':[91.2648,561.3491,267.7296,684.6581],'E_min':-.1,'E_max':.9,'y_zero':631.8163,'points_per_mA_cm2':17.6168},
 'ME3':{'box':[353.0678,90.9517,520.7494,207.8963],'E_min':-.1,'E_max':.8,'y_zero':149.4393,'points_per_mA_cm2':106.339}}
COLORS={10:(.795987,.019593,.019593),25:(.650996,.477989,.074495),50:(0,.575998,0),100:(0,.524987,.524987),250:(0,.094087,.748989),500:(.419989,0,.524987)}

def main():
 assert hashlib.sha256(SOURCE.read_bytes()).hexdigest()==SHA,'Source version differs; inspect axes before extracting'
 out=ROOT/'benchmarks/borah2021';(out/'digitized').mkdir(parents=True,exist_ok=True)
 drawings=fitz.open(SOURCE)[2].get_drawings();counts=[]
 for case,axis in AXES.items():
  x0,y0,x1,y1=axis['box']
  for rate,col in COLORS.items():
   if rate==10 and case!='ME2':col=(1.,0.,0.)
   points=[];paths=[]
   for index,path in enumerate(drawings):
    color=path.get('color')
    if not color or max(abs(a-b) for a,b in zip(color,col))>1e-4 or len(path['items'])<8:continue
    rect=path['rect']
    if not (x0-1<=rect.x0<=rect.x1<=x1+1 and y0-1<=rect.y0<=rect.y1<=y1+1):continue
    paths.append(index)
    for item in path['items']:
     if item[0]!='l':raise ValueError('Unexpected curve command; explicit inspection required')
     for pt in item[1:]:
      pair=(float(pt.x),float(pt.y))
      if not points or pair!=points[-1]:points.append(pair)
   if not points:raise ValueError(f'Missing figure curve {case} {rate}')
   trace=[((x-x0)/(x1-x0)*(axis['E_max']-axis['E_min'])+axis['E_min'],(axis['y_zero']-y)/axis['points_per_mA_cm2']) for x,y in points]
   filename=f'{case}_{rate}mV_s.csv'
   with (out/'digitized'/filename).open('w',newline='') as f:
    w=csv.writer(f,lineterminator='\n');w.writerow(['sequence_index','potential_V_vs_AgAgCl','current_density_mA_cm2']);w.writerows((i,*p) for i,p in enumerate(trace))
   counts.append({'case':case,'scan_rate_mV_s':rate,'points':len(trace),'pdf_path_indices':paths,'stroke_rgb_used':col,'file':'digitized/'+filename,'potential_range_V':[min(p[0] for p in trace),max(p[0] for p in trace)]})
 provenance={'title':'Re-discovering micro-emulsion electrolytes: a biphasic electrolyte platform for Organic redox flow batteries','authors':['Rohan Borah','Fraser R Hughson','Thomas Nann'],'source_url':'https://arxiv.org/pdf/2106.10791','source_sha256':SHA,'source_page':3,'figure':'2a ME2; 2b ME2h; 2c ME3','method':'Original vector line coordinates transformed with published tick-line positions; original sequence retained; no curve fitting or baseline correction','axes':AXES,'color_to_scan_rate':{str(k):v for k,v in COLORS.items()},'curves':counts,'measurement_status':'Figure-derived observations, not raw potentiostat data; no experimental uncertainty supplied','coordinate_reading_budget':'For diagnostic comparison only: axis calibration/line-width budget ±0.5 PDF point, not a statistical confidence interval','extraction_tool':'PyMuPDF '+fitz.VersionBind,'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
 (out/'digitization_provenance.json').write_text(json.dumps(provenance,indent=2))
 print(json.dumps([{'case':x['case'],'rate':x['scan_rate_mV_s'],'points':x['points'],'E_range':x['potential_range_V']} for x in counts],indent=2))
if __name__=='__main__':main()
