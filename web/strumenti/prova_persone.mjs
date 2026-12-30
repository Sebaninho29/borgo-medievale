// Persone in piazza e passaggio: spazio libero attorno a ogni persona e camminate con la fisica vera del giocatore
// (passoCapsula) fra Via Maestra, i banchi e le persone. Uso (da web/): node strumenti/prova_persone.mjs
import * as THREE from 'three';
import { MeshBVH } from 'three-mesh-bvh';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { MeshoptDecoder } from 'meshoptimizer';
import fs from 'node:fs';
import { passoCapsula, FISICA } from '../src/giocatore.js';
import { POSTI, INGOMBRO } from '../src/modelli_pronti.js';

const AREA = [-20, 34, -16, 16];   // Blender: x0, x1, y0, y1
await MeshoptDecoder.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.decoder': MeshoptDecoder });
const tri = [], dati = JSON.parse(fs.readFileSync('public/citta/citta.json', 'utf8'));
for (const z of dati.zone) {
  const doc = await io.read('public/citta/' + z.file);
  for (const nodo of doc.getRoot().listNodes()) {
    const mesh = nodo.getMesh(); if (!mesh) continue;
    const M = new THREE.Matrix4().fromArray(nodo.getWorldMatrix());
    for (const p of mesh.listPrimitives()) {
      const pos = p.getAttribute('POSITION'), ind = p.getIndices(), n = ind ? ind.getCount() : pos.getCount();
      const v = [0, 1, 2].map(() => new THREE.Vector3()), e = [0, 0, 0];
      for (let i = 0; i < n; i += 3) {
        for (let k = 0; k < 3; k++) { pos.getElement(ind ? ind.getScalar(i + k) : i + k, e); v[k].fromArray(e).applyMatrix4(M); }
        const xs = v.map((w) => w.x), ys = v.map((w) => -w.z);
        if (Math.max(...xs) > AREA[0] && Math.min(...xs) < AREA[1] && Math.max(...ys) > AREA[2] && Math.min(...ys) < AREA[3]) for (const w of v) tri.push(w.x, w.y, w.z);
      }
    }
  }
}
const citta = new THREE.BufferGeometry(); citta.setAttribute('position', new THREE.Float32BufferAttribute(tri, 3));
citta.boundsTree = new MeshBVH(citta); citta.computeBoundingBox();
const gente = Object.values(POSTI).map(({ a: [x, y] }) => { const g = new THREE.CylinderGeometry(INGOMBRO, INGOMBRO, 1.75, 12).translate(x, 0.875, -y); g.boundsTree = new MeshBVH(g); g.computeBoundingBox(); return g; });
// spazio libero: distanza dall'asse della persona alla cosa piu' vicina, da 0,25 a 1,8 m di quota
console.table(Object.entries(POSTI).map(([nome, { a: [x, y] }]) => {
  let d = 9, dove = null;
for (let q = 0.1; q <= 1.8; q += 0.1) for (let g = 0; g < 360; g += 4) {   // raggi orizzontali tutt'attorno
    const h = citta.boundsTree.raycastFirst(new THREE.Ray(new THREE.Vector3(x, q, -y), new THREE.Vector3(Math.cos(g * Math.PI / 180), 0, Math.sin(g * Math.PI / 180))), THREE.DoubleSide);
    if (h && h.distance < d) { d = h.distance; dove = [h.point.x, -h.point.z, h.point.y].map((v) => +v.toFixed(2)).join('; '); } }
  const altri = Math.min(...Object.entries(POSTI).filter(([n]) => n !== nome).map(([, p]) => Math.hypot(p.a[0] - x, p.a[1] - y)));
  return { nome, cosaVicina: +d.toFixed(2), dove, personaVicina: +altri.toFixed(2) };
}));
// camminate: con e senza persone; tutte devono arrivare
const ALTO = 1.7, R = FISICA.RAGGIO;
const VIE = {
  'Via Maestra -> fontana, a nord del banco rosso': [[32, 0.6], [17, 2.6], [13.2, 4.6], [6, 3.6], [4.2, 1]],
  'Via Maestra -> fontana, a sud del banco rosso': [[32, 0.6], [17, -0.6], [13, -1.7], [6, -1.2], [4.2, -0.6]],
  'fra anziano e banco verde': [[14.5, 4.2], [10.6, 4.3], [7.6, 3.3]],
  'fra garzone e banco dei salumi': [[13.4, -1.2], [11.95, -2.6], [11.9, -4.6], [12.1, -7]],
  'dietro il carretto': [[17, -1], [15.6, -3], [15.4, -7], [11, -8]],
  'giro della fontana': [[4.6, 0], [2.5, 4], [-3.4, 3.9], [-6.2, 1.2], [-4, -3.6], [2.5, -4.4], [4.6, 0]],
};
const R0 = [];
for (const [via, p] of Object.entries(VIE)) for (const [chi, col] of [['senza persone', [citta]], ['con persone', [citta, ...gente]]]) for (const v of [FISICA.VELOCITA, FISICA.CORSA]) {
  const s = { pos: new THREE.Vector3(p[0][0], ALTO + 0.1, -p[0][1]), vel: new THREE.Vector3(), aTerra: false, segmento: new THREE.Line3(new THREE.Vector3(), new THREE.Vector3(0, -(ALTO - R), 0)) };
  let k = 1, t = 0;
  for (; t < 30 && k < p.length; t += 1 / 60) {
    const d = new THREE.Vector3(p[k][0] - s.pos.x, 0, -p[k][1] - s.pos.z); if (d.length() < 0.3) { k++; continue; }
    const m = d.normalize().multiplyScalar(v); for (let i = 0; i < 4; i++) passoCapsula(s, m, 1 / 240, col);
  }
  R0.push({ via, chi, v, esito: k >= p.length ? 'ok' : 'NO', s: +t.toFixed(1), fine: `${s.pos.x.toFixed(2)}; ${(-s.pos.z).toFixed(2)}` });
}
console.table(R0); console.log('camminate non riuscite:', R0.filter((r) => r.esito !== 'ok').length, 'su', R0.length);
