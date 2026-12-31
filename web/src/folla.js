// PROVA DI FOLLA (31/12/2026), attiva solo con ?folla=N (N = persone in tutto, comprese le sette della piazza).
// Copie provvisorie delle persone gia' approvate, con i vestiti tinti: servono a misurare quanta gente regge il sito, non a
// restare. Geometrie, texture e shader sono quelli degli originali; ogni copia ha ossa, movimento, stoffa e sguardo suoi.
// ?risparmio=0 = tutti calcolati a ogni fotogramma anche da lontano (per misurare quanto si risparmia).
import * as THREE from 'three';
import { clone as copiaScheletro } from 'three/examples/jsm/utils/SkeletonUtils.js';
import { Cammino, Passi, Sguardo } from './cammina.js';
import { sguardoVivo, ostacolo, ossaDiStoffa, PALPEBRE } from './modelli_pronti.js';

// ============================== PARAMETRI ==============================
const QUOTA_CAMMINA = 1 / 3;                // quanti camminano (garzone e anziano compresi)
const RISPARMIO = { da: 12, passo: 0.0015, max: 0.09 };   // oltre 'da' m la posa si rifa' ogni (distanza - da) * passo secondi, al piu' ogni 'max'
const STOFFA = [[18, 1], [40, 2], [Infinity, 3]];         // fino a tot m la stoffa si ricalcola a ogni posa, poi una posa su 2, su 3
const COPERTO = { da: 14, ogni: 0.12, largo: 1.3 };       // oltre 'da' m, chi e' tutto dietro case e muri (ombra compresa, con 'largo' m di margine ai lati) non si disegna; testa e vita, al centro e ai lati, si ricontrollano a ogni fotogramma, tutto il resto ogni tot secondi
// giri di chi cammina (coordinate Blender, m): andata; si torna per la stessa strada. In ordine di entrata al crescere di N
export const GIRI = [
  { nome: 'Via Maestra', punti: [[23, 1], [35, 1], [47, 1], [58, 5.5]] },
  { nome: 'Via degli Artigiani', punti: [[9, -15.5], [8, -27], [10, -37.5]] },
  { nome: 'Ponte Est', punti: [[96, 12.5], [106, 14.4], [112, 15.5], [124, 17.7], [131, 19.1]] },
  { nome: 'Vicolo della Chiesa', punti: [[-10, 14], [-9.5, 26], [-9.5, 33.5], [-6, 41]] },
  { nome: 'Via dei Nobili', punti: [[-19, 10.5], [-31, 10.5], [-43, 13.5], [-55, 18]] },
  { nome: 'Ponte Sud', destra: 0.25, punti: [[12, -58.5], [12, -68], [11.2, -76], [9.8, -82], [8.9, -88], [7.8, -98.5], [7.1, -104]] },
  { nome: 'Via del Borgo', punti: [[47, -1], [50, -13], [51, -20], [53.6, -26.5], [55.6, -31]] },
  // la ronda e' un anello: scende per Via Maestra, piazza e Artigiani, risale per la Stradella delle Mura e Via del Borgo
  { nome: 'Ronda', punti: [[104, 14], [92, 13.5], [84, 11], [72, 9], [60, 6], [48, 5], [36, 3], [24, 0.5], [13.75, -1.93], [10.5, -7.65], [8.5, -13], [8.4, -18], [8, -30], [11, -42], [11.8, -53], [13, -55.6]],
    ritorno: [[13, -55.6], [24.5, -56], [35.5, -59.5], [46.5, -62.5], [58.5, -65], [68, -67.5], [78, -55.5], [66, -43.5], [59, -35.5], [52.5, -23.5], [50.5, -17], [48.5, -6], [47.5, 1], [50, 2.5], [62, 6], [74, 7.5], [86, 10], [98, 11.5], [104, 14]] },
];
// posti di chi sta fermo: dove, verso che punto guarda
export const POSTI_FOLLA = [
  { nome: 'guardia Ponte Est', a: [126.5, 20.6], guarda: [132, 18.6] },
  { nome: 'guardia Ponte Sud', a: [9.9, -100.2], guarda: [7.6, -106] },
  { nome: 'Via Maestra, bottega', a: [32, 4.75], guarda: [35, 3.5] },
  { nome: 'sagrato', a: [-3, 45.5], guarda: [-1, 41] },
  { nome: 'pozzo degli artigiani', a: [15, -40], guarda: [17, -41.5] },
  { nome: 'Via Maestra, a meta\'', a: [55, 2], guarda: [56, 5] },
  { nome: 'Via dei Nobili', a: [-34.25, 13.75], guarda: [-36, 11] },
  { nome: 'Via del Borgo', a: [52, -15], guarda: [49.5, -14] },
  { nome: 'piazza, portico', a: [-16.25, -3.25], guarda: [-12, -2] },
  { nome: 'forno', a: [8.6, -46], guarda: [11, -45] },
  { nome: 'Via del Sagrato', a: [27.75, 48], guarda: [29, 45.5] },
  { nome: 'mercante', a: [64.75, 11.75], guarda: [66, 8] },
  { nome: 'fabbro', a: [14, -26.25], guarda: [10, -26] },
  { nome: 'piazza nord', a: [3, 12.25], guarda: [4, 8] },
  { nome: 'piazza sud', a: [-6, -11.75], guarda: [-4, -8] },
];
const FERMI = ['u1', 'd4', 'u5', 'd6', 'd5'], INCAMMINO = ['u4', 'u3'];
const TINTE = [0xffffff, 0xd8b8a0, 0xa8b8c8, 0xc8c490, 0xb0a0a0, 0xa8c0a0, 0xe0c8b0, 0x9098a8];   // moltiplicano il colore dei vestiti
const SVOLTA = { u4: ['gira_d', -112], u3: ['gira_d', -112] };
const SOSTA = [4, 9];
const DESTRA = 0.5;                         // m: chi cammina tiene la destra, cosi' chi va e chi viene non si trovano di fronte
// =======================================================================

