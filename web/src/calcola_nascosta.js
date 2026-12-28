// Citta' nascosta, il calcolo: si carica solo con ?nascosta=calcola, che apre strumenti/calcola_nascosta.mjs.
// Da ogni posto dove si puo' stare a piedi, quali pezzi della citta' (riquadro x materiale, le stesse mesh del sito) si vedono.
//   1. posti: i punti raggiungibili del borgo (trappole.js: strade, cortili, scale, mura, ponti, fossato) in celle di
//      CELLA m, a piani; fuori, tutto il terreno in celle di LARGA m
//   2. da PUNTI punti per cella la scheda grafica disegna la citta' nelle sei direzioni di un cubo, con un colore per
//      pezzo: i colori che si leggono sono i pezzi visibili. Vetri, tele al vento, foglie e acqua sono retinati (un pixel
//      si' e uno no, a caso): si vedono, e si vede anche cio' che hanno dietro (il vento li sposta). Il selciato, che il sito
//      disegna un po' in avanti, qui lo e' SPINTA volte di piu': trapela dal piede dei muri almeno quanto nel sito
//   3. margine: una cella vede anche tutto quello che vedono le celle attorno, fino a MARGINE celle (8 m nel borgo, 32 fuori)
import * as THREE from 'three';
import { cercaTrappole } from './trappole.js';

const CELLA = 4, LARGA = 16, FUORI = 175, LATO = 1024, MARGINE = 2, PUNTI = 8, SPINTA = 3;
const LEGGERI = /:(vetro|acqua|canne|foglie|fiori|vite|merci|juta|ferro|insegna|stendardo|tenda|telo_|festone|brace|tinta_unita)/;

