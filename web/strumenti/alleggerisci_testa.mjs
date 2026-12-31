// Testa della guardia della Porta Sud: glb pieno (solo testa e ossa, da sud_testa.py) -> glb per il sito.
//   node strumenti/alleggerisci_testa.mjs INGRESSO.glb USCITA.glb
// Come in alleggerisci_persone.mjs: solo i due battiti, tre texture (colore, rilievo, ruvidezza grigia a meta'), al massimo 2048;
// in piu' le texture si ritagliano alla parte usata (la calotta sotto l'elmo non c'e'). Corpo e armatura restano in g1.glb.
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { meshopt, prune, dedup, weld } from '@gltf-transform/functions';
import { MeshoptEncoder, MeshoptDecoder } from 'meshoptimizer';
import sharp from 'sharp';
import fs from 'node:fs';
const LATO = 2048, MARGINE = 16, QUALITA = 88, FORME = /EyeBlink(Left|Right)$/;
const [, , inp, out] = process.argv; await MeshoptEncoder.ready; await MeshoptDecoder.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.encoder': MeshoptEncoder, 'meshopt.decoder': MeshoptDecoder });
const d = await io.read(inp), R = d.getRoot(); await d.transform(dedup(), prune(), weld());
const M = R.listMeshes()[0], p = M.listPrimitives()[0], m = p.getMaterial(); if (R.listMeshes().length !== 1 || M.listPrimitives().length !== 1) throw new Error('attesa una sola testa');
const ex = M.getExtras(), nomi = ex.targetNames ?? p.listTargets().map((t) => t.getName());
p.listTargets().forEach((t, k) => { if (!FORME.test(nomi[k])) p.removeTarget(t); else t.setName(nomi[k]); });
M.setExtras({ ...ex, targetNames: nomi.filter((n) => FORME.test(n)) }).setWeights(p.listTargets().map(() => 0)); for (const n of R.listNodes()) if (n.getMesh()) n.setWeights([]);
const crude = async (t) => { let s = sharp(Buffer.from(t.getImage())); const q = await s.metadata(); if (Math.max(q.width, q.height) > LATO) s = sharp(await s.resize(LATO, LATO, { fit: 'inside' }).png().toBuffer()); return { s: s.removeAlpha().toColourspace('srgb'), w: Math.min(LATO, q.width), h: Math.min(LATO, q.height) }; };
const u = p.getAttribute('TEXCOORD_0'), e = []; let a = [9, 9], b = [-9, -9]; for (let i = 0; i < u.getCount(); i++) { u.getElement(i, e); a = a.map((v, k) => Math.min(v, e[k])); b = b.map((v, k) => Math.max(v, e[k])); }
if (Math.min(...a) < 0 || Math.max(...b) > 1) throw new Error('uv fuori dall\'immagine');
const T = await Promise.all([m.getBaseColorTexture(), m.getNormalTexture(), m.getMetallicRoughnessTexture()].map(crude)), { w, h } = T[0], x0 = Math.max(0, Math.floor((a[0] * w - MARGINE) / 8) * 8), y0 = Math.max(0, Math.floor((a[1] * h - MARGINE) / 8) * 8), W = Math.min(w, Math.ceil((b[0] * w + MARGINE) / 8) * 8) - x0, H = Math.min(h, Math.ceil((b[1] * h + MARGINE) / 8) * 8) - y0;
const immagine = async (k) => { let s = T[k].w === w && T[k].h === h ? T[k].s : sharp(await T[k].s.resize(w, h, { fit: 'fill' }).png().toBuffer()); s = sharp(await s.extract({ left: x0, top: y0, width: W, height: H }).png().toBuffer());
  if (k === 2) {   // un canale solo (il verde, o l'unico se e' gia' grigia), a meta' misura
    const { data, info } = await s.raw().toBuffer({ resolveWithObject: true }), g = Buffer.alloc(W * H); for (let i = 0; i < g.length; i++) g[i] = data[i * info.channels + (info.channels < 3 ? 0 : 1)];
    s = sharp(await sharp(g, { raw: { width: W, height: H, channels: 1 } }).resize(W / 2, H / 2).toColourspace('srgb').png().toBuffer());
  }
  return d.createTexture(`${m.getName()}_${['colore', 'rilievo', 'ruvido'][k]}`).setMimeType('image/webp').setImage(new Uint8Array(await s.webp({ quality: QUALITA, effort: 5 }).toBuffer())); };
const [c, n, r] = [await immagine(0), await immagine(1), await immagine(2)];
p.setMaterial(d.createMaterial(m.getName()).setDoubleSided(true).setMetallicFactor(0).setRoughnessFactor(1).setBaseColorTexture(c).setNormalTexture(n).setMetallicRoughnessTexture(r));
const nu = u.clone(); for (let i = 0; i < nu.getCount(); i++) { nu.getElement(i, e); nu.setElement(i, [(e[0] * w - x0) / W, (e[1] * h - y0) / H]); } p.setAttribute('TEXCOORD_0', nu);
await d.transform(dedup(), prune(), meshopt({ encoder: MeshoptEncoder, level: 'medium', quantizePosition: 16, quantizeTexcoord: 16 })); await io.write(out, d);
console.log(out.split('/').pop(), (fs.statSync(out).size / 1e6).toFixed(2), 'MB | triangoli', p.getIndices().getCount() / 3, '| forme', p.listTargets().length, '| ossa', R.listSkins()[0].listJoints().length, '|', R.listTextures().map((t) => `${t.getName()} ${t.getSize().join('x')} ${(t.getImage().length / 1e6).toFixed(2)}`).join(', '));