/** ogni quanti secondi si rifa' la posa di chi sta a 'd' metri */
export const pausa = (d) => Math.min(RISPARMIO.max, Math.max(0, (d - RISPARMIO.da) * RISPARMIO.passo));

/** Materiale tinto con shader (e programma gia' compilato) dell'originale; le pieghe della tunica hanno i loro valori. */
function tinto(m, tinta) {
  const c = m.clone(), mio = { tese: null }; c.onBeforeCompile = (s, r) => { m.onBeforeCompile(s, r); if (mio.tese) s.uniforms.uTese = mio.tese; }; c.customProgramCacheKey = () => m.customProgramCacheKey();
  if (/vesti|gonna/.test(m.name)) c.color.multiply(new THREE.Color(tinta)); return { c, mio };
}

/** da una strada, i dati che servono a 'Cammino': tappe agli estremi con la svolta registrata, punti di passaggio nel mezzo */
function dati(giro, chi) {
  const A = giro.punti, B = giro.ritorno ?? [...A].reverse(), S = SVOLTA[chi], RAD = Math.PI / 180;
  const tappa = (nome, via) => { const p = via[0], d = Math.atan2(via[1][1] - p[1], via[1][0] - p[0]) - S[1] * RAD, v = [p[0] + Math.cos(d) * 2, p[1] + Math.sin(d) * 2]; return { nome, a: [...p], verso: v, sosta: SOSTA, svolta: S, mire: [[...v, 1.4], [v[0] + 0.6, v[1] - 0.4, 1.1]] }; };
  const lato = giro.destra ?? DESTRA;
  const mezzo = (via) => via.slice(1, -1).map((p, i) => { const a = via[i], b = via[i + 2], l = Math.hypot(b[0] - a[0], b[1] - a[1]); return [p[0] + (b[1] - a[1]) / l * lato, p[1] - (b[0] - a[0]) / l * lato, 0.10]; });
  return { tappe: [tappa('partenza', A), tappa('arrivo', B)], andata: mezzo(A), ritorno: mezzo(B), ritmo: chi === 'u3' ? [0.96, 1.06] : [0.88, 0.96], attesa: chi === 'u3' ? 0.88 : 0.91, dissolvi: chi === 'u3' ? 1.25 : 1 };
}

