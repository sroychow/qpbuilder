import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
const adapter=readFileSync(new URL('../scripts/texlive-worker.js',import.meta.url),'utf8');
function runtime({present=true,status=200}={}){
  const key='files/'+'a'.repeat(64),store=new Map(),requests=[],messages=[];
  if(present)store.set('/work/swiftlatexpdftex.fmt',new Uint8Array([1,2]));
  const memory=new Uint8Array(2048);
  const ctx={URL,Uint8Array,WORKROOT:'/work',location:{href:'https://example.github.io/qpbuilder/vendor/swiftlatex/swiftlatexpdftex.js',origin:'https://example.github.io'},
    QP_TEX_RUNTIME:{version:2,files:{'article.cls':key,'sample.tex':key,'cmr10.tfm':key}},
    importScripts:()=>{},postMessage:m=>messages.push(m),
    UTF8ToString:p=>p,lengthBytesUTF8:s=>Buffer.byteLength(s),_malloc:()=>64,
    stringToUTF8:(s,p,n)=>{const b=Buffer.from(s);assert.equal(n,b.length+1);memory.set(b,p);memory[p+b.length]=0;},
    FS:{analyzePath:p=>({exists:p==='/qptex'||store.has(p)}),mkdir:p=>{},writeFile:(p,b)=>store.set(p,b)},
    XMLHttpRequest:class{open(method,url,async){assert.equal(method,'GET');assert.equal(async,false);requests.push(url);}send(){this.status=status;this.response=new Uint8Array([10,20]).buffer;}}
  };
  ctx.self=ctx;vm.createContext(ctx);vm.runInContext(adapter,ctx);
  const find=(name,format)=>{const ptr=ctx.qpFindFile(name,format);if(!ptr)return null;return Buffer.from(memory.slice(ptr,memory.indexOf(0,ptr))).toString();};
  return {ctx,find,store,requests,messages,key};
}
test('format and uploaded input resolve from worker memory without network requests',()=>{
  const r=runtime();assert.equal(r.find('swiftlatexpdftex.fmt',10),'/work/swiftlatexpdftex.fmt');
  r.store.set('/work/main.tex',new Uint8Array([1]));assert.equal(r.find('main.tex',26),'/work/main.tex');assert.equal(r.requests.length,0);
});
test('packages and extensionless font names load only from the repository Pages prefix',()=>{
  const r=runtime();const p=r.find('article.cls',26);assert.ok(p.startsWith('/qptex/'));assert.ok(r.store.has(p));
  assert.equal(r.requests[0],'https://example.github.io/qpbuilder/vendor/texlive/'+r.key);
  assert.ok(r.find('cmr10',3));assert.ok(r.find('sample',26));assert.equal(r.requests.length,1);
});
test('unknown files, traversal and external URLs never fall back to a public service',()=>{
  const r=runtime();for(const name of ['unknown.sty','/etc/passwd','../secret','https://evil.test/a'])assert.equal(r.find(name,26),null);
  r.ctx.QP_TEX_RUNTIME.files['evil.sty']='https://evil.test/a';assert.equal(r.find('evil.sty',26),null);assert.equal(r.requests.length,0);
});
test('missing static assets return failure with a diagnostic, without writing bad data',()=>{
  const r=runtime({status:404});assert.equal(r.find('article.cls',26),null);assert.equal(r.messages[0].cmd,'qp-resource-error');assert.equal(r.store.size,1);
});
test('runtime files are retained only inside their individual worker',()=>{
  const one=runtime(),two=runtime();one.find('article.cls',26);one.find('article.cls',26);two.find('article.cls',26);
  assert.equal(one.requests.length,1);assert.equal(two.requests.length,1);
});
