"""Independent decimal startup evaluation; no solver or readiness promotion."""
from decimal import Decimal, localcontext
from .activity_network import effective_request, value, Basis, F, R

def startup(request):
    effective = effective_request(request)
    rows=[]
    with localcontext() as ctx:
        ctx.prec=60
        d=lambda x: Decimal(str(x))
        for pair, ep in zip(request.pairs,effective.pairs):
            r=pair.reaction; a,b=sorted(pair.species,key=lambda s:r.stoichiometry[s.species_id]); beta=d(r.electrons)*d(F)/(d(R)*d(value(pair.temperature,'K'))); E=d(value(pair.start,'V')); alpha=d(value(r.transfer_coefficient,'1')); k=d(value(r.rate_constant,'m/s')); eta=beta*(E-d(value(r.potential,'V')))
            ga,gb=[d(value(request.activity_coefficients[s.species_id],'1')) for s in (a,b)]; ca,cb=[d(value(s.initial_concentration,'mol/m3',Basis.ENVIRONMENT)) for s in (a,b)]
            kr=k*ga*(-alpha*eta).exp(); ko=k*gb*((1-alpha)*eta).exp(); flux=kr*ca-ko*cb
            er=ep.reaction; ee=beta*(E-d(value(er.potential,'V'))); ek=d(value(er.rate_constant,'m/s')); transformed=ek*(ca*(-alpha*ee).exp()-cb*((1-alpha)*ee).exp())
            scale=abs(kr*ca)+abs(ko*cb); error=abs(flux-transformed)/scale if scale else Decimal(0)
            dt=d(value(pair.time_step,'s')); dx=d(value(pair.length,'m'))/pair.grid_points
            directions=[]
            for s,rate in ((a,kr),(b,ko)):
                D=d(value(s.diffusivity,'m2/s')); tau=D/rate**2; ell=(D*dt).sqrt(); directions.append(dict(species=s.species_id,coefficient_m_s=str(rate),amplification=str(rate/k),timescale_s=str(tau),diffusion_length_m=str(ell),dt_over_tau=str(dt/tau),dx_over_diffusion_length=str(dx/ell),dx_over_kinetic_length=str(dx*rate/D)))
            rows.append(dict(reaction=r.reaction_id,flux_mol_m2_s=str(flux),current_A=str(-d(F)*d(value(pair.area,'m2'))*r.electrons*flux),transformed_flux=str(transformed),scaled_difference=str(error),directions=directions))
        return dict(initialized_current_A=0.,startup_current_A=str(sum(Decimal(r['current_A']) for r in rows)),reactions=rows,physical_applicability='NOT_ASSESSED',experimental_validity='NOT_VALIDATED')
