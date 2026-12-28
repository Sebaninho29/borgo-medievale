// Salita del gradino: prove con la fisica vera del giocatore (passoCapsula di web/src/giocatore.js) sulla geometria
// del sito compresso (web/public/citta). Scale delle mura (alzate 0,296 m) da salire fino al camminamento; ostacoli
// che NON si devono scavalcare: casse (0,50 m), vera del pozzo (1,15 m), abbeveratoio (0,65), panca (0,50),
// steccato dell'orto; per controllo anche la scala della torre (alzate 0,20 m), gia' percorribile.
// Uso (da web/, dopo npm run citta): node strumenti/prova_gradino.mjs
import * as THREE from 'three';
import { MeshBVH } from 'three-mesh-bvh';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { MeshoptDecoder } from 'meshoptimizer';
import fs from 'node:fs';
import { passoCapsula, FISICA } from '../src/giocatore.js';

// scale delle mura: piede, cima (lungo la scala) e verso l'interno (calcolati come in mura() del generatore)
const SCALE = [
  ['mura 0', [-40.08, 82.7], [-29.62, 83.55], [0.081, -0.997]],
  ['mura 2', [57.78, 73.14], [67.37, 68.87], [-0.407, -0.914]],
  ['mura 6', [88.33, -54.28], [80.52, -61.3], [-0.668, 0.744]],
  ['mura 10', [-79.05, -37.1], [-81.94, -27.0], [0.961, 0.275]],
  ['mura 12', [-75.64, 67.06], [-67.75, 73.99], [0.66, -0.751]],
];
const P = (x, y) => [x, y];
const prove = [];   // [nome, punti, quota di partenza dei piedi, tipo: 'sale' (attesa quota finale) o 'ferma' (quota max)]
for (const [n, a, b, inn] of SCALE) {
  const e = [b[0] - a[0], b[1] - a[1]], L = Math.hypot(...e); e[0] /= L; e[1] /= L;
  const prima = P(a[0] - e[0] * 2.5, a[1] - e[1] * 2.5);
  const cima = P(b[0] - e[0] * 0.2, b[1] - e[1] * 0.2), ronda = P(cima[0] - inn[0] * 1.85, cima[1] - inn[1] * 1.85);
  prove.push([`scala delle ${n}: sale`, [prima, P(a[0] + e[0] * 0.3, a[1] + e[1] * 0.3), cima, ronda], 0, 'sale', 7.4]);
  prove.push([`scala delle ${n}: scende`, [ronda, cima, P(a[0] + e[0] * 0.3, a[1] + e[1] * 0.3), prima], 7.4, 'sale', 0.0]);
}
// casse della Casa del Mercante (cima 0,50 m, centri y 12,35, lato sud a y 12,1): si cammina contro da sud
for (const x of [56.44, 57.25, 58.05, 58.87]) prove.push([`cassa (${x}; 12,35)`, [P(x, 9.8), P(x, 13.5)], 0, 'ferma', 0.25]);
// pozzo degli artigiani (17; -41,5): gradino ottagonale 0,18 m, vera 1,15 m; abbeveratoio a est (x +1,9..2,5,
// 0,65 m), panca a ovest (x -2,6..-2,25, seduta 0,50 m)
const PZ = [17.0, -41.5];
for (const [nome, ang] of [['nord', 90], ['sud', 270], ['nord-est', 45], ['sud-ovest', 225]]) {
  const r = ang * Math.PI / 180;
  prove.push([`vera del pozzo da ${nome}`, [P(PZ[0] + Math.cos(r) * 3.2, PZ[1] + Math.sin(r) * 3.2), P(PZ[0], PZ[1])], 0, 'ferma', 0.25]);
}
prove.push(['abbeveratoio del pozzo da sud', [P(19.2, -44.6), P(19.2, -41.6)], 0, 'ferma', 0.25]);
prove.push(['abbeveratoio del pozzo da nord', [P(19.2, -38.4), P(19.2, -41.6)], 0, 'ferma', 0.25]);
prove.push(['panca del pozzo', [P(PZ[0] - 4.2, PZ[1]), P(PZ[0] - 1.8, PZ[1])], 0, 'ferma', 0.25]);
// steccato dell'orto (82,05..85,91; -34,15..-30,62), lato est, lontano dal cancelletto
prove.push(['steccato dell\'orto (lato sud)', [P(82.6, -36.6), P(82.6, -32.4)], 0, 'ferma', 0.25]);
prove.push(['steccato dell\'orto (lato nord)', [P(84.6, -28.2), P(84.6, -32.4)], 0, 'ferma', 0.25]);
prove.push(['steccato dell\'orto (lato ovest)', [P(79.4, -31.6), P(84.0, -31.6)], 0, 'ferma', 0.25]);
for (const x of [66.05, 66.85, 67.65]) prove.push([`cassa singola (${x}; 16,25)`, [P(x, 13.7), P(x, 17.5)], 0, 'ferma', 0.25]);
// cordoli (cima 7-9 cm sopra il suolo) da scavalcare camminando: confine Mercanti / Borgo popolare, lastricato a nord,
// terra battuta a sud
for (const x of [78.0, 80.0]) {
  prove.push([`cordolo (${x}; -24) verso la terra`, [P(x, -21.5), P(x, -27.0)], 0, 'sale', 0.02]);
  prove.push([`cordolo (${x}; -24) verso il lastricato`, [P(x, -27.0), P(x, -21.5)], 0, 'sale', 0.02]);
}
// fossato con l'acqua (fondo a -1,4 m, pelo a -0,9: ci si cammina, acqua e canne non fermano): dalla campagna si
// scende sul fondo e si risale sulla fascia fra mura e fossato, e viceversa, a meta' di tre tratti di mura (lontano
// da torri e ponti). Punti a d m dall'asse delle mura, verso l'esterno
const TRATTI_FOSSATO = [['sud-est', [101.0, -45.4], [70.7, -72.6]], ['nord', [-10.1, 87.0], [40.4, 82.9]], ['ovest', [-88.7, -10.1], [-85.8, 60.6]]];
for (const [n, a, b] of TRATTI_FOSSATO) {
  const m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], t = [b[0] - a[0], b[1] - a[1]], L = Math.hypot(...t);
  let o = [-t[1] / L, t[0] / L]; if (o[0] * m[0] + o[1] * m[1] < 0) o = [-o[0], -o[1]];
  const Pd = (d) => P(m[0] + o[0] * d, m[1] + o[1] * d);
  prove.push([`fossato ${n}: dalla campagna nell'acqua`, [Pd(17), Pd(8.5)], 0, 'sale', -1.4]);
  prove.push([`fossato ${n}: attraversa verso le mura`, [Pd(17), Pd(8.5), Pd(3.0)], 0, 'sale', 0.0]);
  prove.push([`fossato ${n}: attraversa verso la campagna`, [Pd(3.0), Pd(8.5), Pd(17)], 0, 'sale', 0.0]);
}
// scale gia' percorribili: torre dei nobili (alzate 0,20 m) fino alla porta
prove.push(['scala della torre (0,20 m)', [P(-42.13, 5.0), P(-42.13, 2.6), P(-42.13, 0.45), P(-44.6, 0.45), P(-45.25, 0.45), P(-45.25, 0.2)], 0, 'sale', 3.2]);

