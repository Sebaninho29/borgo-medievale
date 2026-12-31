// Persone piu' leggere (30/12/2026): modello pieno della catena Rocketbox -> glb per il sito.
//   node strumenti/alleggerisci_persone.mjs INGRESSO.glb USCITA.glb
// Stessa geometria di prima (stessa semplificazione dei panni), ma ogni persona diventa due pezzi: testa (texture sua, 2048)
// e vesti (tutti gli altri materiali in una texture sola, alla stessa densita' di pixel; si tengono solo le parti usate).
// Restano a parte le ciglia (ritaglio trasparente) e il fermaglio di metallo. Delle 67 forme del viso si tengono i due battiti.
// La ruvidezza, che cambia poco da un punto all'altro, sta in un'immagine grigia grande la meta'.
// Le UV originali restano in TEXCOORD_1: servono al rilievo per avere la stessa direzione e la stessa forza di prima.
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { meshopt, resample, prune, dedup, weld, simplifyPrimitive, compactPrimitive } from '@gltf-transform/functions';
import { MeshoptEncoder, MeshoptDecoder, MeshoptSimplifier } from 'meshoptimizer';
import sharp from 'sharp';
import fs from 'node:fs';
const LATO = 2048, MARGINE = 16, QUALITA = 88, FORME = /EyeBlink(Left|Right)$/, GONNA_U4 = 2.21;   // MARGINE: pixel attorno a ogni pezzo, contro le sbavature da lontano
const [, , inp, out] = process.argv;
await MeshoptEncoder.ready; await MeshoptSimplifier.ready; await MeshoptDecoder.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.encoder': MeshoptEncoder, 'meshopt.decoder': MeshoptDecoder });
const d = await io.read(inp), R = d.getRoot(), buf = R.listBuffers()[0]; await d.transform(dedup(), prune(), weld());
// teli molto fitti: meno triangoli, scarto massimo 0,15% della misura del telo (come nella versione approvata)
for (const m of R.listMeshes()) for (const q of m.listPrimitives()) {
  const n = q.getIndices().getCount() / 3, arma = /^(ferro|sopravveste)$/.test(q.getMaterial().getName()), pan = /^(lino_|cappuccio|collo_|berretto)/.test(q.getMaterial().getName()), molto = /d[56]\.glb$/.test(out);
  const cv = q.getAttribute('COLOR_0');
  if (cv) {   // piastre con luce e usura nei colori dei vertici: si semplifica senza perdere bordi e incavi
    const P = q.getAttribute('POSITION'), N = q.getAttribute('NORMAL'), k = P.getCount(), pos = new Float32Array(k * 3), at = new Float32Array(k * 5), e = [];
    for (let i = 0; i < k; i++) { P.getElement(i, e); pos.set(e.slice(0, 3), i * 3); cv.getElement(i, e); at.set([e[0], e[1]], i * 5); N.getElement(i, e); at.set(e.slice(0, 3), i * 5 + 2); }
    const [ix] = MeshoptSimplifier.simplifyWithAttributes(new Uint32Array(q.getIndices().getArray()), pos, 3, at, 5, [0.25, 0.25, 0.15, 0.15, 0.15], null, Math.floor(n * 0.6) * 3, 0.0009, ['LockBorder']);
    q.setIndices(q.getIndices().clone().setArray(ix)); compactPrimitive(q); continue;
  }
  if (arma) { simplifyPrimitive(q, { simplifier: MeshoptSimplifier, ratio: 0.55, error: 0.0003, lockBorder: true }); continue; }   // armatura: le piastre sono vicine fra loro, scarto massimo mezzo millimetro
  if (n > (molto ? 11000 : 12000) || (pan && n > 1500)) simplifyPrimitive(q, { simplifier: MeshoptSimplifier, ratio: pan ? (molto ? 0.47 : 0.45) : 0.4, error: 0.0015, lockBorder: true });
}
// una pelle sola: le ossa di tutti i pezzi devono avere la stessa posa di riposo
const pelli = R.listSkins(), chiave = (s) => s.listJoints().map((j) => j.getName()).join(), ibm = (s) => s.getInverseBindMatrices().getArray();
for (const s of pelli) { if (chiave(s) !== chiave(pelli[0])) throw new Error('ossa in ordine diverso'); const a = ibm(s), b = ibm(pelli[0]); for (let i = 0; i < a.length; i++) if (Math.abs(a[i] - b[i]) > 1e-5) throw new Error('posa di riposo diversa'); }
const pezzi = []; for (const nd of R.listNodes()) if (nd.getMesh()) for (const p of nd.getMesh().listPrimitives()) pezzi.push({ nd, p, m: p.getMaterial(), nome: p.getMaterial().getName() });
const testa = pezzi.filter((x) => /_head$/.test(x.nome)), ciglia = pezzi.filter((x) => /_opacity$/.test(x.nome)), metallo = pezzi.filter((x) => !x.m.getBaseColorTexture() && !/_opacity$/.test(x.nome)), ferro = pezzi.filter((x) => x.nome === 'ferro'), vesti = pezzi.filter((x) => ![testa, ciglia, metallo, ferro].some((l) => l.includes(x)));   // ferro: elmo, spada e bottoni della guardia, metallo con le sue immagini
const triPrima = pezzi.reduce((s, x) => s + x.p.getIndices().getCount() / 3, 0);

