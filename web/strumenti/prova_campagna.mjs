// Controllo della campagna, da rifare a ogni modifica: per ogni albero (anche quelli dentro le mura, che in piu' non devono
// avere foglie dentro le case), cespuglio, ciuffo, pagliaio ed edificio fuori dalle mura, in ogni versione di dettaglio (modello vicino, cartello lontano), distanza fra base e terreno; porte dei poderi a
// livello del suolo e raggiungibili a piedi dalla porta del borgo con la fisica vera del giocatore.
// Misura = parte bassa meno terreno, sul punto del piede dove il terreno e' piu' basso: positiva = sospeso.
// Uso (da web/, dopo npm run campagna): node strumenti/prova_campagna.mjs    (esce con 1 se qualcosa non va)
// Che vicino e lontano non compaiano mai insieme lo controlla prova_campagna_dettaglio.js, nel browser.
import * as THREE from 'three';
import { MeshBVH } from 'three-mesh-bvh';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { MeshoptDecoder } from 'meshoptimizer';
import sharp from 'sharp';
import fs from 'node:fs';
import { passoCapsula, FISICA } from '../src/giocatore.js';
const D = 'public/citta/campagna/', C = JSON.parse(fs.readFileSync(D + 'campagna.json', 'utf8')), TOLL = 0.005, V3 = THREE.Vector3; let male = 0;
await MeshoptDecoder.ready; const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.decoder': MeshoptDecoder });
const b = fs.readFileSync(D + 'terreno.bin'), ab = b.buffer.slice(b.byteOffset, b.byteOffset + b.length);
const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(ab, 0, C.vertici * 3), 3)); g.setIndex(new THREE.BufferAttribute(Uint32Array.from(new Uint16Array(ab, C.vertici * 36, C.indici)), 1));
g.boundsTree = new MeshBVH(g); g.computeBoundingBox(); const ray = new THREE.Ray(new V3(), new V3(0, -1, 0));
const terra = (x, z) => { ray.origin.set(x, 500, z); return g.boundsTree.raycastFirst(ray, THREE.DoubleSide)?.point.y ?? NaN; };
const righe = [], nota = (cosa, versione, d) => { d = d.filter((x) => !Number.isNaN(x)).sort((p, q) => p - q); if (!d.length) return; const so = d.filter((x) => x > TOLL).length; male += so; righe.push({ cosa, versione, quanti: d.length, 'piu\' interrato (m)': +d[0].toFixed(3), mediana: +d[d.length >> 1].toFixed(3), 'piu\' alto (m)': +d.at(-1).toFixed(3), sospesi: so }); };