await MeshoptDecoder.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.decoder': MeshoptDecoder });
const centri = prove.flatMap(([, p]) => p);
// triangolo vicino a un punto di prova se il suo ingombro (x, y di Blender) arriva entro 6 m: con il solo controllo dei
// vertici i triangoli grandi della campagna (lati di decine di metri) restavano fuori e il giocatore cadeva nel vuoto
const vicino = (x0, x1, y0, y1) => centri.some(([cx, cy]) => x1 > cx - 6 && x0 < cx + 6 && y1 > cy - 6 && y0 < cy + 6);
const tri = [];
const dati = JSON.parse(fs.readFileSync('public/citta/citta.json', 'utf8'));
for (const z of dati.zone) {
  const doc = await io.read('public/citta/' + z.file);
  for (const nodo of doc.getRoot().listNodes()) {
    const mesh = nodo.getMesh(); if (!mesh) continue;
    const M = new THREE.Matrix4().fromArray(nodo.getWorldMatrix());
    for (const p of mesh.listPrimitives()) {
      if (/^(acqua_fossato|canne)/.test(p.getMaterial()?.getName() || '')) continue;   // come NON_SOLIDI in citta.js
      const pos = p.getAttribute('POSITION'); const ind = p.getIndices();
      const n = ind ? ind.getCount() : pos.getCount();
      const v = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()], e = [0, 0, 0];
      for (let i = 0; i < n; i += 3) {
        for (let k = 0; k < 3; k++) {
          const q = ind ? ind.getScalar(i + k) : i + k; pos.getElement(q, e); v[k].fromArray(e).applyMatrix4(M);
        }
        const xs = v.map((w) => w.x), ys = v.map((w) => -w.z);
        if (vicino(Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys))) for (const w of v) tri.push(w.x, w.y, w.z);
      }
    }
  }
}
{   // terreno della campagna: file a parte (campagna/terreno.bin, gia' in coordinate three)
  const C = JSON.parse(fs.readFileSync('public/citta/campagna/campagna.json', 'utf8')), b = fs.readFileSync('public/citta/campagna/terreno.bin'), ab = b.buffer.slice(b.byteOffset, b.byteOffset + b.length);
  const V = new Float32Array(ab, 0, C.vertici * 3), I = new Uint16Array(ab, C.vertici * 36, C.indici);
  for (let i = 0; i < I.length; i += 3) {
    const w = [0, 1, 2].map((k) => [V[3 * I[i + k]], V[3 * I[i + k] + 1], V[3 * I[i + k] + 2]]), xs = w.map((q) => q[0]), ys = w.map((q) => -q[2]);
    if (vicino(Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys))) for (const q of w) tri.push(...q);
  }
}
const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(tri, 3));
geo.boundsTree = new MeshBVH(geo); geo.computeBoundingBox();
console.log('triangoli vicini ai punti di prova:', tri.length / 9, '- salita del gradino:', FISICA.GRADINO ?? 'assente');