// immagini: come prima al massimo 2048 per lato
const crude = async (t) => { let s = sharp(Buffer.from(t.getImage())); const m = await s.metadata(); if (Math.max(m.width, m.height) > LATO) s = sharp(await s.resize(LATO, LATO, { fit: 'inside', withoutEnlargement: true }).png().toBuffer()); const { data, info } = await s.removeAlpha().toColourspace('srgb').raw().toBuffer({ resolveWithObject: true }); return { d: data, w: info.width, h: info.height, c: info.channels }; };
const TIPI = ['colore', 'rilievo', 'ruvido'], texDi = (m) => [m.getBaseColorTexture(), m.getNormalTexture(), m.getMetallicRoughnessTexture()];
const gruppi = new Map(); for (const x of vesti) (gruppi.get(x.m) ?? gruppi.set(x.m, []).get(x.m)).push(x);
const R_ = [];
for (const [m, l] of gruppi) {
  const T = await Promise.all(texDi(m).map(crude)), { w, h } = T[0]; let a = [Infinity, Infinity], b = [-Infinity, -Infinity];
  for (const { p } of l) { const u = p.getAttribute('TEXCOORD_0'), e = []; for (let i = 0; i < u.getCount(); i++) { u.getElement(i, e); a = a.map((v, k) => Math.min(v, e[k])); b = b.map((v, k) => Math.max(v, e[k])); } }
  // ritaglio (in pixel, anche oltre il bordo: la texture si ripete), allineato a 8 = blocchi interi anche nella ruvidezza dimezzata
  const x0 = Math.floor((a[0] * w - MARGINE) / 8) * 8, y0 = Math.floor((a[1] * h - MARGINE) / 8) * 8, x1 = Math.ceil((b[0] * w + MARGINE) / 8) * 8, y1 = Math.ceil((b[1] * h + MARGINE) / 8) * 8;
  R_.push({ m, l, T, w, h, x0, y0, W: x1 - x0, H: y1 - y0 });
}
// disposizione: si prova piu' larghezze e si tiene la piu' piccola
const disponi = (L) => { const liberi = [[0, 0, L, 1e6]], S = []; let alto = 0;
  for (const r of [...R_].sort((p, q) => q.H * q.W - p.H * p.W)) {
    const k = liberi.filter(([, , w, h]) => w >= r.W && h >= r.H).sort((p, q) => (p[1] + r.H) - (q[1] + r.H) || p[0] - q[0])[0]; if (!k) return null;
    const [X, Y] = k; S.push([r, X, Y]); alto = Math.max(alto, Y + r.H);
    for (const f of [...liberi]) { const [fx, fy, fw, fh] = f; if (X >= fx + fw || X + r.W <= fx || Y >= fy + fh || Y + r.H <= fy) continue; liberi.splice(liberi.indexOf(f), 1);   // spazio libero attorno al pezzo posato
      if (X > fx) liberi.push([fx, fy, X - fx, fh]); if (X + r.W < fx + fw) liberi.push([X + r.W, fy, fx + fw - X - r.W, fh]); if (Y > fy) liberi.push([fx, fy, fw, Y - fy]); if (Y + r.H < fy + fh) liberi.push([fx, Y + r.H, fw, fy + fh - Y - r.H]); }
  } return { L, A: Math.ceil(alto / 64) * 64, S }; };
