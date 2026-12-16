import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {findCompound,parseQuantity,prepare,seed} from '../src/guide.ts';

const base=JSON.parse(await readFile(new URL('../../examples/generalized/hypothetical-formal.json',import.meta.url),'utf8'));
const example=()=>({...seed(base,true),confirm:true,zero:true});

test('concentration, area and scan units normalize without guessing',()=>{
  for(const input of ['1 mM','1 mol/m³','1e-3 M','1000 µM','1000 uM'])
    assert.equal(parseQuantity(input,'concentration'),1);
  assert.equal(parseQuantity('3 mm','distance'),.003);
  assert.equal(parseQuantity('50 mV/s','rate'),.05);
  for(const input of ['1','NaN mM','Infinity M','1 mass%'])
    assert.equal(parseQuantity(input,'concentration'),undefined);
});

test('guided example preserves originals, applies explicit zero, and closes waveform',()=>{
  const guide=example();
  guide.values.oxidized='1 mM';
  guide.disk=true;
  guide.values.diameter='3 mm';
  guide.values.area='';
  const {issues,result}=prepare(guide,base);
  assert.deepEqual(issues,[]);
  assert.equal(result.configuration.species[0].initial_concentration.quantity.value,1);
  assert.equal(result.configuration.species[1].initial_concentration.quantity.value,0);
  assert.equal(result.configuration.end.quantity.value,result.configuration.start.quantity.value);
  assert.equal(result.configuration.area.quantity.value,Math.PI*.0015**2);
  assert.equal(base.configuration.species[0].initial_concentration.quantity.value,1.4);
});

test('consolidates missing and conflicting inputs and recognizes distinct isomers',()=>{
  assert.equal(findCompound('2-hydroxy-1,4-naphthoquinone').slug,'lawsone');
  assert.equal(findCompound('5-hydroxy-1,4-naphthoquinone').slug,'juglone');
  assert.equal(findCompound('not a recognized compound'),undefined);
  const guide=example();
  guide.values={...guide.values,oxidized:'1',electrolyte:'0.10 M supporting electrolyte',formal:''};
  const {issues,result}=prepare(guide,base);
  assert.equal(result,undefined);
  assert.deepEqual(issues.map(x=>x.field).sort(),['electrolyte','formal','oxidized']);
});

test('rejects negative or all-zero concentrations and inconsistent disk area',()=>{
  const guide=example();
  guide.values.oxidized='-1 mM';
  assert.ok(prepare(guide,base).issues.some(i=>i.field==='oxidized'));
  guide.values.oxidized='0 mM';
  assert.ok(prepare(guide,base).issues.some(i=>i.field==='oxidized'));
  guide.disk=true; guide.values.diameter='3 mm';guide.values.area='1 cm²';
  assert.ok(prepare(guide,base).issues.some(i=>i.field==='area'));
});
