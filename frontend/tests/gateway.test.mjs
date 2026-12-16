import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {after,before,test} from 'node:test';
import {gateway} from '../server.mjs';
const token='temporary-integration-fixture-token-123456';
let upstream, local, url;
const listen=server=>new Promise(resolve=>server.listen(0,'127.0.0.1',()=>resolve(server.address().port)));
const headers={'X-PHYSIMESH-Client':'workbench'};
before(async()=>{
  upstream=createServer(async(req,res)=>{
    assert.equal(req.headers.authorization,'Bearer '+token);
    assert.equal(req.headers.origin,undefined);
    const chunks=[];for await(const c of req)chunks.push(c);
    res.setHeader('Content-Type','application/json');
    res.setHeader('X-Result-SHA256','digest');
    res.setHeader('Content-Disposition','attachment; filename="report.json"');
    res.end(JSON.stringify({path:req.url,body:chunks.length?JSON.parse(Buffer.concat(chunks)):null}));
  });
  const port=await listen(upstream);
  const proxy=gateway({PHYSIMESH_API_TOKEN:token,PHYSIMESH_API_PORT:port});
  local=createServer((req,res)=>proxy(req,res,()=>res.end()));
  url='http://127.0.0.1:'+await listen(local);
});
after(()=>{local?.close();upstream?.close();});

test('credential injection stays upstream and response digests survive',async()=>{
  const response=await fetch(url+'/api/v1/generalized/jobs/demo/evidence',{headers:{...headers,Authorization:'Bearer browser-value',Origin:url}});
  assert.equal(response.status,200);
  assert.equal(response.headers.get('X-Result-SHA256'),'digest');
  assert.match(response.headers.get('Content-Disposition'),/attachment/);
  assert.doesNotMatch(await response.text(),new RegExp(token));
});
test('cross-origin, missing intent header and unlisted routes are rejected',async()=>{
  assert.equal((await fetch(url+'/api/v1/status')).status,403);
  assert.equal((await fetch(url+'/api/v1/status',{headers:{...headers,Origin:'https://other.example'}})).status,403);
  assert.equal((await fetch(url+'/api/v1/generalized/jobs/demo',{method:'DELETE',headers})).status,404);
  assert.equal((await fetch(url+'/api//external.example',{headers})).status,404);
});
test('comparison JSON and method reach the fixed upstream intact',async()=>{
  const body={csv:'sequence_index,potential,current',metadata:{dataset_id:'fixture'}};
  const result=await fetch(url+'/api/v1/jobs/demo/experimental-comparison/baseline',{method:'POST',headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify(body)});
  assert.equal(result.status,200);
  assert.deepEqual((await result.json()).body,body);
});