let D = null; for (let L = 2112; L <= 4096; L += 64) { const q = disponi(L); if (q && q.A <= 4096 && (!D || q.L * q.A < D.L * D.A)) D = q; }
const tela = TIPI.map(() => Buffer.alloc(D.L * D.A * 3));
for (const [r, X, Y] of D.S) for (const [k, t] of r.T.entries()) {
  const q = k ? await (t.w === r.w && t.h === r.h ? t : sharp(t.d, { raw: { width: t.w, height: t.h, channels: t.c } }).resize(r.w, r.h, { fit: 'fill' }).raw().toBuffer().then((x) => ({ d: x, c: t.c }))) : t;
  for (let y = 0; y < r.H; y++) { const sy = ((r.y0 + y) % r.h + r.h) % r.h; for (let x = 0; x < r.W; x++) { const s = (sy * r.w + ((r.x0 + x) % r.w + r.w) % r.w) * q.c, o = ((Y + y) * D.L + X + x) * 3; for (let c = 0; c < 3; c++) tela[k][o + c] = q.d[s + (q.c < 3 ? 0 : c)]; } }
}
const web = (s) => s.webp({ quality: QUALITA, effort: 5 }).toBuffer(), crudo = (b, w, h) => sharp(b, { raw: { width: w, height: h, channels: 3 } });
const nuova = async (nome, b, w, h, k) => { let s = crudo(b, w, h); if (k === 2) s = crudo(await sharp(b, { raw: { width: w, height: h, channels: 3 } }).extractChannel(1).toColourspace('b-w').resize(w / 2, h / 2).toColourspace('srgb').removeAlpha().raw().toBuffer({ resolveWithObject: true }).then(({ data, info }) => info.channels === 3 ? data : Buffer.from(Array.from(data).flatMap((v) => [v, v, v]))), w / 2, h / 2); return d.createTexture(`${nome}_${TIPI[k]}`).setMimeType('image/webp').setImage(new Uint8Array(await web(s))); };
const materiale = async (nome, b, w, h) => { const [c, n, r] = await Promise.all([0, 1, 2].map((k) => nuova(nome, b[k], w, h, k))); return d.createMaterial(nome).setDoubleSided(true).setMetallicFactor(0).setRoughnessFactor(1).setBaseColorTexture(c).setNormalTexture(n).setMetallicRoughnessTexture(r); };
const mv = await materiale('vesti', tela, D.L, D.A);

