// Cerca le fessure al piede dei muri: il suolo a 1 cm dalla parete e' di un'altra pietra rispetto a quello a 12 cm (una
// striscia larga pochi centimetri, come quella che c'era sotto la panca della chiesa). Uso (da web/):
//   node strumenti/prova_piede_muri.mjs [cartella citta]     esce con 1 se una e' lunga piu' di 6 m (il bordo irregolare delle strade sfiora i muri per tratti brevi)
import * as THREE from 'three';
import { MeshBVH } from 'three-mesh-bvh';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { MeshoptDecoder } from 'meshoptimizer';
import fs from 'node:fs';
await MeshoptDecoder.ready; const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.decoder': MeshoptDecoder });
const D = process.argv[2] || 'public/citta', V3 = THREE.Vector3, pos = [], mat = [], muri = [];
for (const z of JSON.parse(fs.readFileSync(D + '/citta.json', 'utf8')).zone) for (const n of (await io.read(D + '/' + z.file)).getRoot().listNodes()) { if (!n.getMesh()) continue; const M = new THREE.Matrix4().fromArray(n.getWorldMatrix()), e = [];
  for (const p of n.getMesh().listPrimitives()) { const nome = (p.getMaterial()?.getName() || '').replace('_web', ''), suolo = /^(selciato|lastricato)$/.test(nome), muro = /^(pietra_(muro|blocchi|chiesa|campanile|mura|cornici)|mattoni|intonaco)/.test(nome); if (!suolo && !muro) continue;
    const P = p.getAttribute('POSITION'), I = p.getIndices().getArray(), W = (i) => new V3().fromArray(P.getElement(I[i], e)).applyMatrix4(M);
    for (let i = 0; i < I.length; i += 3) { const a = W(i), b = W(i + 1), c = W(i + 2); if (suolo) { pos.push(...a, ...b, ...c); mat.push(nome); continue; }
      const q = b.clone().sub(a).cross(c.clone().sub(a)); if (q.length() < 1e-4) continue; q.normalize(); if (Math.abs(q.y) > 0.05) continue;
      const B = [a, b, c].filter((v) => v.y < 0.06); if (B.length === 2 && B[0].distanceTo(B[1]) > 0.25) muri.push([B[0], B[1], q]); } } }
const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setIndex([...Array(pos.length / 3).keys()]); g.boundsTree = new MeshBVH(g); const r = new THREE.Ray(new V3(), new V3(0, -1, 0));
const ordine = g.index.array, sotto = (x, z) => { r.origin.set(x, 0.3, z); const h = g.boundsTree.raycastFirst(r, THREE.DoubleSide); return h && h.point.y > -0.2 ? mat[Math.floor(ordine[h.faceIndex * 3] / 3)] : null; };
let prove = 0, metri = 0; const dove = {};
for (const [a, b, n] of muri) { const L = a.distanceTo(b), k = Math.ceil(L / 0.4); for (let i = 0; i < k; i++) { const p = a.clone().lerp(b, (i + 0.5) / k), v = sotto(p.x + n.x * 0.01, p.z + n.z * 0.01), l = sotto(p.x + n.x * 0.12, p.z + n.z * 0.12); if (!v || !l) continue; prove++; if (v !== l) { metri += L / k; const q = `${Math.round(p.x / 6) * 6}; ${Math.round(-p.z / 6) * 6}`; (dove[q] ||= [0, `${p.x.toFixed(2)}; ${(-p.z).toFixed(2)}`])[0] += L / k; } } }
const L = Object.entries(dove).map(([, [m, e]]) => ({ 'esempio (x; y)': e, metri: +m.toFixed(1) })).sort((a, b) => b.metri - a.metri);
console.log(`Piede dei muri: ${muri.length} pareti, ${prove} punti, fessure ${metri.toFixed(1)} m`); if (L.length) console.table(L.slice(0, 25)); process.exit(L.some((x) => x.metri > 6) ? 1 : 0);
