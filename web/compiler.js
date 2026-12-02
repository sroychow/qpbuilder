import { CONFIG } from './config.js';
import { zipFiles } from './zip.js';
let worker=null, cancelRequest=null, job=0;
const FORMAT_NAME='swiftlatexpdftex.fmt';
export function cancelCompilation() {
  job++;
  worker?.terminate();worker=null;
  if(cancelRequest) { cancelRequest(); cancelRequest=null; }
}
async function loadBrowserRuntime(signal) {
  const base=new URL('./vendor/swiftlatex/',import.meta.url);
  const options={cache:'no-store',credentials:'omit',signal};
  const metadata=await fetch(new URL('release.json',base),options);
  if(!metadata.ok) throw new Error('The browser compiler is incomplete. Rerun python3 scripts/prepare_compiler.py and deploy again.');
  const manifest=await metadata.json();
  if(manifest.bootstrap_version!==1||!manifest.sha256?.[FORMAT_NAME]||!manifest.format_size) throw new Error('The installed browser compiler predates the format-file fix. Rerun python3 scripts/prepare_compiler.py and deploy again.');
  const response=await fetch(new URL(FORMAT_NAME,base),options);
  if(!response.ok) throw new Error('The bundled LaTeX format is missing. Rerun python3 scripts/prepare_compiler.py and deploy again.');
  const format=new Uint8Array(await response.arrayBuffer());
  if(format.length!==manifest.format_size) throw new Error('The bundled LaTeX format is incomplete. Run the compiler installer and redeploy.');
  const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',format))].map(b=>b.toString(16).padStart(2,'0')).join('');
  if(hash!==manifest.sha256[FORMAT_NAME]) throw new Error('The bundled LaTeX format failed its integrity check. Run the compiler installer and redeploy.');
  let endpoint;
  const failures=[];
  for(const candidate of [...new Set([CONFIG.texliveEndpoint,...(CONFIG.texliveFallbackEndpoints||[])])]) {
    const probe=new AbortController();
    const stop=()=>probe.abort();
    signal.addEventListener('abort',stop,{once:true});
    const probeTimer=setTimeout(stop,10000);
    try {
      if(signal.aborted)throw new DOMException('Cancelled','AbortError');
      const base=new URL(candidate.endsWith('/')?candidate:candidate+'/');
      const url=new URL('pdftex/26/article.cls',base);
      const check=await fetch(url,{...options,signal:probe.signal});
      if(check.ok&&(await check.text()).includes('\\ProvidesClass')) {endpoint=base.href;break;}
      failures.push(candidate);
    } catch(error) {if(signal.aborted)throw error;failures.push(candidate);}
    finally {clearTimeout(probeTimer);signal.removeEventListener('abort',stop);}
  }
  if(!endpoint) throw new Error(`The LaTeX format is installed, but no configured TeX package service is reachable from this browser (${failures.join(', ')}). Check network/CORS access, or configure your own TeX package service in web/config.js.`);
  return {format,endpoint};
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
  update('Checking the bundled LaTeX format and package service…');
  const controller=new AbortController();
  cancelRequest=()=>controller.abort();
  const timer=setTimeout(()=>controller.abort(),CONFIG.timeoutMs);
  let runtime;
  try {runtime=await loadBrowserRuntime(controller.signal);}
  catch(error) {if(currentJob!==job)throw new Error('Compilation cancelled.');if(error.name==='AbortError')throw new Error('LaTeX setup timed out while downloading the format or checking package services. Check your network connection.');throw error;}
  finally {clearTimeout(timer);if(currentJob===job)cancelRequest=null;}
  if(currentJob!==job) throw new Error('Compilation cancelled.');
  update('Loading the browser LaTeX compiler…');
  const w=worker=new Worker(engineURL);
  try {
    const ready=await waitFor(w,d=>!!d.result,'Cannot load the LaTeX compiler. Check the installation and browser support.');
    if(ready.result!=='ok') throw new Error('The browser LaTeX compiler failed to start.');
    w.postMessage({cmd:'settexliveurl',url:runtime.endpoint});
    // FIFO worker messages ensure the format exists before either compilation.
    w.postMessage({cmd:'writefile',url:FORMAT_NAME,src:runtime.format});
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