// geometria: un pezzo solo, tutti gli attributi in virgola mobile (la compressione viene dopo)
const unisci = (nome, l, mat, uvDi) => {
  const nv = l.reduce((s, x) => s + x.p.getAttribute('POSITION').getCount(), 0), ni = l.reduce((s, x) => s + x.p.getIndices().getCount(), 0);
  const A = { POSITION: new Float32Array(nv * 3), NORMAL: new Float32Array(nv * 3), JOINTS_0: new (pelli[0].listJoints().length > 255 ? Uint16Array : Uint8Array)(nv * 4), WEIGHTS_0: new Float32Array(nv * 4), ...(l.every((x) => x.p.getAttribute('COLOR_0')) && { COLOR_0: new Float32Array(nv * 4) }) }, uv = new Float32Array(nv * 2), uv1 = new Float32Array(nv * 2), I = new Uint32Array(ni); let v = 0, i = 0;
  for (const x of l) { const e = [], n = x.p.getAttribute('POSITION').getCount();
    // telo dell'anziano e (31/12/2026) gonna del garzone: texture larga e bassa; con le due direzioni in scala diversa three.js spegnerebbe il rilievo di traverso (le pieghe)
    const tc = x.m.getBaseColorTexture(), lg = /telo_u3/.test(tc?.getName() ?? '') ? tc.getSize()[0] / tc.getSize()[1] : /out_gonna_colore|^gonna_colore/.test(tc?.getName() ?? '') ? GONNA_U4 : 1;
    for (const [k, arr] of Object.entries(A)) { const a = x.p.getAttribute(k), z = a.getElementSize(); for (let j = 0; j < n; j++) { a.getElement(j, e); for (let c = 0; c < z; c++) arr[(v + j) * z + c] = e[c]; } }
    const u = x.p.getAttribute('TEXCOORD_0'); for (let j = 0; j < n; j++) { u.getElement(j, e); uv1.set([e[0] * lg, e[1]], (v + j) * 2); uv.set(uvDi(x, e), (v + j) * 2); }
    const ix = x.p.getIndices(); for (let j = 0; j < ix.getCount(); j++) I[i++] = ix.getScalar(j) + v; v += n; }
  const acc = (t, a) => d.createAccessor().setType(t).setArray(a).setBuffer(buf), q = d.createPrimitive().setMaterial(mat).setIndices(acc('SCALAR', I));
  for (const [k, a] of Object.entries(A)) q.setAttribute(k, acc(a.length / nv === 3 ? 'VEC3' : 'VEC4', a)); q.setAttribute('TEXCOORD_0', acc('VEC2', uv)).setAttribute('TEXCOORD_1', acc('VEC2', uv1));
  return q;
};
const posto = new Map(D.S.map(([r, X, Y]) => [r.m, [r, X, Y]]));
const qv = unisci('vesti', vesti, mv, (x, e) => { const [r, X, Y] = posto.get(x.m); return [(e[0] * r.w - r.x0 + X) / D.L, (e[1] * r.h - r.y0 + Y) / D.A]; });
mv.getNormalTextureInfo().setTexCoord(1);   // le UV originali: vedi modelli_pronti.js
// testa e ciglia: solo i due battiti
for (const x of [...testa, ...ciglia]) {
  const M = x.nd.getMesh(), ex = M.getExtras(), nomi = ex.targetNames ?? x.p.listTargets().map((t) => t.getName()), ok = nomi.map((n) => FORME.test(n));
  if (!x.fatto) x.p.listTargets().forEach((t, k) => { if (!ok[k]) x.p.removeTarget(t); else t.setName(nomi[k]); });
}
for (const M of new Set([...testa, ...ciglia].map((x) => x.nd.getMesh()))) { const ex = M.getExtras(); if (ex.targetNames) M.setExtras({ ...ex, targetNames: ex.targetNames.filter((n) => FORME.test(n)) }); M.setWeights(M.listPrimitives()[0].listTargets().map(() => 0)); for (const n of R.listNodes()) if (n.getMesh() === M) n.setWeights([]); }
for (const x of testa) { const T = await Promise.all(texDi(x.m).map(crude)), r = T.map((t) => t.c === 3 ? t.d : Buffer.from(Array.from(t.d).flatMap((v) => [v, v, v]))); x.p.setMaterial(await materiale(x.nome, r, T[0].w, T[0].h)); }
// ciglia: solo il ritaglio usato della loro immagine
for (const x of ciglia) { const t = x.m.getBaseColorTexture(), u = x.p.getAttribute('TEXCOORD_0'), s = sharp(Buffer.from(t.getImage())), { width: w, height: h } = await s.metadata(); let a = [9, 9], b = [-9, -9]; const e = [];
  for (let i = 0; i < u.getCount(); i++) { u.getElement(i, e); a = a.map((v, k) => Math.min(v, e[k])); b = b.map((v, k) => Math.max(v, e[k])); }
  const q = (v, m) => Math.max(0, Math.min(m, v)), L = q(Math.floor(a[0] * w / 16 - 1) * 16, w), A = q(Math.floor(a[1] * h / 16 - 1) * 16, h), W = q(Math.ceil(b[0] * w / 16 + 1) * 16, w) - L, H = q(Math.ceil(b[1] * h / 16 + 1) * 16, h) - A;
  const nt = d.createTexture('ciglia').setMimeType('image/webp').setImage(new Uint8Array(await s.extract({ left: L, top: A, width: W, height: H }).webp({ quality: 92, alphaQuality: 100 }).toBuffer())), nu = u.clone(); for (let i = 0; i < nu.getCount(); i++) { nu.getElement(i, e); nu.setElement(i, [(e[0] * w - L) / W, (e[1] * h - A) / H]); } x.p.setAttribute('TEXCOORD_0', nu);
  for (const o of ['getNormalTexture', 'getMetallicRoughnessTexture']) if (x.m[o]()) console.log('ciglia: anche', o); x.m.setBaseColorTexture(nt); }
