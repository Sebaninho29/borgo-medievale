// Prepara la campagna per il sito: terreno e posti delle piante (esporta_campagna.py) + alberi (strumenti/crea_alberi.py)
// -> web/public/citta/campagna. Atlante unico delle sagome e dei ciuffi d'erba (4 colonne x 3 righe da 512 px), atlante
// delle foglie da vicino (4 x 2), corteccia; tex512 = meta' lato per telefoni e preset basso. Uso (da web/): npm run campagna
import { Document, NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { meshopt } from '@gltf-transform/functions';
import { MeshoptEncoder } from 'meshoptimizer';
import sharp from 'sharp';
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';

const SRC = '_esportazione/campagna', DEST = 'public/citta/campagna', ERBA = '../Blender/modelli/campagna/textures', L = 512;
for (const d of ['tex', 'tex512']) fs.mkdirSync(path.join(DEST, d), { recursive: true });
const ALBERI = ['querciab_0', 'querciab_1', 'melob_0', 'melob_1',   // dentro le mura: riga in piu' in cima all'atlante
  'quercia_0', 'quercia_1', 'pioppo_0', 'pioppo_1', 'melo_0', 'biancospino_0', 'biancospino_1'];
const CIUFFI = [0, 2, 3, 4];                                  // ciuffo_1 usa il disegno dello 0, a specchio
const SPECIE = ['quercia', 'pioppo', 'melo', 'biancospino', 'querciab', 'melob', 'siepe'];   // come ATLANTE in crea_alberi.py
const DENTRO = /querciab|melob|siepe/;

// i pixel trasparenti prendono il colore medio di quelli pieni: niente aloni scuri ai bordi e nelle mipmap
async function tessera(file, guadagno = 1, foglie = false) {
  if (!file) return Buffer.alloc(L * L * 4);
  const { data } = await sharp(file).resize(L, L, { kernel: 'lanczos3' }).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  // ciuffi di foglie: le immagini finivano dritte sul bordo e le chiome avevano spigoli; si tolgono foglia per foglia
  // (celle grandi come una foglia, tolte intere) quelle oltre un contorno tondo irregolare
  if (foglie) { const K = 17, c = (i, j, q) => { const s = Math.sin(i * 127.1 + j * 311.7 + q * 74.7) * 43758.5453; return s - Math.floor(s); };
    for (let y = 0; y < L; y++) for (let x = 0; x < L; x++) { const u = x / L * K, v = y / L * K; let b = 9, r = 0;
      for (let j = Math.floor(v) - 1; j <= v + 1; j++) for (let i = Math.floor(u) - 1; i <= u + 1; i++) { const cx = i + c(i, j, 1), cy = j + c(i, j, 2), a = c(i, j, 3) * 3.14, dx = u - cx, dy = v - cy, d = Math.hypot((dx * Math.cos(a) + dy * Math.sin(a)) * 0.62, -dx * Math.sin(a) + dy * Math.cos(a)); if (d < b) { b = d; const p = Math.abs(cx / K * 2 - 1), q = Math.abs(cy / K * 2 - 1); r = (p ** 2.6 + q ** 2.6) ** (1 / 2.6) + (c(i, j, 4) - 0.5) * 0.24; } }
      if (r > 0.86) data[(y * L + x) * 4 + 3] = 0; }
    if (DENTRO.test(file)) {   // si guardano da un metro: resta solo il mucchio piu' grande (vicini entro 2 pixel), niente foglie staccate
      const gr = new Int32Array(L * L), pila = [], pieno = (i) => data[i * 4 + 3] > 90, quanti = [0]; let n = 0;
      for (let s = 0; s < L * L; s++) if (pieno(s) && !gr[s]) { gr[s] = ++n; quanti[n] = 0; pila.push(s);
        while (pila.length) { const i = pila.pop(), x = i % L, y = (i / L) | 0; quanti[n]++; for (let b = -2; b <= 2; b++) for (let a = -2; a <= 2; a++) { const X = x + a, Y = y + b, j = Y * L + X; if (X >= 0 && Y >= 0 && X < L && Y < L && !gr[j] && pieno(j)) { gr[j] = n; pila.push(j); } } } }
      const m = quanti.indexOf(Math.max(...quanti)); for (let i = 0; i < L * L; i++) if (gr[i] !== m) data[i * 4 + 3] = 0; } }
  const m = [0, 0, 0]; let n = 0;
  for (let i = 0; i < data.length; i += 4) if (data[i + 3] > 200) { for (let k = 0; k < 3; k++) m[k] += data[i + k]; n++; }
  for (let i = 0; i < data.length; i += 4) { const a = data[i + 3] / 255; for (let k = 0; k < 3; k++) data[i + k] = Math.min(255, (a > 0.25 ? data[i + k] : m[k] / n) * guadagno); }
  return data;
}
async function atlante(nome, colonne, righe, tessere, qualita) {
  const W = colonne * L, H = righe * L, buf = Buffer.alloc(W * H * 4);
  for (const [i, t] of tessere.entries()) {
    const d = await t, x0 = (i % colonne) * L, y0 = Math.floor(i / colonne) * L;
    for (let y = 0; y < L; y++) d.copy(buf, ((y0 + y) * W + x0) * 4, y * L * 4, (y + 1) * L * 4);
  }
  const opz = { quality: qualita, alphaQuality: 85, effort: 6, exact: true };
  await sharp(buf, { raw: { width: W, height: H, channels: 4 } }).webp(opz).toFile(path.join(DEST, 'tex', nome));
  await sharp(buf, { raw: { width: W, height: H, channels: 4 } }).resize(W / 2, H / 2).webp(opz).toFile(path.join(DEST, 'tex512', nome));
}
await atlante('sagome.webp', 4, 4, [...ALBERI.map((a) => tessera(`${SRC}/sagome/${a}.png`)), tessera(`${ERBA}/base_foglie.png`), ...CIUFFI.map((k) => tessera(`${ERBA}/ciuffo_${k}.png`))], 58);
// foglie: colonna = specie; le UV delle carte (glTF) hanno v = 0 in alto: riga 0 = secondo ciuffo
await atlante('foglie.webp', 4, 4, [1, 0].flatMap((g) => [1, 0].flatMap((k) => [0, 1, 2, 3].map((c) => SPECIE[g * 4 + c]).map((s) => tessera(s && `${SRC}/ciuffi_${s}_${k}.png`, 1, true)))), 58);
const cort = sharp('../Blender/textures/bark_willow_02_diff_1k.jpg');
await cort.clone().resize(512, 512).webp({ quality: 76 }).toFile(path.join(DEST, 'tex', 'corteccia.webp'));
await cort.clone().resize(256, 256).webp({ quality: 74 }).toFile(path.join(DEST, 'tex512', 'corteccia.webp'));

await MeshoptEncoder.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.encoder': MeshoptEncoder });
const doc = await io.read(`${SRC}/alberi.glb`);
await doc.transform(meshopt({ encoder: MeshoptEncoder, level: 'high', quantizePosition: 14 }));
await io.write(`${DEST}/alberi.glb`, doc);
fs.copyFileSync(`${SRC}/terreno.bin`, `${DEST}/terreno.bin`);   // intero: per le prove e per i browser senza DecompressionStream
fs.writeFileSync(`${DEST}/terreno.z`, zlib.deflateSync(fs.readFileSync(`${SRC}/terreno.bin`), { level: 9 }));
for (const f of ['pagliaio_diff', 'pagliaio_nor', 'pagliaio_fili_diff']) for (const [d, l] of [['tex', f.endsWith('nor') ? 512 : 768], ['tex512', f.endsWith('nor') ? 256 : 512]])   // la normale si usa a meta' lato
  await sharp(`${ERBA}/${f}.png`).resize(l, f.includes('fili') ? l / 2 : l).webp({ quality: 52, alphaQuality: 70, effort: 6 }).toFile(path.join(DEST, d, f + '.webp'));
const dati = JSON.parse(fs.readFileSync(`${SRC}/campagna.json`, 'utf8')), info = JSON.parse(fs.readFileSync(`${SRC}/alberi.json`, 'utf8'));
// poderi e pagliai: un .glb compresso, un attributo dice il materiale (campagna.js li disegna tutti con uno solo)
{ const b = fs.readFileSync(`${SRC}/case.bin`), ab = b.buffer.slice(b.byteOffset, b.byteOffset + b.length), C = new Document(), buf = C.createBuffer(), sc = C.createScene();
  for (const p of dati.pezzi) { let o = p.inizio; const n = p.vertici, leggi = (T, k) => { const a = new T(ab.slice(o, o + n * k * T.BYTES_PER_ELEMENT)); o += a.byteLength; return a; };
    const acc = (a, tipo, norm = false) => C.createAccessor().setArray(a).setType(tipo).setNormalized(norm).setBuffer(buf), prim = C.createPrimitive();
    prim.setAttribute('POSITION', acc(leggi(Float32Array, 3), 'VEC3')); prim.setAttribute('_UV', acc(leggi(Int16Array, 2), 'VEC2'));
    const nn = leggi(Int8Array, 4), nf = new Float32Array(n * 3); for (let i = 0; i < n; i++) { const l = Math.hypot(nn[i * 4], nn[i * 4 + 1], nn[i * 4 + 2]) || 1; for (let k = 0; k < 3; k++) nf[i * 3 + k] = nn[i * 4 + k] / l; }
    prim.setAttribute('NORMAL', acc(nf, 'VEC3')); prim.setAttribute('_AO', acc(leggi(Uint8Array, 4), 'VEC4', true)); prim.setAttribute('_MAT', acc(leggi(Uint8Array, 4), 'VEC4'));
    prim.setIndices(acc(new Uint32Array(ab.slice(o, o + p.indici * 4)), 'SCALAR')); sc.addChild(C.createNode(p.nome).setMesh(C.createMesh(p.nome).addPrimitive(prim))); }
  await C.transform(meshopt({ encoder: MeshoptEncoder, level: 'high', quantizePosition: 16, quantizationVolume: 'mesh' })); await io.write(`${DEST}/case.glb`, C); delete dati.pezzi; }
{ const [width, height] = dati.base.lati; await sharp(fs.readFileSync(`${SRC}/base_muri.bin`), { raw: { width, height, channels: 3 } }).webp({ lossless: true, effort: 6 }).toFile(path.join(DEST, 'base_muri.webp')); delete dati.base.lati; }
dati.alberi = Object.fromEntries(ALBERI.map((a, i) => [a, { ...info[a], cella: [i % 4, Math.floor(i / 4)] }]));
// prato e terra battuta: le stesse texture del borgo (il nome porta una sigla che puo' cambiare: rifare dopo npm run citta)
const G = JSON.parse(fs.readFileSync('public/citta/centro.gltf', 'utf8'));
for (const [k, n] of [['prato', 'prato_web'], ['terra', 'terra_web']]) {
  const t = G.textures[G.materials.find((m) => m.name === n).pbrMetallicRoughness.baseColorTexture.index];
  dati[k] = path.basename(G.images[t.source ?? t.extensions.EXT_texture_webp.source].uri);
}
// materiali dei poderi: colore, normale e scala letti dai .gltf del borgo (stesse texture, niente da scaricare in piu')
{ const L = {}; for (const z of ['centro', 'nord', 'sud', 'est', 'ovest']) { const Z = JSON.parse(fs.readFileSync(`public/citta/${z}.gltf`, 'utf8')), img = (t) => { const x = Z.textures[t.index]; return 'tex/' + path.basename(Z.images[x.source ?? x.extensions.EXT_texture_webp.source].uri); };
    for (const m of Z.materials) { const p = m.pbrMetallicRoughness, t = p.baseColorTexture, tr = t?.extensions?.KHR_texture_transform; L[m.name] ??= { nome: m.name, colore: (p.baseColorFactor ?? [1, 1, 1]).slice(0, 3).map((x) => +x.toFixed(4)), ruvido: +(p.roughnessFactor ?? 1).toFixed(2), scala: +(tr?.scale?.[0] ?? 1).toFixed(5), diff: t ? img(t) : null, nor: m.normalTexture ? img(m.normalTexture) : null, forza: m.normalTexture?.scale ?? 1 }; } }
  const suoi = { pagliaio: { colore: [1, 1, 1], ruvido: 0.95, scala: 1, diff: 'campagna/tex/pagliaio_diff.webp', nor: 'campagna/tex/pagliaio_nor.webp', forza: 0.8 }, pagliaio_fili: { colore: [1, 1, 1], ruvido: 0.95, scala: 1, diff: 'campagna/tex/pagliaio_fili_diff.webp', nor: null, forza: 1 } };
  dati.materiali = dati.nomi_materiali.map((n) => { const m = suoi[n] ? { nome: n, ...suoi[n] } : L[n + '_web']; if (!m) throw new Error('materiale mancante nel borgo: ' + n); return m; }); delete dati.nomi_materiali; }
{ const d = await tessera(`${ERBA}/ciuffo_0.png`), lin = (v) => ((v / 255 + 0.055) / 1.055) ** 2.4; let s = 0, n = 0; for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 200) { s += 0.45 * lin(d[i]) + 0.5 * lin(d[i + 1]) + 0.05 * lin(d[i + 2]); n++; } dati.luceErba = +(s / n).toFixed(4); }
fs.writeFileSync(`${DEST}/campagna.json`, JSON.stringify(dati));
const peso = (d) => fs.readdirSync(d).reduce((s, f) => s + (fs.statSync(path.join(d, f)).isFile() ? fs.statSync(path.join(d, f)).size : 0), 0);
console.log('campagna kB: geometria e dati', Math.round(peso(DEST) / 1e3), 'texture', Math.round(peso(DEST + '/tex') / 1e3), 'texture ridotte', Math.round(peso(DEST + '/tex512') / 1e3));
