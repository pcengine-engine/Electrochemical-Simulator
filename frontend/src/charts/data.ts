export const speciesColors=['#61d8cc','#f5be69'];
export const indices=(length:number,limit:number)=>Array.from({length:Math.min(length,limit)},(_,i)=>Math.round(i*(length-1)/Math.max(1,Math.min(length,limit)-1)));
export type Trace=Record<string,unknown>;