// scala dei modelli vicini come la applica campagna.js
const PARI = Object.fromEntries([...fs.readFileSync('src/campagna.js', 'utf8').matchAll(/(\w+): \{ scala: \[([\d., ]+)\]/g)].map((m) => [m[1], m[2].split(',').map(Number)]));
const nodi = {}; for (const n of (await io.read(D + 'alberi.glb')).getRoot().listNodes()) if (n.getMesh()) nodi[n.getName()] = n;
const vertici = (n) => { const M = new THREE.Matrix4().fromArray(n.getWorldMatrix()), p = n.getMesh().listPrimitives()[0].getAttribute('POSITION'), e = [], o = []; for (let i = 0; i < p.getCount(); i++) o.push(new V3().fromArray(p.getElement(i, e)).applyMatrix4(M)); return o; };
const dentro = Object.entries(C.piante).flatMap(([v, L]) => L.filter((p) => !/^(ciuffo|siepe)/.test(v) && p[6]).map((p) => ({ v, p })));   // alberi dentro le mura: in fondo
delete C.piante.siepe_0;   // le siepi dei giardini stanno sul prato del borgo, a quota fissa
const lontano = {};   // sagoma del cartello di ogni specie: quota del piede, larghezza del tronco li', punti pieni della chioma
for (const [v, tutti] of Object.entries(C.piante)) { const L = v.startsWith('ciuffo') ? tutti : tutti.filter((p) => !p[6]);
  if (v.startsWith('ciuffo')) { nota(v, 'unica', L.map((p) => p[1] - terra(p[0], p[2]))); continue; }
  const s = PARI[v.split('_')[0]], tr = vertici(nodi[v + '_tronco']).map((w) => new V3(w.x * s[0], w.y * s[1], w.z * s[2])), y0 = Math.min(...tr.map((w) => w.y)), piede = tr.filter((w) => w.y < y0 + 0.03);
  nota(v, 'vicino', L.map((p) => { const c = Math.cos(p[3]), q = Math.sin(p[3]); return Math.max(...piede.map((w) => { const x = w.x * p[4], z = w.z * p[4]; return p[1] + w.y * p[5] - terra(p[0] + x * c + z * q, p[2] - x * q + z * c); })); }));
  // cartello: riga piu' bassa con del tronco nell'immagine, larghezza del tronco in quella riga (il cartello gira: tutte le direzioni)
  const { data, info } = await sharp(`_esportazione/campagna/sagome/${v}.png`).ensureAlpha().raw().toBuffer({ resolveWithObject: true }), W = info.width, H = info.height, d = C.alberi[v];
  let riga = -1, xs = []; for (let y = H - 1; y >= 0 && riga < 0; y--) { xs = []; for (let x = 0; x < W; x++) if (data[(y * W + x) * 4 + 3] > 110) xs.push(x); if (xs.length > 1) riga = y; }
  const sotto = (H - 1 - riga) / H * d.lato, lati = [Math.min(...xs), Math.max(...xs)].map((x) => (x / W - 0.5) * d.lato + d.cx);
  const pieni = []; for (let y = 6; y < H; y += 12) for (let x = 6; x < W; x += 12) if (data[(y * W + x) * 4 + 3] > 110) pieni.push([(x / W - 0.5) * d.lato + d.cx, (H - 1 - y) / H * d.lato]);
  lontano[v] = { sotto, lati, pieni };
  nota(v, 'lontano', L.map((p) => Math.max(...lati.flatMap((l) => [0, 1, 2, 3, 4, 5, 6, 7].map((k) => { const a = k * Math.PI / 4; return p[1] + sotto * p[5] - terra(p[0] + Math.cos(a) * l * p[4], p[2] + Math.sin(a) * l * p[4]); })))));
}
// poderi e pagliai: una versione sola a ogni distanza
const pezzi = {}; for (const n of (await io.read(D + 'case.glb')).getRoot().listNodes()) if (n.getMesh()) { const ind = n.getMesh().listPrimitives()[0].getIndices().getArray(), mt = n.getMesh().listPrimitives()[0].getAttribute('_MAT'), q = new THREE.BufferGeometry(), w = vertici(n), fili = C.materiali.findIndex((m) => m.nome === 'pagliaio_fili'); const I = []; for (let i = 0; i < ind.length; i += 3) if (mt.getElement(ind[i], [])[0] !== fili) I.push(ind[i], ind[i + 1], ind[i + 2]);
  q.setAttribute('position', new THREE.Float32BufferAttribute(w.flatMap((p) => [p.x, p.y, p.z]), 3)); q.setIndex(I); q.boundsTree = new MeshBVH(q); q.computeBoundingBox(); pezzi[n.getName()] = { geo: q, v: w }; }
nota('pagliaio', 'unica', C.pagliai.map(([x, z, r]) => { const w = pezzi.Campagna_pagliai.v.filter((p) => Math.hypot(p.x - x, p.z - z) < r * 1.2), y = Math.min(...w.map((p) => p.y)); return Math.max(...w.filter((p) => p.y < y + 0.02).map((p) => p.y - terra(p.x, p.z))); }));
const porte = []; const giro = (x, z, r) => [0, 1, 2, 3, 4, 5, 6, 7].map((k) => terra(x + Math.cos(k * 0.785) * r, z + Math.sin(k * 0.785) * r));
for (const e of C.edifici) { nota(e.nome, 'unica', e.impronta.map(([x, z]) => e.quota - terra(x, z)));
  // porte: il suolo davanti e attorno alla soglia non deve coprirla (interrata) ne' stare molto piu' in basso (sospesa)
  for (const [x, z, q, m] of e.porte) { const t = [terra(x, z), ...giro(x, z, m), ...giro(x, z, 1.6)], i = Math.max(...t) - q, s = q - Math.min(...t), ok = i < 0.03 && s < 0.03; male += !ok; porte.push({ podere: e.nome.slice(-1), porta: `${x}; ${-z}`, 'interrata (m)': +i.toFixed(3), 'sospesa (m)': +s.toFixed(3), esito: ok ? 'ok' : 'NO' }); } }
console.table(righe);

// ---- a piedi: dalla porta del borgo, lungo la strada e il sentiero, fino a ogni porta dei poderi
const vie = C.edifici.map((e, n) => { const [cx, cy, ang] = e.centro, a = ang * Math.PI / 180, M = (x, y) => [cx + Math.cos(a) * x - Math.sin(a) * y, cy + Math.sin(a) * x + Math.cos(a) * y];
  return { e, tratta: e.percorso, porte: e.porte.map(([x, z, , m]) => { const dx = x - cx, dy = -z - cy, lx = Math.cos(a) * dx + Math.sin(a) * dy, ly = -Math.sin(a) * dx + Math.cos(a) * dy;
    if (n === 1) return lx > 12 ? [M(0, 0), M(7.5, 4.0), M(7.6, 6.2), M(17.4, 6.2), M(17.4, ly), M(lx + 0.6, ly)] : ly > 9 ? [M(0, 0), M(7.5, 4.0), M(7.6, 13.8), M(lx, 13.8), M(lx, ly + 0.6)] : lx > 7 ? [M(0, 0), M(5, ly), M(lx - 0.6, ly)] : [M(0, 0), M(lx, 2.0), M(lx, ly - 0.6)];   // podere sud: casa a destra, fienile in fondo
    return ly > 8 ? [M(0, 0), M(5.5, 1.5), M(9.0, 4.2), M(9.0, 13.4), M(lx, 13.4), M(lx, ly + 0.5)] : m > 1 ? [M(0, 0), M(8, ly), M(lx - 0.6, ly)] : [M(0, 0), M(lx, 1.5), M(lx, ly - 0.6)]; }) }; });
const vicini = vie.flatMap((v) => v.tratta), tri = [], triAlberi = [], R = 9;
for (const z of JSON.parse(fs.readFileSync('public/citta/citta.json', 'utf8')).zone) for (const n of (await io.read('public/citta/' + z.file)).getRoot().listNodes()) { if (!n.getMesh()) continue; const M = new THREE.Matrix4().fromArray(n.getWorldMatrix()), e = [];
  for (const p of n.getMesh().listPrimitives()) { if (/^(acqua_fossato|canne|merci_(vicino|lontano|orto))/.test(p.getMaterial()?.getName() || '')) continue; const P = p.getAttribute('POSITION'), I = p.getIndices().getArray(), W = []; for (let i = 0; i < P.getCount(); i++) W.push(new V3().fromArray(P.getElement(i, e)).applyMatrix4(M));
    for (let i = 0; i < I.length; i += 3) { const t = [W[I[i]], W[I[i + 1]], W[I[i + 2]]], x0 = Math.min(...t.map((q) => q.x)), x1 = Math.max(...t.map((q) => q.x)), y0 = Math.min(...t.map((q) => -q.z)), y1 = Math.max(...t.map((q) => -q.z)); if (vicini.some(([x, y]) => x1 > x - 6 && x0 < x + 6 && y1 > y - 6 && y0 < y + 6)) for (const q of t) tri.push(q.x, q.y, q.z);
      if (dentro.some(({ p: [x, , z] }) => x1 > x - R && x0 < x + R && y1 > -z - R && y0 < -z + R)) for (const q of t) triAlberi.push(q.x, q.y, q.z); } } }
const borgo = new THREE.BufferGeometry(); borgo.setAttribute('position', new THREE.Float32BufferAttribute(tri, 3)); borgo.boundsTree = new MeshBVH(borgo); borgo.computeBoundingBox();
// ---- alberi dentro le mura: piede sul suolo del borgo, e nessuna foglia dentro (o dietro) un muro: raggi dal tronco alle foglie
{ const a = new THREE.BufferGeometry(); a.setAttribute('position', new THREE.Float32BufferAttribute(triAlberi, 3)); a.boundsTree = new MeshBVH(a); const r = new THREE.Ray(), righeA = [];
  const suolo = (x, z) => { r.origin.set(x, 0.5, z); r.direction.set(0, -1, 0); return a.boundsTree.raycastFirst(r, THREE.DoubleSide)?.point.y ?? NaN; };
  const muro = (p, x, y, z) => { const l = Math.hypot(x, z); if (l < 0.2) return false; r.origin.set(p[0], y, p[2]); r.direction.set(x / l, 0, z / l); const h = a.boundsTree.raycastFirst(r, THREE.DoubleSide); return !!h && h.distance < l; };
  for (const { v, p } of dentro) { const s = PARI[v.split('_')[0]], c = Math.cos(p[3]), q = Math.sin(p[3]), gira = (w) => [(w.x * c + w.z * q) * s[0] * p[4], p[1] + w.y * s[1] * p[5], (-w.x * q + w.z * c) * s[2] * p[4]];
    const tr = vertici(nodi[v + '_tronco']), y0 = Math.min(...tr.map((w) => w.y)), alto = Math.max(...tr.filter((w) => w.y < y0 + 0.03).map((w) => { const [x, y, z] = gira(w); return y - suolo(p[0] + x, p[2] + z); }));
    const ch = vertici(nodi[v + '_chioma']); let n = 0; for (let i = 0; i < ch.length; i += 4) { const w = ch[i].clone().add(ch[i + 1]).add(ch[i + 2]).add(ch[i + 3]).divideScalar(4), [x, y, z] = gira(w); if (muro(p, x, y, z)) n++; }
    const L = lontano[v]; let piu = 0; for (let k = 0; k < 16; k++) { const an = k * Math.PI / 8; let m = 0; for (const [x, y] of L.pieni) if (muro(p, Math.cos(an) * x * p[4], p[1] + y * p[5], Math.sin(an) * x * p[4])) m++; piu = Math.max(piu, m / L.pieni.length); }
    const altoL = p[1] + L.sotto * p[5] - suolo(p[0], p[2]), ok = alto <= TOLL && altoL <= TOLL && n === 0 && piu < 0.03; male += !ok;
    righeA.push({ albero: v, posto: `${p[0]}; ${-p[2]}`, scala: p[4], 'piede vicino (m)': +alto.toFixed(3), 'piede lontano (m)': +altoL.toFixed(3), 'ciuffi nelle case': n, 'sagoma nelle case %': +(100 * piu).toFixed(1), esito: ok ? 'ok' : 'NO' }); }
  console.table(righeA); }
const solidi = [borgo, g, ...Object.values(pezzi).map((p) => p.geo)], ALTO = 1.7;
function cammina(punti, z0) { const st = { pos: new V3(punti[0][0], z0 + ALTO + 0.1, -punti[0][1]), vel: new V3(), aTerra: false, segmento: new THREE.Line3(new V3(), new V3(0, -(ALTO - FISICA.RAGGIO), 0)) }, ult = st.pos.clone(); let k = 1, fermo = 0, m = 0;
  for (let f = 0; k < punti.length && fermo < 3 && f < 40000; f++) { const d = new V3(punti[k][0] - st.pos.x, 0, -punti[k][1] - st.pos.z); if (d.length() < 0.35) { k++; continue; }
    const mo = d.normalize().multiplyScalar(FISICA.VELOCITA), pr = st.pos.clone(); for (let i = 0; i < 4; i++) passoCapsula(st, mo, 1 / 240, solidi); m += Math.hypot(st.pos.x - pr.x, st.pos.z - pr.z); if (f % 60 === 59) { fermo = st.pos.distanceTo(ult) < 0.1 ? fermo + 1 : 0; ult.copy(st.pos); } }
  return { ok: k >= punti.length, metri: Math.round(m), fine: st.pos, piedi: st.pos.y - ALTO }; }
for (const v of vie) { const r = cammina(v.tratta, 0.1); male += !r.ok; console.log(v.e.nome, 'dalla porta del borgo all\'aia:', r.ok ? 'arriva' : 'NON ARRIVA', r.metri, 'm, fine', r.fine.x.toFixed(1), (-r.fine.z).toFixed(1));
  v.porte.forEach((p, i) => { const q = cammina(p, v.e.quota), ok = q.ok && Math.abs(q.piedi - v.e.quota) < 0.35; male += !ok; const riga = porte.filter((x) => x.podere === v.e.nome.slice(-1))[i]; riga['a piedi'] = ok ? 'arriva' : `NO (${q.fine.x.toFixed(1)}; ${(-q.fine.z).toFixed(1)})`; riga.piedi = +(q.piedi - v.e.quota).toFixed(2); }); }
console.table(porte); console.log(male ? `CAMPAGNA: ${male} PROBLEMI` : 'CAMPAGNA: tutto appoggiato, porte libere'); process.exit(male ? 1 : 0);
