// Citta' nascosta: scrive public/citta/nascosta.json, i pezzi della citta' che si vedono da ogni posto dove si puo' camminare.
// Gira da solo alla fine di "npm run campagna"; a mano: npm run nascosta. Il calcolo e' in src/calcola_nascosta.js: qui si
// apre il sito (server di Vite solo su questo PC) in un Edge o Chrome invisibile, perche' lavora la scheda grafica.
// Se la citta' non e' cambiata non rifa' niente. Se qualcosa va storto il file non c'e' e il sito disegna tutto.
import { createServer } from 'vite';
import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const D = 'public/citta/', FILE = D + 'nascosta.json', h = createHash('sha1');
for (const f of [...['centro', 'nord', 'sud', 'est', 'ovest'].flatMap((z) => [z + '.gltf', z + '.bin']), 'citta.json', 'campagna/terreno.bin', 'campagna/case.glb']) h.update(fs.readFileSync(D + f));
for (const f of ['src/calcola_nascosta.js', 'src/trappole.js']) h.update(fs.readFileSync(f));
const firma = h.digest('hex');
if (fs.existsSync(FILE) && JSON.parse(fs.readFileSync(FILE, 'utf8')).firma === firma) { console.log('nascosta.json: gia\' a posto, la citta\' non e\' cambiata'); process.exit(0); }
fs.rmSync(FILE, { force: true });
const browser = [process.env.BROWSER_NASCOSTA, 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', 'C:/Program Files/Google/Chrome/Application/chrome.exe'].find((f) => f && fs.existsSync(f));
if (!browser) { console.error('citta\' nascosta: serve Edge o Chrome'); process.exit(1); }
const server = await createServer({ logLevel: 'error', server: { host: '127.0.0.1', port: 5199, hmr: false, watch: null } }); await server.listen();
const porta = server.httpServer.address().port, profilo = fs.mkdtempSync(path.join(os.tmpdir(), 'nascosta-'));
const proc = spawn(browser, ['--headless=new', '--remote-debugging-port=0', '--user-data-dir=' + profilo, '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--mute-audio', '--window-size=800,400', '--force_high_performance_gpu', 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
let uscita = 1;
try {
  const ws = await new Promise((ok, ko) => { let t = ''; proc.stderr.on('data', (d) => { t += d; const m = /ws:\/\/\S+/.exec(t); if (m) ok(m[0]); }); proc.on('exit', () => ko(new Error('il browser si e\' chiuso'))); setTimeout(() => ko(new Error('il browser non risponde')), 30000); });
  const p = (await (await fetch(`http://127.0.0.1:${new URL(ws).port}/json/list`)).json()).find((x) => x.type === 'page'), s = new WebSocket(p.webSocketDebuggerUrl); await new Promise((ok, ko) => { s.onopen = ok; s.onerror = ko; });
  let id = 0; const attese = new Map(), manda = (method, params = {}) => new Promise((ok) => { attese.set(++id, ok); s.send(JSON.stringify({ id, method, params })); });
  s.onmessage = ({ data }) => { const m = JSON.parse(data); if (m.id) { attese.get(m.id)(m.result); attese.delete(m.id); } else if (m.method === 'Runtime.exceptionThrown') console.error('pagina:', m.params.exceptionDetails.exception?.description?.slice(0, 400)); };
  const valuta = async (e) => (await manda('Runtime.evaluate', { expression: e, returnByValue: true })).result?.value;
  await manda('Runtime.enable'); await manda('Page.navigate', { url: `http://127.0.0.1:${porta}/?bench&audio=0&q=telefono&nascosta=calcola` });
  let detto = '', fermo = 0; for (;;) { await new Promise((r) => setTimeout(r, 1000)); const x = await valuta('window.__calcolo && { gpu: window.__calcolo.gpu, stato: window.__calcolo.stato, errore: window.__calcolo.errore, fatto: !!window.__calcolo.esito }');
    if (x?.errore) throw new Error(x.errore); if (x && x.stato !== detto) { if (!detto) console.log('scheda grafica:', x.gpu); if (!/^cella/.test(x.stato)) console.log(x.stato); detto = x.stato; fermo = 0; } else if (++fermo > 180) throw new Error('nessun progresso da 3 minuti'); if (x?.fatto) break; }
  if (/swiftshader|basic render/i.test(await valuta('window.__calcolo.gpu'))) throw new Error('senza scheda grafica: calcolo non affidabile');
  const { dati, punti } = JSON.parse(await valuta('JSON.stringify(window.__calcolo.esito)'));
  fs.writeFileSync(FILE, JSON.stringify({ firma, ...dati })); fs.writeFileSync('_esportazione/punti_nascosta.json', JSON.stringify(punti)); console.log(`nascosta.json: ${(fs.statSync(FILE).size / 1024).toFixed(0)} KB`); uscita = 0;
  await manda('Browser.close').catch(() => {}); s.close();
} catch (e) { console.error('citta\' nascosta NON calcolata, il sito disegnera\' tutto:', e.message); proc.kill(); }
await server.close(); await new Promise((r) => { if (proc.exitCode !== null) r(); else { proc.on('exit', r); setTimeout(r, 5000); } });
try { fs.rmSync(profilo, { recursive: true, force: true, maxRetries: 5, retryDelay: 300 }); } catch { /* cartella temporanea ancora occupata */ }
process.exit(uscita);
