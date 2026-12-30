import fs from 'node:fs'; import path from 'node:path';
// file di public/ che il sito non usa piu': restano sul disco ma non entrano nella build (30/12/2026: vecchi manichini MPFB)
const FUORI = [['persone', /_mpfb_.*\.glb$/]];
let dove = '';
const senzaVecchi = { name: 'senza-vecchi', apply: 'build', configResolved(c) { dove = path.resolve(c.root, c.build.outDir); },
  closeBundle() { for (const [d, re] of FUORI) { const q = path.join(dove, d); if (fs.existsSync(q)) for (const f of fs.readdirSync(q)) if (re.test(f)) fs.rmSync(path.join(q, f)); } } };
// base relativa: il sito funziona anche in una sottocartella (GitHub Pages) o su Netlify
export default { base: './', build: { chunkSizeWarningLimit: 1500 }, plugins: [senzaVecchi] };
