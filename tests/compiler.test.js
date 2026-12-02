import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { compile, cancelCompilation } from '../web/compiler.js';

const format=new Uint8Array([1,2,3,4]);
const manifest={bootstrap_version:1,format_size:format.length,sha256:{'swiftlatexpdftex.fmt':createHash('sha256').update(format).digest('hex')}};
const originalFetch=globalThis.fetch, originalWorker=globalThis.Worker;
let requests=[],workers=[],formatMissing=false,corrupt=false,packageFailure=false;
class WorkerStub extends EventTarget {
  constructor(){super();this.messages=[];this.terminated=false;workers.push(this);queueMicrotask(()=>this.dispatchEvent(new MessageEvent('message',{data:{result:'ok'}})));}
  postMessage(message){
    this.messages.push(message);
    if(message.cmd==='compilelatex'){
      assert.ok(this.messages.some(m=>m.cmd==='writefile'&&m.url==='swiftlatexpdftex.fmt'&&m.src instanceof Uint8Array));
      queueMicrotask(()=>this.dispatchEvent(new MessageEvent('message',{data:{cmd:'compile',result:'ok',pdf:new Uint8Array([37,80,68,70]),log:'PASS'}})));
    }
  }
  terminate(){this.terminated=true;}
}
function setup(){
  requests=[];workers=[];formatMissing=false;corrupt=false;packageFailure=false;
  globalThis.Worker=WorkerStub;
  globalThis.fetch=async (url,options={})=>{
    const path=String(url);requests.push({url:path,options});
    if(path.endsWith('release.json'))return Response.json(manifest);
    if(path.endsWith('.fmt'))return new Response(formatMissing?'not found':corrupt?new Uint8Array([4,3,2,1]):format,{status:formatMissing?404:200});
    if(path.endsWith('article.cls')){
      if(packageFailure&&path.includes('texlive2.'))throw new TypeError('Network failed');
      return new Response(String.raw`\ProvidesClass{article}`);
    }
    return new Response('',{status:200});
  };
}
test.afterEach(()=>{cancelCompilation();globalThis.fetch=originalFetch;globalThis.Worker=originalWorker;});
test('format is fetched from this deployment, verified and written before compiling',async()=>{
  setup();const result=await compile([['main.tex','example']]);
  assert.deepEqual([...result.pdf],[37,80,68,70]);
  const messages=workers[0].messages;
  assert.ok(messages.findIndex(m=>m.url==='swiftlatexpdftex.fmt')<messages.findIndex(m=>m.cmd==='compilelatex'));
  assert.equal(messages.filter(m=>m.cmd==='compilelatex').length,2);
  assert.ok(workers[0].terminated);
  assert.equal(requests.filter(r=>r.url.endsWith('.fmt')).length,1);
  assert.ok(!requests.some(r=>r.url.includes('swiftlatex.com')&&r.url.endsWith('.fmt')));
  assert.ok(requests.every(r=>r.options.cache==='no-store'));
});
test('missing format fails clearly before a worker is created',async()=>{
  setup();formatMissing=true;await assert.rejects(compile([['main.tex','example']]),/bundled LaTeX format is missing/);assert.equal(workers.length,0);
});
test('HTML or corrupt data cannot be passed off as the LaTeX format',async()=>{
  setup();corrupt=true;await assert.rejects(compile([['main.tex','example']]),/integrity check/);assert.equal(workers.length,0);
});
test('unreachable first package service uses the configured fallback',async()=>{
  setup();packageFailure=true;await compile([['main.tex','example']]);
  assert.equal(workers[0].messages.find(m=>m.cmd==='settexliveurl').url,'https://texlive.swiftlatex.com/');
});
