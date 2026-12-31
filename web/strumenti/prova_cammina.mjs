// Prova del percorso di chi cammina (garzone; con CHI=anziano l'anziano) senza grafica: giri completi, distanza dagli ostacoli, velocita', curve, chi gli si mette davanti.
//   node strumenti/prova_cammina.mjs [giri] [griglia.json]   (griglia: .playwright-mcp/cammina/griglia.js, spazio libero ogni 10 cm)
import fs from 'node:fs'; import { Cammino as Base, TAPPE as TG, ANZIANO } from '../src/cammina.js';
const A = process.env.CHI === 'anziano', TAPPE = A ? ANZIANO.tappe : TG, SCALA = A ? 0.951 : 0.975; class Cammino extends Base { constructor(d, s) { super(d, s, 0, A ? ANZIANO : undefined); } }
const giri = +(process.argv[2] ?? 10), G = JSON.parse(fs.readFileSync(process.argv[3] ?? '../.playwright-mcp/cammina/griglia.json')), dati = JSON.parse(fs.readFileSync(`public/persone/rocketbox/${A ? 'u3' : 'u4'}_cammina.json`));
const spazio = (x, y) => G[Math.round((y + 11) * 10)]?.[Math.round((x + 6) * 10)] ?? 9;
const c = new Cammino(dati, SCALA); let t = 0, min = 9, dove, vmax = 0, vm = 0, nv = 0, saltoMax = 0, giroMax = 0, fermo = 0, fermoMax = 0, sosta = [], arrivi = [], stato = c.stato, t0 = 0, amp = [9, 0], strappo = 0, vp = 0;
while (c.giri < giri && t < giri * 400) { const p = [c.x, c.y, c.dir]; c.aggiorna(1 / 60); t += 1 / 60;
  const v = c.velocita; saltoMax = Math.max(saltoMax, Math.hypot(c.x - p[0], c.y - p[1])); giroMax = Math.max(giroMax, Math.abs(c.dir - p[2]) * 60 * 57.3 * (c.stato === 'svolta' ? 0 : 1)); strappo = Math.max(strappo, Math.abs(v - vp)); vp = v;
  if (c.stato === 'passo') { vm += v; nv++; vmax = Math.max(vmax, v); amp = [Math.min(amp[0], c.ampio), Math.max(amp[1], c.ampio)]; }
  if (Math.hypot(c.x - TAPPE[0].a[0], c.y - TAPPE[0].a[1]) > 0.8) { const q = spazio(c.x, c.y); if (q < min) { min = q; dove = [c.x.toFixed(2), c.y.toFixed(2), c.stato]; } }
  if (c.stato !== stato) { if (stato === 'sosta') sosta.push(+(t - t0).toFixed(1)); if (c.stato === 'sosta') arrivi.push(+Math.hypot(c.x - TAPPE[c.tappa].a[0], c.y - TAPPE[c.tappa].a[1]).toFixed(3)); if (stato === 'arresto' && c.stato === 'sosta') t0 = t; stato = c.stato; } }
console.log({ giri: c.giri, minuti: +(t / 60).toFixed(1), spazioMinimo: min, dove, velMedia: +(vm / nv).toFixed(2), vmax: +vmax.toFixed(2), saltoMaxMm: +(saltoMax * 1000).toFixed(1), giroMaxGradiAlSecondo: +giroMax.toFixed(0), ampiezzaPasso: amp.map((x) => +x.toFixed(2)), erroreArrivoMaxMm: Math.max(...arrivi) * 1000, soste: sosta.slice(0, 12), strappoMs: +strappo.toFixed(2) });
// visitatore: fermo in un punto della strada, che gli va incontro, di lato, da dietro
const esito = {}; for (const [nome, fa] of Object.entries({
  fermo_davanti: (c, k) => k.v ??= c.strada.in(c.s + 5).slice(0, 2), incontro: (c, k) => { k.v ??= c.strada.in(c.s + 7).slice(0, 2); const d = Math.hypot(k.v[0] - c.x, k.v[1] - c.y); if (d > 0.62) { k.v[0] += (c.x - k.v[0]) / d * 1.6 / 60; k.v[1] += (c.y - k.v[1]) / d * 1.6 / 60; } return k.v; },
  di_lato: (c, k) => { k.v ??= [c.x + Math.cos(c.dir + 1.57) * 3, c.y + Math.sin(c.dir + 1.57) * 3]; const d = Math.hypot(k.v[0] - c.x, k.v[1] - c.y); if (d > 0.62) { k.v[0] += (c.x - k.v[0]) / d * 3.2 / 60; k.v[1] += (c.y - k.v[1]) / d * 3.2 / 60; } return k.v; },
  da_dietro: (c, k) => { k.v ??= [c.x - Math.cos(c.dir) * 3, c.y - Math.sin(c.dir) * 3]; const d = Math.hypot(k.v[0] - c.x, k.v[1] - c.y); if (d > 0.62) { k.v[0] += (c.x - k.v[0]) / d * 3.2 / 60; k.v[1] += (c.y - k.v[1]) / d * 3.2 / 60; } return k.v; },
  spunta_a_1m: (c, k) => k.v ??= c.strada.in(c.s + 1.0).slice(0, 2) })) {
  const R = []; for (let p = 0; p < 40; p++) { const c = new Cammino(dati, SCALA); let t = 0; while (c.stato !== 'passo' || c.s < 2 + Math.random() * 5) c.aggiorna(1 / 60); const k = {}; let m = 9, avvic = 0; for (let i = 0; i < 60 * 8; i++) { const v = fa(c, k), a = [c.x, c.y]; c.aggiorna(1 / 60, v); const d = Math.hypot(v[0] - c.x, v[1] - c.y); m = Math.min(m, d); if (d < 0.62) avvic = Math.max(avvic, Math.hypot(v[0] - a[0], v[1] - a[1]) - d); }
    const v = k.v; let r = 0; const st = c.stato, df = Math.hypot(v[0] - c.x, v[1] - c.y); while (c.giri < 1 && r < 60 * 200) { c.aggiorna(1 / 60); r++; } R.push({ m, df, st, spinge: avvic, ok: c.giri === 1 }); }
  esito[nome] = { distanzaMinima: +Math.min(...R.map((r) => r.m)).toFixed(2), distanzaFinale: [Math.min(...R.map((r) => r.df)), Math.max(...R.map((r) => r.df))].map((x) => +x.toFixed(2)).join('-'), stati: [...new Set(R.map((r) => r.st))].join(), spinge: +Math.max(...R.map((r) => r.spinge)).toFixed(4), poiRiparte: R.filter((r) => r.ok).length + '/' + R.length }; }
console.table(esito);