export async function calcolaNascosta({ citta, renderer, partenza, occhi, suStato }) {
  const t0 = performance.now(), sec = () => ((performance.now() - t0) / 1000).toFixed(1) + ' s', pausa = () => new Promise((r) => setTimeout(r, 0));
  // --- pezzi: una geometria sola per i solidi e una per i leggeri, col numero del pezzo nei vertici
  const nomi = [...new Set(citta.riquadri.map((r) => r.m.name))], indice = new Map(nomi.map((n, i) => [n, i])), pezzi = nomi.length, s2 = new THREE.Scene();
  const mat = (spinta, leggero) => new THREE.ShaderMaterial({ side: THREE.DoubleSide, polygonOffset: spinta !== 0, polygonOffsetFactor: spinta * SPINTA, polygonOffsetUnits: spinta * SPINTA,
    vertexShader: 'attribute float aId; flat varying int vId; void main() { vId = int(aId + 0.5); gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0); }',
    fragmentShader: 'flat varying int vId; void main() { ' + (leggero ? 'if (fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233)) + float(vId) * 3.7) * 43758.5453) < 0.5) discard; ' : '') + 'gl_FragColor = vec4(float(vId & 255) / 255.0, float(vId >> 8) / 255.0, 0.0, 1.0); }' });
  const gruppi = new Map(); for (const { m } of citta.riquadri) { const l = LEGGERI.test(m.name), k = (l ? 'l' : 's') + (m.material.polygonOffset ? m.material.polygonOffsetFactor : 0) + ':' + m.userData.quadrante; (gruppi.get(k) || gruppi.set(k, []).get(k)).push(m); }
  let tri = 0;
  for (const [k, L] of gruppi) { const nv = L.reduce((s, m) => s + m.geometry.attributes.position.count, 0), ni = L.reduce((s, m) => s + m.geometry.index.count, 0), P = new Float32Array(nv * 3), D = new Uint16Array(nv), I = new Uint32Array(ni); let a = 0, b = 0;
    for (const m of L) { const p = m.geometry.attributes.position, x = m.geometry.index; P.set(p.array, a * 3); D.fill(indice.get(m.name) + 1, a, a + p.count); for (let i = 0; i < x.count; i++) I[b + i] = x.array[i] + a; a += p.count; b += x.count; }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('aId', new THREE.BufferAttribute(D, 1)); g.setIndex(new THREE.BufferAttribute(I, 1)); tri += ni / 3;
    const o = new THREE.Mesh(g, mat(parseInt(k.slice(1)), k[0] === 'l'));   // una per riquadro: in ogni direzione si disegnano solo i riquadri davanti
    g.computeBoundingSphere(); o.matrixAutoUpdate = false; o.renderOrder = k[0] === 'l' ? 1 : 0; s2.add(o); }
  // --- posti raggiungibili
  suStato(`pezzi ${pezzi}, triangoli ${Math.round(tri)}; cerco i posti raggiungibili`);
  const F = await cercaTrappole(citta.collisori, partenza, () => {}, true); if (F.errore) throw new Error(F.errore);
  const el = F.elenco, celle = [], colonna = new Map(), mucchi = new Map(), terreno = citta.collisori.find((g) => g.userData.materialeDi); suStato(`posti raggiungibili ${el.length / 3}, ${sec()}`);
  let seme = 7; const caso = () => { seme = (Math.imul(seme, 1664525) + 1013904223) >>> 0; return seme / 4294967296; };
  const giu = new THREE.Ray(new THREE.Vector3(), new THREE.Vector3(0, -1, 0)), suolo = (x, z) => { giu.origin.set(x, 300, z); return terreno.boundsTree.raycastFirst(giu, THREE.DoubleSide)?.point.y; };
  const punti = []; for (let i = 0; i < 1500; i++) { const k = 3 * Math.floor(caso() * el.length / 3); punti.push([el[k], el[k + 1], el[k + 2]]); }   // a caso, per la prova delle immagini
  while (punti.length < 1800) { const x = -250 + caso() * 540, z = -250 + caso() * 500; if (x > -110 && x < 144 && z > -108 && z < 105) continue; const y = suolo(x, z); if (y !== undefined) punti.push([x, y, z]); }
  const agg = (l, ix, iz, L) => { const y = L.map((p) => p[1]), c = { l, ix, iz, lo: Math.min(...y), hi: Math.max(...y), L, visti: new Uint8Array(pezzi + 1) }, k = l + ',' + ix + ',' + iz; celle.push(c); (colonna.get(k) || colonna.set(k, []).get(k)).push(c); };
  for (let i = 0; i < el.length; i += 3) { const k = Math.floor(el[i] / CELLA) + ',' + Math.floor(el[i + 2] / CELLA); (mucchi.get(k) || mucchi.set(k, []).get(k)).push([el[i], el[i + 1], el[i + 2]]); }
  for (const [k, L] of mucchi) { const [ix, iz] = k.split(',').map(Number); L.sort((p, q) => p[1] - q[1]); let g = []; for (const p of L) { if (g.length && p[1] - g.at(-1)[1] > 1.2) { agg(0, ix, iz, g); g = []; } g.push(p); } agg(0, ix, iz, g); }
  const bb = new THREE.Box3(); for (const r of citta.riquadri) bb.union(r.box);
  for (let ix = Math.floor((bb.min.x - FUORI) / LARGA); ix <= (bb.max.x + FUORI) / LARGA; ix++) for (let iz = Math.floor((bb.min.z - FUORI) / LARGA); iz <= (bb.max.z + FUORI) / LARGA; iz++) {
    const x0 = ix * LARGA, z0 = iz * LARGA; if (x0 > -106 && x0 + LARGA < 140 && z0 > -104 && z0 + LARGA < 101) continue;   // nell'area di trappole.js valgono solo i punti raggiungibili
    const L = []; for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) { const x = x0 + (i + 0.5) * 4, z = z0 + (j + 0.5) * 4, y = suolo(x, z); if (y !== undefined) L.push([x, y, z]); } if (L.length) agg(1, ix, iz, L); }
  // --- disegni: cubo in un'immagine 3 x 2; poi ogni pixel accende un punto nella tabella 'segni' (colonna = pezzo, riga =
  // cella), che si legge una volta sola alla fine: rileggere le immagini costava il doppio di tutto il resto
  const nitida = { magFilter: THREE.NearestFilter, minFilter: THREE.NearestFilter, generateMipmaps: false, depthBuffer: false }, rt = new THREE.WebGLRenderTarget(LATO * 3, LATO * 2, { ...nitida, depthBuffer: true }), segni = new THREE.WebGLRenderTarget(512, celle.length, nitida), cam = new THREE.PerspectiveCamera(90.6, 1, 0.1, 700);
  if (pezzi > 511 || celle.length > renderer.capabilities.maxTextureSize) throw new Error('tabella dei segni troppo piccola');
  const s3 = new THREE.Scene(), gp = new THREE.BufferGeometry(); gp.setDrawRange(0, LATO * LATO * 6);
  const accendi = new THREE.ShaderMaterial({ depthTest: false, depthWrite: false, uniforms: { uIm: { value: rt.texture }, uRiga: { value: 0 } },
    vertexShader: `uniform sampler2D uIm; uniform float uRiga; void main() { vec4 c = texelFetch(uIm, ivec2(gl_VertexID % ${LATO * 3}, gl_VertexID / ${LATO * 3}), 0); float id = floor(c.r * 255.0 + 0.5) + 256.0 * floor(c.g * 255.0 + 0.5);
      gl_PointSize = 1.0; gl_Position = id < 0.5 ? vec4(2.0, 2.0, 2.0, 1.0) : vec4((id + 0.5) / 256.0 - 1.0, (uRiga + 0.5) / ${(celle.length / 2).toFixed(1)} - 1.0, 0.0, 1.0); }`, fragmentShader: 'void main() { gl_FragColor = vec4(1.0); }' }), pt = new THREE.Points(gp, accendi); pt.frustumCulled = false; s3.add(pt);
  const prima = [renderer.toneMapping, renderer.shadowMap.enabled, renderer.autoClear]; renderer.toneMapping = THREE.NoToneMapping; renderer.shadowMap.enabled = false; renderer.autoClear = false; renderer.setClearColor(0, 0); renderer.setRenderTarget(segni); renderer.clear();
  let disegni = 0; const guarda = (p, riga) => { disegni++;
    cam.position.set(p[0], p[1] + occhi, p[2]); rt.viewport.set(0, 0, LATO * 3, LATO * 2); renderer.setRenderTarget(rt); renderer.clear();
    for (let k = 0; k < 6; k++) { cam.rotation.set(k > 3 ? (k * 2 - 9) * Math.PI / 2 : 0, k < 4 ? k * Math.PI / 2 : 0, 0, 'YXZ'); cam.updateMatrixWorld(); rt.viewport.set((k % 3) * LATO, Math.floor(k / 3) * LATO, LATO, LATO); renderer.setRenderTarget(rt); renderer.render(s2, cam); }
    accendi.uniforms.uRiga.value = riga; renderer.setRenderTarget(segni); renderer.render(s3, cam); };
  // punti di vista di una cella: i piu' lontani fra loro (prima il piu' vicino a un angolo), cosi' ci sono gli orli e gli angoli delle case
  const uno = new Uint8Array(4), d2 = (p, x, z) => (p[0] - x) ** 2 + (p[2] - z) ** 2;
  for (const [n, c] of celle.entries()) { const lato = c.l ? LARGA : CELLA, scelti = [c.L.reduce((m, q) => d2(q, c.ix * lato, c.iz * lato) < d2(m, c.ix * lato, c.iz * lato) ? q : m)], dist = c.L.map(() => 1e9);
    while (scelti.length < PUNTI) { const u = scelti.at(-1); let k = 0; c.L.forEach((q, i) => { dist[i] = Math.min(dist[i], d2(q, u[0], u[2])); if (dist[i] > dist[k]) k = i; }); if (dist[k] < 0.2) break; scelti.push(c.L[k]); }
    for (const p of scelti) guarda(p, n); if (n % 20 === 0) { renderer.readRenderTargetPixels(segni, 0, 0, 1, 1, uno); suStato(`cella ${n} di ${celle.length}, ${sec()}`); await pausa(); } }
  { const T = new Uint8Array(512 * celle.length * 4); renderer.readRenderTargetPixels(segni, 0, 0, 512, celle.length, T); celle.forEach((c, n) => { for (let p = 1; p <= pezzi; p++) if (T[(n * 512 + p) * 4]) c.visti[p] = 1; }); }
  renderer.setRenderTarget(null); [renderer.toneMapping, renderer.shadowMap.enabled, renderer.autoClear] = prima; rt.dispose(); segni.dispose();
  // --- margine e tabella degli insiemi (uguali = una volta sola)
  const insiemi = new Map(), righe = []; let somma = 0;
  for (const c of celle) { const u = new Uint8Array(Math.ceil(pezzi / 8)); for (let i = -MARGINE; i <= MARGINE; i++) for (let j = -MARGINE; j <= MARGINE; j++) for (const v of colonna.get(c.l + ',' + (c.ix + i) + ',' + (c.iz + j)) || []) if (v.lo < c.hi + 2.5 && v.hi > c.lo - 2.5) for (let p = 0; p < pezzi; p++) if (v.visti[p + 1]) u[p >> 3] |= 1 << (p & 7);
    const b = btoa(String.fromCharCode(...u)); if (!insiemi.has(b)) insiemi.set(b, insiemi.size); righe.push([c.l, c.ix, c.iz, +(c.lo - 0.7).toFixed(1), +(c.hi + 1.6).toFixed(1), insiemi.get(b)]); for (const x of u) for (let q = x; q; q &= q - 1) somma++; }
  suStato(`${celle.length} celle, ${disegni} giri, ${insiemi.size} insiemi, in media ${(somma / celle.length).toFixed(0)} pezzi visibili su ${pezzi}, ${sec()}`);
  return { dati: { riquadro: citta.riquadro, lati: [CELLA, LARGA], occhi, pezzi: nomi, insiemi: [...insiemi.keys()], celle: righe }, punti: punti.map((p) => p.map((v) => +v.toFixed(3))) };
}
