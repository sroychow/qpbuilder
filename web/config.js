// Public configuration. No secrets, API keys or question data belong here.
export const CONFIG = Object.freeze({
  compiler: 'browser', // 'browser' for GitHub Pages; 'server' for a separately hosted compiler
  serverEndpoint: '', // e.g. https://your-compiler.example/compile (optional backend/)
  // Browser mode uses only this site's bundled TeX files. No package service.
  timeoutMs: 120000
});