export async function creaFolla({ N, fonti, gruppo, camera, quotaSuolo, aggiungiCollisore, visitatore, respiro, altri, vista }) {
  const risparmio = new URLSearchParams(location.search).get('risparmio') !== '0', gente = [];
  const nuovi = Math.max(0, N - 7), cammina = Math.min(GIRI.length, Math.max(0, Math.round(N * QUOTA_CAMMINA) - 2), nuovi), fermi = Math.min(POSTI_FOLLA.length, nuovi - cammina);
  const suoloIn = (x, y, senza, prima) => { const q = quotaSuolo(x, y, senza); return q === null || q < -0.2 ? prima ?? 0 : q; };   // fra un'asse e l'altra del ponte si vede il fossato
  const metti = (nome, i, posto, giro) => {
    const f = fonti[nome], radice = copiaScheletro(f.scena), mesh = [], materie = new Map(); radice.traverse((o) => o.isSkinnedMesh && mesh.push(o));
    for (const m of mesh) { if (m !== mesh[0]) m.bind(mesh[0].skeleton, m.bindMatrix); if (!materie.has(m.material)) materie.set(m.material, tinto(m.material, TINTE[(i + 1) % TINTE.length])); m.material = materie.get(m.material).c; }
    const persona = new THREE.Group(); persona.name = `folla:${i}:${nome}`; persona.add(radice); persona.scale.copy(f.scala3);
    const G = { i, nome, persona, radice, t: 0, pose: i, saltata: false, da: null, cil: null, alto: f.alto };
    persona.updateMatrixWorld = function (q) { if (this.visible && !G.saltata) THREE.Group.prototype.updateMatrixWorld.call(this, q); };   // posa non rifatta: niente conti
    const sch = mesh[0].skeleton, agg = sch.update; sch.update = function () { if (!G.saltata) agg.call(this); };
    const [x, y] = giro ? giro.punti[0] : posto.a, suolo = suoloIn(x, y); G.suolo = suolo; persona.position.set(x, suolo + f.alto, -y); G.da = [x, y];
    G.sguardo = sguardoVivo(radice, PALPEBRE[nome]); G.mixer = new THREE.AnimationMixer(radice);
    G.cil = ostacolo(x, suolo, -y, f.altezza); G.fermo = G.cil.attributes.position.array.slice(); G.cil.userData.persona = true;
    if (giro) {
      ossaDiStoffa(radice); const c = G.cammino = new Cammino(f.dati, f.scala, 0, dati(giro, nome)); c.resta = 0.2 + (i % 5) * 0.7;
      G.passi = new Passi({ radice, persona, mixer: G.mixer, clip: f.clip, dati: f.dati, cammino: c, base: suolo, quota: (a, b) => { const q = quotaSuolo(a, b, G.cil); return q !== null && q < -0.2 ? null : q; } });
      for (const { mio } of materie.values()) mio.tese = G.passi.pieghe?.tese ?? null;
      G.occhiate = new Sguardo(c); G.testa = new THREE.Vector3(); persona.updateMatrixWorld(true); G.passi.posa(0, true); G.sguardo.centro(G.occhiate.testa); G.sguardo.conAltro({ centro: (v) => G.occhiate.centro(v) }, 0);
    } else {
      persona.rotation.y = Math.atan2(posto.guarda[0] - x, -(posto.guarda[1] - y));
      const a = G.mixer.clipAction(f.clip[0]); a.time = ((i * 0.37) % 1) * f.clip[0].duration; a.timeScale = 0.85 + (i % 4) * 0.05; a.play(); G.mixer.update(0);
    }
    gruppo.add(persona); aggiungiCollisore?.(G.cil, 'lana'); persona.updateMatrixWorld(true); gente.push(G);
  };
  for (let i = 0; i < cammina; i++) { metti(INCAMMINO[i % 2], i, null, GIRI[i]); await respiro?.(); }
  for (let i = 0; i < fermi; i++) { metti(FERMI[i % FERMI.length], cammina + i, POSTI_FOLLA[i], null); await respiro?.(); }
  const palla = new THREE.Sphere(new THREE.Vector3(), 5);
  /** chi deve far passare: il visitatore o chi cammina ed e' entrato prima (mai aspettarsi a vicenda) */
  const davanti = (G, v) => {
    const c = G.cammino; let m = v ? [v.x, -v.z, v.y] : null, d = m ? Math.hypot(m[0] - c.x, m[1] - c.y) : 5;
    for (const q of altri().concat(gente)) { if (q === G) break; if (!q.cammino) continue; const e = Math.hypot(q.cammino.x - c.x, q.cammino.y - c.y); if (e < 5 && e < d) { d = e; m = [q.cammino.x, q.cammino.y, q.suolo + 1.6]; } }
    return m;
  };
  const q = new THREE.Vector3(), o = new THREE.Vector3(), lato = new THREE.Vector3();
  /** tutto coperto? Prova testa, vita e piedi, al centro e ai due lati, e la punta dell'ombra: basta un punto scoperto e si disegna */
  const nascosto = (p, k, dt) => {
    const s = p.userData.coperto ??= { si: false, t: (k % 6) * 0.02, muri: Array.from({ length: 18 }, () => ({ g: null })) }, c = p.position, d = c.distanceTo(camera.position); if (d < COPERTO.da) return s.si = false;
    s.t += dt; const tutto = s.t >= COPERTO.ogni; if (!tutto && !s.si) return false; if (tutto) s.t = 0; lato.set(c.z - camera.position.z, 0, camera.position.x - c.x).normalize(); let n = 0;
    for (const y of tutto ? [1.5, 0.9, 1.75, 0.1] : [1.5, 0.9]) for (const l of [0, 1, -1]) { q.copy(c).addScaledVector(lato, l * COPERTO.largo); q.y += y; if (!vista.coperto(q, s.muri[n++])) return s.si = false; }
    if (!tutto) return true;
    for (const a of [0.9, 1.75]) for (const l of [0, 1, -1]) { vista.ombra(c, a, o); o.addScaledVector(lato, l * 0.5); o.y = c.y + 0.12; if (!vista.coperto(o, s.muri[n++])) return s.si = false; }
    return s.si = true;
  };
  return { gente, risparmio, nascosto, pausa, cammina, fermi, pose: 0,
    aggiorna(dt, piramide) {
      const v = visitatore(); this.pose = 0;
      for (const G of gente) {
        const p = G.persona, c = G.cammino; G.t += dt; let dv = null;
        if (c) {   // la posizione va avanti sempre, anche fuori vista
          const ox = c.x, oy = c.y; dv = davanti(G, v); c.aggiorna(dt, dv);
          if (c.x !== ox || c.y !== oy) {
            const a = G.cil.attributes.position.array; for (let k = 0; k < a.length; k += 3) { a[k] = c.x + G.fermo[k] - G.da[0]; a[k + 2] = -c.y + G.fermo[k + 2] + G.da[1]; } G.cil.boundsTree.refit(); G.cil.computeBoundingBox();
            if ((G.tq = (G.tq ?? 0) + dt) > 0.12) { G.tq = 0; G.meta = suoloIn(c.x, c.y, G.cil, G.meta); } G.suolo += ((G.meta ?? G.suolo) - G.suolo) * (1 - Math.exp(-dt / 0.15));
          }
          palla.center.set(c.x, G.suolo + 0.9, -c.y);
        } else palla.center.copy(p.position).setY(G.suolo + 0.9);
        p.position.x = palla.center.x; p.position.z = palla.center.z; const vede = piramide.intersectsSphere(palla) && !(this.risparmio && nascosto(p, G.i, dt)); if (!vede) { p.visible = false; continue; }
        const torna = !p.visible, d = palla.center.distanceTo(camera.position); p.visible = true;
        G.saltata = !torna && this.risparmio && G.t < pausa(d); if (G.saltata) continue;
        const t = G.t; G.t = 0; G.pose++; this.pose++;
        if (c) { p.position.y = G.suolo + G.alto; G.passi.base = G.suolo; const ogni = this.risparmio ? STOFFA.find(([m]) => d < m)[1] : 1; G.passi.posa(Math.min(t, 0.1), t > 0.3, G.pose % ogni === 0); G.sguardo.centro(G.testa); G.occhiate.aggiorna(t, G.testa, dv, G.suolo); }
        else G.mixer.update(t);
        G.sguardo.aggiorna(t);
      }
    } };
}
