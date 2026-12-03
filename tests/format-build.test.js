import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';

const source=readFileSync(new URL('../scripts/build_browser_format.py',import.meta.url),'utf8');
const expression=source.match(/^FORMAT_BUILD_JS = r"""([\s\S]*?)"""/m)?.[1];
assert.ok(expression,'Read the actual JavaScript used by the Python browser-format builder.');
const adapter=readFileSync(new URL('../scripts/texlive-worker.js',import.meta.url),'utf8');
const key='files/0674433339861c903b29a7890a23832567a36dbeec3ef0988cdd61c28578b6fc';
const ini=Buffer.from('\\input pdftexconfig.tex\n\\input latex.ltx\n\\endinput\n');

function environment({missing=false,httpFailure=false}={}) {
  const pageRequests=[],workerRequests=[],workers=[];
  const ctx={URL,Uint8Array,Blob,setTimeout,clearTimeout,location:{href:'https://example.github.io/qpbuilder/'},
    fetch:async url=>{
      pageRequests.push(String(url));
      if(String(url).endsWith('manifest.json'))return {ok:true,json:async()=>({files:missing?{}:{'pdflatex.ini':key}})};
      assert.equal(String(url),'https://example.github.io/qpbuilder/vendor/texlive/'+key);
      return {ok:!httpFailure,arrayBuffer:async()=>ini.buffer.slice(ini.byteOffset,ini.byteOffset+ini.byteLength)};
    },
    FileReader:class {readAsDataURL(blob){blob.arrayBuffer().then(bytes=>{this.result='data:application/octet-stream;base64,'+Buffer.from(bytes).toString('base64');this.onload();});}}
  };
  ctx.Worker=class {
    constructor(){
      this.messages=[];this.files=new Map();workers.push(this);
      const w={URL,Uint8Array,WORKROOT:'/work',location:{href:'https://example.github.io/qpbuilder/vendor/swiftlatex/swiftlatexpdftex.js',origin:'https://example.github.io'},
        QP_TEX_RUNTIME:{version:2,files:{'pdflatex.ini':key}},importScripts:()=>{},postMessage:()=>{},UTF8ToString:s=>s,stringToNewUTF8:s=>s,
        FS:{analyzePath:p=>({exists:p==='/qptex'||this.files.has(p)}),mkdir:()=>{},writeFile:(p,b)=>this.files.set(p,b)},
        XMLHttpRequest:class {open(method,url){workerRequests.push(url);}send(){this.status=200;this.response=ini.buffer.slice(ini.byteOffset,ini.byteOffset+ini.byteLength);}}
      };
      w.self=w;vm.createContext(w);vm.runInContext(adapter,w);this.runtime=w;
      queueMicrotask(()=>this.onmessage({data:{result:'ok'}}));
    }
    postMessage(message){
      this.messages.push(message);
      if(message.cmd==='writefile')this.files.set('/work/'+message.url,message.src);
      if(message.cmd==='compileformat'){
        const resolved=this.runtime.qpFindFile('pdflatex.ini',26);
        const output=path.posix.basename(resolved).replace(/\.ini$/,'.fmt');
        this.output=output;
        const success=output==='pdflatex.fmt';
        queueMicrotask(()=>this.onmessage({data:{cmd:'compile',result:success?'ok':'error',pdf:success?new Uint8Array([1,2,3]):undefined,log:'Beginning to dump on file '+output}}));
      }
    }
    terminate(){this.terminated=true;}
  };
  vm.createContext(ctx);
  return {run:()=>vm.runInContext('('+expression+')()',ctx),pageRequests,workerRequests,workers};
}

test('format entry is preloaded under pdflatex.ini and preserves the wrapper output name',async()=>{
  const env=environment();const result=await env.run();const worker=env.workers[0];
  assert.equal(worker.output,'pdflatex.fmt');assert.ok(worker.terminated);
  assert.equal(worker.messages[0].cmd,'writefile');assert.equal(worker.messages[0].url,'pdflatex.ini');
  assert.deepEqual(Buffer.from(worker.messages[0].src),ini);
  assert.equal(worker.messages.at(-1).cmd,'compileformat');
  assert.equal(env.workerRequests.length,0,'INITEX must resolve its preloaded entry, not a hashed input path.');
  assert.deepEqual([...Buffer.from(result.base64,'base64')],[1,2,3]);
});
test('missing format input is diagnosed before the worker starts',async()=>{
  const env=environment({missing:true});await assert.rejects(env.run(),/pdflatex.ini entry is missing/);assert.equal(env.workers.length,0);
});
test('missing static init file is diagnosed before INITEX starts',async()=>{
  const env=environment({httpFailure:true});await assert.rejects(env.run(),/Cannot load the bundled pdflatex.ini/);assert.equal(env.workers.length,0);
});
