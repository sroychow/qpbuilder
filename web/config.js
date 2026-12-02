// Public configuration. No secrets, API keys or question data belong here.
export const CONFIG = Object.freeze({
  compiler: 'browser', // 'browser' for GitHub Pages; 'server' for a separately hosted compiler
  serverEndpoint: '', // e.g. https://your-compiler.example/compile (optional backend/)
  // Only packages/fonts use this service. The LaTeX format is bundled locally.
  texliveEndpoint: 'https://texlive2.swiftlatex.com/',
  texliveFallbackEndpoints: ['https://texlive.swiftlatex.com/'],
  timeoutMs: 120000
});
