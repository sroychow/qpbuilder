import { CONFIG } from './config.js';
import { zipFiles } from './zip.js';
let worker=null, cancelRequest=null, job=0;
export function cancelCompilation() {
  job++;
  worker?.terminate();worker=null;
  if(cancelRequest) { cancelRequest(); cancelRequest=null; }
}
function waitFor(w, test, message, timeout=CONFIG.timeoutMs) {
  return new Promise((resolve,reject)=>{
    const clear=()=>{clearTimeout(timer);w.removeEventListener('message',onMessage);w.removeEventListener('error',onError);cancelRequest=null;};
    const fail=e=>{clear();reject(e);};
    const onMessage=e=>{if(test(e.data)){clear();resolve(e.data);}};
    const onError=()=>fail(new Error(message));
    const timer=setTimeout(()=>fail(new Error('Compilation timed out. Check the LaTeX and your network connection.')),timeout);
    w.addEventListener('message',onMessage);w.addEventListener('error',onError);
    cancelRequest=()=>fail(new Error('Compilation cancelled.'));
  });
}
export async function compile(files, update=()=>{}) {
  cancelCompilation();
  const currentJob=job;
  if(CONFIG.compiler==='server') {
    if(!CONFIG.serverEndpoint) throw new Error('Set serverEndpoint in config.js first.');
    update('Sending to your configured LaTeX server…');
    const controller=new AbortController();
    cancelRequest=()=>controller.abort();
    const timer=setTimeout(()=>controller.abort(),CONFIG.timeoutMs);
    try {
      const response=await fetch(CONFIG.serverEndpoint,{method:'POST',body:zipFiles(files),headers:{'Content-Type':'application/zip'},cache:'no-store',credentials:'omit',signal:controller.signal});
      if(!response.ok) throw new Error((await response.text()).slice(0,16000));
      return {pdf:new Uint8Array(await response.arrayBuffer()),log:'Compiled by the configured LaTeX server.'};
    } finally {clearTimeout(timer);cancelRequest=null;}
  }
  const engineURL=new URL('./vendor/swiftlatex/swiftlatexpdftex.js',import.meta.url);
  const check=await fetch(engineURL,{method:'HEAD',cache:'no-store'});
  if(currentJob!==job) throw new Error('Compilation cancelled.');
  if(!check.ok) throw new Error('The browser compiler is not installed. Run python3 scripts/prepare_compiler.py, or use the included GitHub Pages workflow which installs it automatically. LaTeX source export is available now.');
  update('Loading the browser LaTeX compiler…');
  const w=worker=new Worker(engineURL);
  try {
    const ready=await waitFor(w,d=>!!d.result,'Cannot load the LaTeX compiler. Check the installation and browser support.');
    if(ready.result!=='ok') throw new Error('The browser LaTeX compiler failed to start.');
    w.postMessage({cmd:'settexliveurl',url:CONFIG.texliveEndpoint});
    for(const [name,src] of files) w.postMessage({cmd:'writefile',url:name,src});
    w.postMessage({cmd:'setmainfile',url:'main.tex'});
    update('Typesetting PDF · first pass…');
    const run=async()=>{
      const result=waitFor(w,d=>d.cmd==='compile','The LaTeX worker stopped unexpectedly.');
      w.postMessage({cmd:'compilelatex'});
      const r=await result;
      if(r.result!=='ok'||!r.pdf) {
        const err=new Error('LaTeX could not compile this paper. Review the compilation log below.');
        err.log=r.log||'No log was returned.';throw err;
      }
      return r;
    };
    await run();update('Typesetting PDF · final pass…');
    const result=await run();return {pdf:new Uint8Array(result.pdf),log:result.log||'Compilation completed.'};
  } finally {w.terminate();if(worker===w) worker=null;if(currentJob===job)cancelRequest=null;}
}
