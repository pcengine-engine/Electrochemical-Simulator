"""Extract limited numerical benchmark facts from the public accepted manuscript.

Requires an already downloaded DOCX at results/peng_audit/sources/. No CV fitting.
Pixel readings are approximations, not raw experimental data. Never use these
CV-derived apparent diffusivities as independent validation of peak magnitude.
"""
from pathlib import Path
from zipfile import ZipFile
import hashlib,json,sys
import numpy as np
from PIL import Image
from io import BytesIO
from scipy.ndimage import label,find_objects
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from electrochem.model import load_config


def main():
    source=ROOT/'results/peng_audit/sources/peng_2021_decoupling.docx'
    with ZipFile(source) as z:
        d=np.asarray(Image.open(BytesIO(z.read('word/media/image7.tiff'))).convert('RGB'))
        k=np.asarray(Image.open(BytesIO(z.read('word/media/image6.tiff'))).convert('RGB'))
    mask=d.max(axis=2)<100;roi=mask[60:300,145:570];labs,_=label(roi)
    points=[]
    for sl in find_objects(labs):
        if sl is None or sl[0].stop-sl[0].start<4 or sl[1].stop-sl[1].start<4:continue
        yy,xx=np.nonzero(roi[sl]);points.append((float(xx.mean()+sl[1].start+145),float(yy.mean()+sl[0].start+60)))
    points.sort(reverse=True)
    assert len(points)==5,'Unexpected Figure 7 marker count; inspect source before proceeding'
    selected={'A':(0,.368,.552,.080,.0400,.39,-.30,.060), 'C':(2,.552,.367,.081,.0405,.90,-.72,.093), 'E':(4,.736,.184,.080,.0400,.66,-.48,.241)}
    rgb=k.astype(float);r,g,b=rgb[:,:,0],rgb[:,:,1],rgb[:,:,2]
    colors={'A':(g>120)&(r<110)&(b<150),'C':(r>150)&(g<100)&(b<110),'E':(g>130)&(b>130)&(r<100)}
    records=[]
    for name,(index,s,w,o,molkg,jpa,jpc,dep) in selected.items():
        x,y=points[index];phi=20+(x-183)*40/(577-183)
        # Major tick anchors: log10(D_cm2/s)=-6 at y=31.5, -8 at 418.
        diffusion=10**(-6-(y-31.5)*2/(418-31.5))*1e-4
        xk=220+(phi-20)*(618-220)/80
        xr=821+(phi-20)*(1268-821)/70
        def reading(x_target,x0,x1,y0,y1):
            yy,xx=np.nonzero(colors[name][y0:y1,x0:x1]);xx=xx+x0;yy=yy+y0
            keep=abs(xx-x_target)<=8
            if not keep.any(): raise ValueError('No matching graph samples; inspect marker assignment')
            return float(np.median(xx[keep])),float(np.median(yy[keep]))
        pk=reading(xk,150,450,100,320);pr=reading(xr,797,1100,50,390)
        conductivity=10**(2-(pk[1]-36)*4/(424.5-36))*.1
        resistance=10**(4-(pr[1]-38)*2/(424-38))
        row={'case':name,'source_doi':'10.1149/1945-7111/ac180b','source_table':'Table 1; Figures 4, 6 and 7',
             'composition_basis':'mass_fraction','components':{'Tween20':s*.825,'1_butanol':s*.175,'aqueous_KNO3_stock':w,'toluene_Fc_stock':o},
             'combined_S_mass_fraction':s,'aqueous_stock_molality_mol_kg_solvent':.5,'Fc_stock_molality_mol_kg_toluene':.5,
             'Fc_loading_mol_kg_mixture':molkg,'temperature_K':293.15,'scan_rate_V_s':.01,'area_cm2':.07065,'reference':'SCE',
             'experimental_anodic_peak_mA_cm2':jpa,'experimental_cathodic_peak_mA_cm2':jpc,'experimental_separation_V':dep,
             'apparent_diffusion_m2_s':diffusion,'conductivity_S_m':conductivity,'resistance_ohm':resistance,
             'figure7_marker_xy':[x,y],'figure7_reported_water_volume_percent':phi,'figure6_kappa_xy':list(pk),'figure6_R_xy':list(pr),
             'digitization_pixel_uncertainty':2.,'experimental_uncertainty':'not supplied; graph reading errors do not represent experimental repeatability',
             'diffusion_provenance':'CV-calibrated apparent diffusion, Figure 7; NOT an independent molecular-diffusion measurement',
             'density_provenance':'NOT FOUND in accessible manuscript; conditional model below explicitly assumes 1000 kg/m3 for every case',
             'table_caveats':'E anodic current is printed 066 in accepted-manuscript table; interpreted 0.66 using Figure 4 bar. Printed ratio column is inconsistent with its label; not used.'}
        records.append(row)
        cfg=load_config(ROOT/'examples/conventional.yaml');cfg['name']=f'Peng {name} conditional reconstruction — not independently validated'
        cfg['electrolyte']={'type':'microemulsion','composition_basis':'mass_fraction','components':row['components'],'redox_loading_mol_kg_mixture':molkg,'mixture_density_kg_m3':1000.,'redox_species':'Fc+/Fc','temperature_K':293.15,'conductivity_S_m':conductivity,'conductivity_model':{'mode':'measured'},'conductivity_provenance':'approximate Figure 6 digitization','chemical_loss_rate_s':0.,'background':{'cathodic_scale_A_m2':0.,'cathodic_slope_V':.1}}
        cfg['electrode'].update(radius_mm=float(np.sqrt(.07065/np.pi)*10),electron_transfer_k0_m_s=1e-4,double_layer_capacitance_F_m2=0.)
        cfg['cell'].update(electrolyte_volume_mL=10.,diffusion_domain_um=500.,uncompensated_resistance_ohm=resistance,resistance_mode='manual',electrode_spacing_mm=3.,resistance_geometry_factor=1.)
        cfg['cv'].update(reference_electrode='SCE',start_V=-.3,vertex_V=.7,end_V=-.3,scan_rate_V_s=.01)
        cfg['redox'].update(electrons=1,formal_potential_V=.3,initial_reduced_fraction=1.,oxidized_charge=1,reduced_charge=0,diffusion_oxidized_m2_s=diffusion,diffusion_reduced_m2_s=diffusion)
        cfg['transport']={'mode':'phase_resolved','reference_environment':'effective_bulk','electrode_environment':'effective_bulk','environments':[{'name':'effective_bulk','fraction':1.,'partition_oxidized':1.,'partition_reduced':1.,'diffusion_oxidized_m2_s':diffusion,'diffusion_reduced_m2_s':diffusion}],'exchange':[]}
        cfg['numerics'].update(grid_points=240,time_step_s=.05,electrode_boundary='linear_face')
        cfg['parameter_provenance']={'status':'CONDITIONAL reconstruction, not experimental validation','measured':'mass recipe, loading, scan rate, T, area, reference, tabulated peak density and separation','graph_read':'conductivity and EIS resistance approximately read from Figure 6','calibrated_in_source':'apparent D from Figure 7 was derived from CV; reuse is circular for peak-current validation','assumed':{'mixture_density_kg_m3':1000.,'E0_V_vs_SCE':.3,'k0_m_s':1e-4,'D_oxidized_equals_D_reduced':True,'waveform_V':[-.3,.7,-.3],'double_layer_F_m2':0.,'loss_rate_s':0.,'domain_um':500.,'conductivity_slab_spacing_mm':3.},'not_inferred':'No environment fractions, phase partition coefficients or composition law have been inferred from weight fractions. Single effective bulk is an explicit model reduction.','voltage_caveat':'Published CV is iR-corrected, but raw waveform, compensation fraction and raw CV files are absent; even an interface-coordinate comparison is conditional.'}
        (ROOT/f'benchmarks/peng2021/case_{name}.json').write_text(json.dumps(cfg,indent=2,allow_nan=False))
    (ROOT/'benchmarks/peng2021/reference.json').write_text(json.dumps({'status':'Public-manuscript candidate matching A/C/E; confirm against user-supplied paper','title':'Decoupling Conductivity and Solubility in Electrolytes Using Microemulsions','doi':'10.1149/1945-7111/ac180b','url':'https://www.osti.gov/servlets/purl/1860729','source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'data_kind':'published peak table plus approximate graph digitization; no experimental raw time series','pixel_anchors':{'figure7_D_log10_cm2_s':{'y31.5':-6,'y418':-8},'figure7_water_percent':{'x183':20,'x577':60},'figure6_conductivity_log10_mS_cm':{'y36':2,'y424.5':-2},'figure6_resistance_log10_ohm':{'y38':4,'y424':2}},'records':records},indent=2,allow_nan=False))
    print(json.dumps([{k:r[k] for k in ['case','apparent_diffusion_m2_s','conductivity_S_m','resistance_ohm']} for r in records],indent=2))

if __name__=='__main__':main()