if (ferro.length) {   // un pezzo solo, metallico
  const T = await Promise.all(texDi(ferro[0].m).map(crude)), k = ferro[0].m.getMetallicFactor(), mf = (await materiale('ferro', T.map((t) => t.d), T[0].w, T[0].h)).setMetallicFactor(k), n = d.createNode('ferro').setMesh(d.createMesh('ferro').addPrimitive(unisci('ferro', ferro, mf, (x, e) => [e[0], e[1]]))).setSkin(pelli[0]);
  (ferro[0].nd.getParentNode?.() ?? R.listScenes()[0]).addChild(n); for (const x of ferro) { const M = x.nd.getMesh(); M?.removePrimitive(x.p); if (M && !M.listPrimitives().length) x.nd.setMesh(null).setSkin(null); }
}
// nodi: vesti al posto del primo pezzo vestito, tutti con la prima pelle
const casa = vesti[0].nd.getParentNode?.() ?? null, nv = d.createNode('vesti').setMesh(d.createMesh('vesti').addPrimitive(qv)).setSkin(pelli[0]); (casa ?? R.listScenes()[0]).addChild(nv);
for (const x of vesti) { const M = x.nd.getMesh(); M?.removePrimitive(x.p); if (M && !M.listPrimitives().length) { x.nd.setMesh(null).setSkin(null); } }
for (const n of R.listNodes()) if (n.getMesh()) n.setSkin(pelli[0]);
await d.transform(dedup(), prune(), resample({ tolerance: 1e-6 }), meshopt({ encoder: MeshoptEncoder, level: 'medium', quantizePosition: 16, quantizeTexcoord: 16 }));
await io.write(out, d);
const L = R.listMeshes().flatMap((m) => m.listPrimitives()), tri = L.reduce((a, p) => a + p.getIndices().getCount() / 3, 0);
console.log(out.split('/').pop(), (fs.statSync(out).size / 1e6).toFixed(2), 'MB | pezzi', pezzi.length, '->', L.length, '| triangoli', triPrima, '->', tri, '| forme', L.map((p) => p.listTargets().length).join(), '| vesti', `${D.L}x${D.A}`, 'uso', Math.round(100 * R_.reduce((s, r) => s + r.W * r.H, 0) / D.L / D.A) + '%', '| texture', R.listTextures().map((t) => `${t.getName()} ${t.getSize().join('x')} ${(t.getImage().length / 1e6).toFixed(2)}`).join(', '));
