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
  if(manifest.bootstrap_version!==2||manifest.format_origin!=='built-with-bundled-texlive'||!manifest.sha256?.[FORMAT_NAME]||!manifest.format_size) throw new Error('The browser runtime is incomplete or outdated. Run scripts/prepare_compiler.py and scripts/build_browser_format.py, then deploy again.');
  const response=await fetch(new URL(FORMAT_NAME,base),options);
  if(!response.ok) throw new Error('The bundled LaTeX format is missing. Rerun python3 scripts/prepare_compiler.py and deploy again.');
  const format=new Uint8Array(await response.arrayBuffer());
  if(format.length!==manifest.format_size) throw new Error('The bundled LaTeX format is incomplete. Run the compiler installer and redeploy.');
  const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',format))].map(b=>b.toString(16).padStart(2,'0')).join('');
  if(hash!==manifest.sha256[FORMAT_NAME]) throw new Error('The bundled LaTeX format failed its integrity check. Run the compiler installer and redeploy.');
  const runtimeBase=new URL('../texlive/',base);
  const metadataResponse=await fetch(new URL('manifest.json',runtimeBase),options);
  if(!metadataResponse.ok)throw new Error('The bundled TeX packages are missing. Run the updated deployment workflow.');
  const runtimeBytes=new Uint8Array(await metadataResponse.arrayBuffer());
  const runtimeHash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',runtimeBytes))].map(b=>b.toString(16).padStart(2,'0')).join('');
  if(runtimeHash!==manifest.runtime_manifest_sha256)throw new Error('The engine and bundled TeX packages are from different builds. Deploy the whole web directory together.');
  const runtime=JSON.parse(new TextDecoder().decode(runtimeBytes));
  if(runtime.version!==2||!/^files\/[a-f0-9]{64}$/.test(runtime.files?.['article.cls']||''))throw new Error('The bundled TeX package index is invalid. Rebuild the compiler assets.');
  const article=await fetch(new URL(runtime.files['article.cls'],runtimeBase),options);
  if(!article.ok||!(await article.text()).includes('\\ProvidesClass'))throw new Error('A required bundled TeX file is missing from this deployment. Rebuild and deploy all of web/.');
  return {format};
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
  update('Loading the bundled LaTeX format and packages…');
  const controller=new AbortController();
  cancelRequest=()=>controller.abort();
  const timer=setTimeout(()=>controller.abort(),CONFIG.timeoutMs);
  let runtime;
  try {runtime=await loadBrowserRuntime(controller.signal);}
  catch(error) {if(currentJob!==job)throw new Error('Compilation cancelled.');if(error.name==='AbortError')throw new Error('LaTeX setup timed out while loading this site’s compiler files. Check your network connection.');throw error;}
  finally {clearTimeout(timer);if(currentJob===job)cancelRequest=null;}
  if(currentJob!==job) throw new Error('Compilation cancelled.');
  update('Loading the browser LaTeX compiler…');
  const w=worker=new Worker(engineURL);
  try {
    const ready=await waitFor(w,d=>!!d.result,'Cannot load the LaTeX compiler. Check the installation and browser support.');
    if(ready.result!=='ok') throw new Error('The browser LaTeX compiler failed to start.');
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
