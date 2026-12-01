import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const modulePath=process.argv[2];
const {expandDynamicHeaders,buildSessionAwareFetch}=await import(pathToFileURL(modulePath).href);
const custom={'X-NInfer-Draft-Session':'${session_id}'};
let session='roadmap-alpha',allowed=true;
const config={getSessionId:()=>session,getOutboundAllowDynamicHeaderValues:()=>allowed};
assert.equal(expandDynamicHeaders(custom,config)['X-NInfer-Draft-Session'],'roadmap-alpha');
let captured;
const wrapped=buildSessionAwareFetch(async (url,init)=>{captured=new Headers(init.headers);return new Response('{}');},config,custom);
for(const id of ['roadmap-alpha','roadmap-beta']){session=id;await wrapped('http://127.0.0.1:18588/v1/chat/completions',{headers:custom});assert.equal(captured.get('x-ninfer-draft-session'),id);}
session='';await wrapped('http://127.0.0.1:18588/v1/chat/completions',{headers:custom});assert.equal(captured.has('x-ninfer-draft-session'),false);
session='roadmap-alpha';allowed=false;await wrapped('http://127.0.0.1:18588/v1/chat/completions',{headers:custom});assert.equal(captured.has('x-ninfer-draft-session'),false);
console.log('PASS: installed Qwen Code dynamic header expansion, per-session separation, missing ID, disabled opt-in. Mock transport only; no network request.');
