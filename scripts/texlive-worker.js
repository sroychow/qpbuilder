/* UPES local TeX runtime adapter. Prepended by prepare_compiler.py.
 * All resources are content-addressed static files on this site's origin.
 * No request is sent to a package service, and no browser storage is used.
 */
importScripts('../texlive/manifest.js');
if (!self.QP_TEX_RUNTIME || self.QP_TEX_RUNTIME.version !== 2) {
  throw new Error('The bundled TeX runtime is missing or incompatible.');
}
var qpLoadedFiles = Object.create(null);
var qpExtensions = {3:['.tfm'],4:['.afm'],10:['.fmt'],11:['.map'],25:['.png','.jpg','.pdf'],26:['.tex'],30:['.pro'],32:['.pfb','.pfa','.t1'],33:['.vf'],44:['.enc']};
function qpCString(value) {
  if (typeof stringToNewUTF8 === 'function') return stringToNewUTF8(value);
  if (typeof allocateUTF8 === 'function') return allocateUTF8(value);
  var length = lengthBytesUTF8(value) + 1;
  var pointer = _malloc(length);
  stringToUTF8(value, pointer, length);
  return pointer;
}
function qpFindFile(nameptr, format) {
  var requested = UTF8ToString(nameptr);
  if (!requested || requested.indexOf('\0') >= 0 || requested.split(/[\\/]/).indexOf('..') >= 0) return 0;
  var local = requested.startsWith(WORKROOT + '/') ? requested : WORKROOT + '/' + requested;
  // Main document, figures and preloaded format are private to this worker.
  if ((!requested.startsWith('/') || requested.startsWith(WORKROOT + '/')) && FS.analyzePath(local).exists) return qpCString(local);
  var names = [requested];
  var extensions = qpExtensions[format] || [];
  for (var i=0; i<extensions.length; i++) names.push(requested + extensions[i]);
  var resource;
  for (var j=0; j<names.length; j++) {
    if (Object.prototype.hasOwnProperty.call(self.QP_TEX_RUNTIME.files,names[j])) {resource=self.QP_TEX_RUNTIME.files[names[j]];break;}
  }
  if (!resource || !/^files\/[a-f0-9]{64}$/.test(resource)) return 0;
  var suffix = /\.[A-Za-z0-9]{1,12}$/.exec(names[j]);
  var savePath = qpLoadedFiles[resource] || '/qptex/' + resource.slice(6) + (suffix?suffix[0]:'');
  if (!qpLoadedFiles[resource]) {
    var base = new URL('../texlive/',self.location.href);
    var url = new URL(resource,base);
    if (url.origin !== self.location.origin || !url.href.startsWith(base.href)) return 0;
    var request = new XMLHttpRequest();
    try {
      request.open('GET',url.href,false);
      request.responseType='arraybuffer';
      request.send(null);
      if(request.status!==200 || !request.response) throw new Error('HTTP '+request.status);
      try {FS.mkdir('/qptex');} catch(error) {if(!FS.analyzePath('/qptex').exists)throw error;}
      FS.writeFile(savePath,new Uint8Array(request.response));
      qpLoadedFiles[resource]=savePath;
    } catch(error) {
      self.postMessage({cmd:'qp-resource-error',name:requested,message:'Could not load a bundled TeX file: '+requested});
      return 0;
    }
  }
  return qpCString(savePath);
}
