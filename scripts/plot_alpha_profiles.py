"""Plot saved actual solver profiles/residuals without re-running or altering data."""
from pathlib import Path
import json,numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'reports/mvp03_alpha'

def main():
    destination=OUT/'CV_COMPARISON_PLOTS/diagnostics';destination.mkdir(parents=True,exist_ok=True)
    rows=[]
    for file in sorted((OUT/'literature_runs').glob('*/comparison.json')):
        folder=file.parent;r=json.loads((folder/'verification_report.json').read_text());data=np.load(folder/'runs'/r['reference_run']/'result.npz',allow_pickle=False)
        fig,axes=plt.subplots(1,2,figsize=(10,4))
        pt=data['profile_time_s'];indices=np.flatnonzero(pt>=data['time_s'][-1]*2/3-1e-8)
        for index in indices:
            axes[0].plot(data['x_m']*1e6,data['phase_profiles'][index,:,0,0],label=f'{pt[index]:.3g} s')
        axes[0].set(xlabel='Distance / µm',ylabel='Ox concentration / mol m⁻³',title='Actual third-cycle profile snapshots');axes[0].legend(fontsize=6)
        residuals={}
        for key in ['mass_balance_scaled','redox_charge_residual_scaled','bv_residual_scaled','face_residual_scaled']:
            values=np.abs(data[key]);residuals[key]=float(values.max());axes[1].semilogy(data['time_s'],np.maximum(values,1e-18),label=key)
        axes[1].set(xlabel='Time / s',ylabel='Scaled residual (display floor 1e-18)',title='Actual residual histories');axes[1].legend(fontsize=6)
        fig.suptitle(folder.name);fig.tight_layout();fig.savefig(destination/(folder.name+'.png'),dpi=150);plt.close(fig)
        comparison=json.loads(file.read_text())
        if comparison.get('numerical_verification_basis'):
            import sys
            sys.path.insert(0,str(ROOT))
            from electrochem.peaks import cycle_bounds
            c=r['physical_configuration'];area=np.pi*(c['electrode']['radius_mm']*1e-3)**2
            case,rate=folder.name.rsplit('_',1)
            observed=np.genfromtxt(ROOT/'benchmarks/borah2021/digitized'/(folder.name+'.csv'),delimiter=',',names=True)
            start,end=cycle_bounds(data,3)
            fig,ax=plt.subplots(figsize=(6.5,4.5));ax.plot(observed['potential_V_vs_AgAgCl'],observed['current_density_mA_cm2'],label='Published Figure 2 (vector extraction)');ax.plot(data['potential_V'][start:end+1],data['current_A'][start:end+1]/(area*10),label='Predicted third cycle, N=960')
            ax.set(xlabel='Potential / V vs Ag/AgCl (sat KCl)',ylabel='Current density / mA cm⁻²',title=folder.name+' — VERIFIED with refined spatial study');ax.legend(fontsize=8);fig.tight_layout();fig.savefig(OUT/'CV_COMPARISON_PLOTS'/(folder.name+'_refined.png'),dpi=160);plt.close(fig)
        rows.append({'case_rate':folder.name,'profiles':'Actual compressed reference arrays; no resimulation or synthetic data','maximum_residuals':residuals})
    (OUT/'profile_residual_plot_provenance.json').write_text(json.dumps(rows,indent=2));print('Plotted actual diagnostics:',len(rows))
if __name__=='__main__':main()
