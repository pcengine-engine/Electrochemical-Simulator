import formal from '../../examples/generalized/hypothetical-formal.json';
import activity from '../../examples/generalized/hypothetical-activity.json';
import estimated from '../../examples/generalized/hypothetical-calculated-diffusivity.json';
import diffusivity from '../../examples/generalized/diffusivity-screen.json';
import resistance from '../../examples/generalized/resistance-screen.json';
import type {Experiment} from './api';
export const experiments:Record<string,Experiment> = {
  'Formal potential':formal as Experiment,'Constant activity':activity as Experiment,
  'Calculated diffusivity':estimated as Experiment
};
export const screenings={'Diffusivity':diffusivity,'Resistance':resistance};
export const pretty=(value:unknown)=>JSON.stringify(value,null,2);
export const initial=()=>pretty({...experiments['Formal potential'],exploratory_consent:false,assumed_consent:false,estimated_consent:false});
