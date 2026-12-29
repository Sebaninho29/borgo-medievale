// Controllo dei rami degli alberi del sito (versione da vicino): ogni ramo deve nascere dentro un altro ramo (o da terra)
// e finire a punta, non tagliato; il bordo della base non deve sporgere dal padre (gradino) e nessun ciuffo di foglie deve
// tagliare un ramo grosso (da vicino sembra spezzato). Uso (da web/): node strumenti/prova_rami.mjs [file.glb]   esce con 1 se trova difetti
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { dequantize } from "@gltf-transform/functions";
import { MeshoptDecoder } from 'meshoptimizer';
const file = process.argv[2] || 'public/citta/campagna/alberi.glb'; await MeshoptDecoder.ready;
const doc = await new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.decoder': MeshoptDecoder }).read(file);
await doc.transform(dequantize()); let difetti = 0;
for (const nodo of doc.getRoot().listNodes()) { const nome = nodo.getName(); if (!nome.endsWith('_tronco')) continue;
  const p = nodo.getMesh().listPrimitives()[0], A = p.getAttribute('POSITION'), I = p.getIndices().getArray(), M = nodo.getWorldMatrix(), n = A.getCount(), P = [];
  for (let i = 0; i < n; i++) { const e = A.getElement(i, []); P.push([0, 1, 2].map((k) => M[k] * e[0] + M[4 + k] * e[1] + M[8 + k] * e[2] + M[12 + k])); }
  // tubi = pezzi connessi (vertici uguali saldati)
  const su = [...Array(n).keys()], cap = (i) => { while (su[i] !== i) i = su[i] = su[su[i]]; return i; }, uni = (a, b) => { su[cap(a)] = cap(b); };
  for (let i = 0; i < I.length; i += 3) { uni(I[i], I[i + 1]); uni(I[i], I[i + 2]); }
  const tubi = new Map(); for (let i = 0; i < n; i++) (tubi.get(cap(i)) || tubi.set(cap(i), []).get(cap(i))).push(i);
  // anelli di un tubo: bordi aperti (lati usati una volta sola, dopo aver saldato la cucitura delle UV)
  const chiave = new Map(), id = P.map((q) => { const k = q.map((v) => Math.round(v * 2000)).join(); if (!chiave.has(k)) chiave.set(k, chiave.size); return chiave.get(k); });
  const pos = []; id.forEach((k, i) => { pos[k] = P[i]; });
  const lati = new Map(); for (let i = 0; i < I.length; i += 3) for (const [a, b] of [[0, 1], [1, 2], [2, 0]]) { const u = id[I[i + a]], v = id[I[i + b]]; if (u === v) continue; const t = cap(I[i]), k = t + ':' + Math.min(u, v) + ':' + Math.max(u, v); lati.set(k, (lati.get(k) || 0) + 1); }
  const bordi = new Map(); for (const [k, c] of lati) if (c === 1) { const [t, u, v] = k.split(':').map(Number); (bordi.get(t) || bordi.set(t, []).get(t)).push([u, v]); }
  // segmenti con raggio di tutti i tubi: assi ricavati dai triangoli (distanza punto-superficie piu' prova dentro/fuori con la normale)
  const tri = []; for (let i = 0; i < I.length; i += 3) tri.push([cap(I[i]), P[I[i]], P[I[i + 1]], P[I[i + 2]]]);
  const sot = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], cro = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], lun = (a) => Math.hypot(...a);
  const dentroDi = (q, t) => { const w = new Map(); for (const [u, a, b, c] of tri) { if (u === t) continue; const A = sot(a, q), B = sot(b, q), C = sot(c, q), x = lun(A), y = lun(B), z = lun(C); w.set(u, (w.get(u) || 0) + 2 * Math.atan2(dot(A, cro(B, C)), x * y * z + dot(A, B) * z + dot(B, C) * x + dot(C, A) * y)); } return Math.max(0, ...[...w.values()].map(Math.abs)) > 2 * Math.PI; };
  const vicino = (q, a, b, c) => { const ab = sot(b, a), ac = sot(c, a), aq = sot(q, a), N = cro(ab, ac), nn = dot(N, N); if (nn > 1e-16) { const v = dot(cro(aq, ac), N) / nn, w = dot(cro(ab, aq), N) / nn; if (v >= 0 && w >= 0 && v + w <= 1) { const d = dot(aq, N) / Math.sqrt(nn); return [Math.abs(d), d]; } }
    let m = Infinity; for (const [x, y] of [[a, b], [b, c], [c, a]]) { const xy = sot(y, x), t = Math.max(0, Math.min(1, dot(sot(q, x), xy) / (dot(xy, xy) || 1))); m = Math.min(m, lun([q[0] - x[0] - t * xy[0], q[1] - x[1] - t * xy[1], q[2] - x[2] - t * xy[2]])); } return [m, dot(sot(q, a), N)]; };
  let staccati = [], tagliati = [], gradini = 0;
  for (const [t, vs] of tubi) { const giri = []; const resto = (bordi.get(t) || []).slice();   // giri del bordo: di solito base e punta
    while (resto.length) { const g = new Set(resto.pop()); let c = true; while (c) { c = false; for (let i = resto.length - 1; i >= 0; i--) if (g.has(resto[i][0]) || g.has(resto[i][1])) { g.add(resto[i][0]); g.add(resto[i][1]); resto.splice(i, 1); c = true; } } giri.push([...g]); }
    const info = giri.map((g) => { const c = [0, 1, 2].map((k) => g.reduce((s, i) => s + pos[i][k], 0) / g.length); return { g, c, r: g.reduce((s, i) => s + lun(sot(pos[i], c)), 0) / g.length }; });
    for (const e of info) { let m = [Infinity, 1]; for (const [u, a, b, c] of tri) { if (u === t || Math.abs(a[0] - e.c[0]) > 1.5 || Math.abs(a[1] - e.c[1]) > 1.5 || Math.abs(a[2] - e.c[2]) > 1.5) continue; const d = vicino(e.c, a, b, c); if (d[0] < m[0]) m = d; }
      // dentro un altro ramo? angolo solido con cui ogni tubo circonda il punto (sicuro anche sulle pieghe, il segno della normale no)
      e.vuoto = e.c[1] < 0.15 || dentroDi(e.c, t) ? 0 : m[0]; }
    // un capo e' una base se sta dentro un altro ramo o a terra; il capo migliore e' la base, gli altri sono punte
    info.sort((a, b) => a.vuoto - b.vuoto || b.r - a.r); const [base, ...punte] = info; if (!base) continue;
    if (base.vuoto > base.r + 0.002) staccati.push(+(base.vuoto * 100).toFixed(1));
    if (base.c[1] > 0.15 && base.g.filter((i) => !dentroDi(pos[i], t)).length > 0) gradini++;
    for (const q of punte) if (q.r > 0.009 && q.vuoto > 0) tagliati.push(+(q.r * 200).toFixed(1)); }
  // ciuffi contro rami: lati dei triangoli dei rami grossi (raggio locale > 3,5 cm: lato lungo il ramo) che bucano un ciuffo nella parte piena
  const ch = doc.getRoot().listNodes().find((x) => x.getName() === nome.replace('tronco', 'chioma')); let lame = 0;
  if (ch) { const q = ch.getMesh().listPrimitives()[0].getAttribute('POSITION'), m = ch.getWorldMatrix(), Q = []; for (let i = 0; i < q.getCount(); i++) { const e = q.getElement(i, []); Q.push([0, 1, 2].map((k) => m[k] * e[0] + m[4 + k] * e[1] + m[8 + k] * e[2] + m[12 + k])); }
    const segm = []; for (const [, a, b, c] of tri) for (const [x, y] of [[a, b], [b, c], [c, a]]) segm.push([x, y]);
    for (let i = 0; i < Q.length; i += 4) { const [a, b, , d] = Q.slice(i, i + 4), u = sot(b, a), v = sot(d, a), n = cro(u, v), uu = dot(u, u), vv = dot(v, v); let mn = 9, mx = -9, k = 0;
      for (const [x, y] of segm) { const dx = dot(sot(x, a), n), dy = dot(sot(y, a), n); if (dx * dy >= 0) continue; const f = dx / (dx - dy), h = [0, 1, 2].map((j) => x[j] + f * (y[j] - x[j]) - a[j]), s1 = dot(h, u) / uu, s2 = dot(h, v) / vv; if (s1 < 0.2 || s1 > 0.8 || s2 < 0.2 || s2 > 0.8) continue; k++; const l = s1 * Math.sqrt(uu) * 1; mn = Math.min(mn, l); mx = Math.max(mx, l); }
      if (k >= 6 && mx - mn > 0.09) lame++; } }
  difetti += staccati.length + tagliati.length + gradini + lame; const mx = (a) => a.length ? Math.max(...a) : 0;
  console.log(nome.padEnd(22), 'rami', String(tubi.size).padStart(4), ' staccati', String(staccati.length).padStart(3), `(max ${mx(staccati)} cm)`, ' punte tagliate', String(tagliati.length).padStart(3), `(max ${mx(tagliati)} cm di diametro)`, ' gradini', gradini, ' ciuffi che tagliano un ramo', lame, ' triangoli', I.length / 3); }
process.exitCode = difetti ? 1 : 0;