const ALTO = 1.7, R = FISICA.RAGGIO;
function prova(nome, punti, z0, tipo, attesa, v) {
  const stato = { pos: new THREE.Vector3(punti[0][0], z0 + ALTO + 0.05, -punti[0][1]), vel: new THREE.Vector3(), aTerra: false,
    segmento: new THREE.Line3(new THREE.Vector3(), new THREE.Vector3(0, -(ALTO - R), 0)) };
  let k = 1, piedi = -1e9, fermo = 0, ultimo = stato.pos.clone(), t = 0;
  for (let f = 0; f < 60 * 25 && k < punti.length; f++, t += 1 / 60) {
    const d = new THREE.Vector3(punti[k][0] - stato.pos.x, 0, -punti[k][1] - stato.pos.z);
    if (d.length() < 0.25) { k++; continue; }
    const mossa = d.normalize().multiplyScalar(v);
    for (let i = 0; i < 4; i++) passoCapsula(stato, mossa, 1 / 60 / 4, [geo]);
    if (f > 30) piedi = Math.max(piedi, stato.pos.y - ALTO);
    if (f % 60 === 59) { if (stato.pos.distanceTo(ultimo) < 0.1) fermo++; else fermo = 0; ultimo.copy(stato.pos); }
    if (fermo >= 2) break;
  }
  const p = stato.pos, fine = +(p.y - ALTO).toFixed(2);
  // ostacolo davanti: raggi orizzontali verso il prossimo punto, ogni 5 cm di quota sopra i piedi, fino a 0,8 m
  let ostacolo = '';
  if (k < punti.length) {
    const dir = new THREE.Vector3(punti[k][0] - p.x, 0, -punti[k][1] - p.z).normalize(); let cima = null, dist = null;
    for (let h = 0.03; h < 2.0; h += 0.05) {
      const ray = new THREE.Ray(new THREE.Vector3(p.x, p.y - ALTO + h, p.z), dir);
      const hit = geo.boundsTree.raycastFirst(ray, THREE.DoubleSide);
      if (hit && hit.distance < 0.8) { cima = h; dist = dist ?? hit.distance; } else if (cima !== null) break;
    }
    ostacolo = cima === null ? 'nessuno entro 0,8 m' : `alto ~${(cima + 0.025).toFixed(2)} m a ${dist.toFixed(2)} m`;
  }
  const ok = tipo === 'sale' ? k >= punti.length && Math.abs(fine - attesa) < 0.15 : piedi < attesa;
  return { prova: nome, v, esito: ok ? 'ok' : 'NO', arrivato: k >= punti.length, piediMax: +piedi.toFixed(2), piediFine: fine,
    fine: `${p.x.toFixed(2)}; ${(-p.z).toFixed(2)}`, s: +t.toFixed(1), ostacolo };
}
const r = [];
for (const [nome, punti, z0, tipo, attesa] of prove)
  for (const v of [FISICA.VELOCITA, FISICA.CORSA]) r.push(prova(nome, punti, z0, tipo, attesa, v));
console.table(r);
console.log('esiti NO:', r.filter((x) => x.esito !== 'ok').length, 'su', r.length);
