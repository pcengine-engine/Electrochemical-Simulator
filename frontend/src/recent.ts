type AnalysisKind='reports'|'comparisons';
interface Entry {id:string;label:string;at:number}
const key=(kind:AnalysisKind)=>'physimesh.recent.'+kind;
export function recent(kind:AnalysisKind):Entry[] {
  try {
    const value:unknown=JSON.parse(localStorage.getItem(key(kind))??'[]');
    return Array.isArray(value)?value.filter((item):item is Entry=>item&&typeof item.id==='string'&&typeof item.label==='string'&&typeof item.at==='number'): [];
  } catch {return [];}
}
export function remember(kind:AnalysisKind,id:string,label:string) {
  try {
    localStorage.setItem(key(kind),JSON.stringify([{id,label,at:Date.now()},...recent(kind).filter(entry=>entry.id!==id||entry.label!==label)].slice(0,8)));
  } catch {}
}
