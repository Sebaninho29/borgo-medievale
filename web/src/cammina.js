// Il garzone che va dal carretto al banco del pane e ritorno (prova del 30/12/2026). Movimento registrato della libreria
// Microsoft Rocketbox (MIT, public/persone/rocketbox/LICENSE.md): attesa, svolta, passo, arresto, partenza.
// 'Cammino' decide dove sta e quale registrazione si vede (coordinate Blender, metri; senza three: si prova da solo con
// strumenti/prova_cammina.mjs); 'Passi' mette in posa il modello e tiene fermi a terra i piedi che appoggiano.
import { Gonna } from './gonna.js';
import { Mantello } from './mantello.js';
import { Pieghe } from './pieghe.js';
import * as THREE from 'three';

// ============================== PARAMETRI ==============================
export const TAPPE = [
  { nome: 'carretto', a: [12.75, -3.70], verso: [14.20, -4.25], sosta: [15, 25], svolta: ['gira_d', -112], mire: [[13.75, -4.85, 0.95], [13.95, -4.45, 0.98], [13.55, -5.15, 0.90]] },
  { nome: 'pane', a: [-1.25, -5.98], verso: [-1.95, -7.20], sosta: [10, 20], svolta: ['gira_s', 118], mire: [[-1.75, -7.75, 1.05], [-1.05, -7.65, 1.00], [-2.35, -7.80, 1.08]] },
];
// punti di passaggio fra una tappa e l'altra: [x, y, scarto casuale di lato]
export const ANDATA = [[11.40, -4.80, 0.05], [11.05, -6.50, 0.10], [9.30, -7.55, 0.12], [7.40, -6.65, 0.04], [6.10, -4.85, 0.10], [3.6, -4.55, 0.20], [1.0, -4.55, 0.12], [-0.65, -5.05, 0.05]];
export const RITORNO = [[0.6, -5.40, 0.08], [2.6, -4.65, 0.20], [5.35, -4.55, 0.12], [6.75, -5.95, 0.05], [8.15, -7.35, 0.05], [9.95, -7.45, 0.12], [11.35, -6.15, 0.08], [11.75, -4.70, 0.03], [12.05, -3.75, 0.02]];
const RITMO = [0.88, 0.96];                 // velocita' della registrazione del passo (1 = 1,32 m/s): da 1,15 a 1,26 m/s
// l'anziano (31/12/2026): dal banco della frutta alla fontana e ritorno. Passo lento registrato (0,78 m/s sul suo corpo)
export const ANZIANO = {
  tappe: [
    { nome: 'frutta', a: [11.00, 3.15], verso: [11.55, 1.95], sosta: [30, 60], svolta: ['gira_d', -112], mire: [[10.85, 1.45, 1.02], [11.25, 1.55, 1.00], [10.55, 1.50, 1.02]] },
    { nome: 'fontana', a: [3.75, 1.75], verso: [0.35, -0.10], sosta: [20, 40], svolta: ['gira_d', -118], mire: [[1.6, 0.9, 0.70], [1.2, -0.2, 0.75], [0, 0, 1.7]] },
  ],
  andata: [[10.45, 3.62, 0.02], [9.60, 3.12, 0.04], [8.60, 2.78, 0.10], [6.90, 2.55, 0.18], [5.20, 2.35, 0.10]],
  ritorno: [[3.98, 2.70, 0.04], [4.90, 3.25, 0.10], [6.60, 3.00, 0.15], [8.40, 2.80, 0.10], [9.50, 3.10, 0.04], [10.35, 3.58, 0.02]],
  ritmo: [0.96, 1.06], attesa: 0.88, dissolvi: 1.25,
};
const SBANDA = 0.62;                         // quanto sono morbide le curve (m)
const LARGO = 0.80, FERMO_A = 1.20;          // visitatore: mezza corsia che deve essere libera; distanza a cui si ferma (m, da centro a centro)
const VEDE = 4.5, RIPARTE = [0.8, 1.6];      // quanto avanti guarda (m); secondi di via libera prima di ripartire
const AGGIRA = 0.90;                         // quanto si tiene largo da chi gli sta di fronte e aspetta anche lui (m)
const ATTESA_PARI = 2.5;                      // secondi di attesa reciproca prima di girargli attorno
const MINIMO = 0.74;                         // non si avvicina mai di piu' (m): non spinge
const DISSOLVI = { gira_d: 0.18, gira_s: 0.18, passo: 0.22, parti: 0.30, ferma: 0.20, ferma_d: 0.20, attesa: 0.55 };   // secondi
const STACCO = 7;                            // fotogrammi prima della fine in cui svolta e partenza lasciano il posto al passo
const OCCHIATE = [3, 7], OCCHIATA = [0.9, 1.7];   // secondi fra un'occhiata ai banchi e l'altra, e quanto dura
const BANCHI = [[9.2, -4.4, 1.0], [4.2, -7.3, 1.0], [10.9, 0.3, 1.0], [-8.5, -5.2, 1.0], [2.0, 8.0, 1.2], [8.0, 5.2, 1.2], [-1.9, -7.8, 1.0], [0, 0, 1.6]];
// =======================================================================

const RAD = Math.PI / 180, tra = ([a, b]) => a + Math.random() * (b - a), giro = (a) => Math.atan2(Math.sin(a), Math.cos(a)), entro = (x, a, b) => Math.max(a, Math.min(b, x)), dolce = (x) => x * x * (3 - 2 * x);

/** Curva morbida per i punti dati, con direzione di partenza e di arrivo; un punto ogni 2 cm con la direzione. */
export function traccia(punti, dirA, dirB) {
  const P = [...punti], n = P.length, L = 0.25;   // punti fantasma: la curva parte e arriva nella direzione voluta
  const Q = [P[0], [P[0][0] + Math.cos(dirA) * L, P[0][1] + Math.sin(dirA) * L], ...P.slice(1, n - 1), [P[n - 1][0] - Math.cos(dirB) * L, P[n - 1][1] - Math.sin(dirB) * L], P[n - 1]];
  const linea = []; for (let i = 0; i < Q.length - 1; i++) { const d = Math.hypot(Q[i + 1][0] - Q[i][0], Q[i + 1][1] - Q[i][1]), k = Math.max(1, Math.round(d / 0.02)); for (let j = 0; j < k; j++) linea.push([Q[i][0] + (Q[i + 1][0] - Q[i][0]) * j / k, Q[i][1] + (Q[i + 1][1] - Q[i][1]) * j / k]); } linea.push(P[n - 1]);
  // spigoli arrotondati: media pesata con gli estremi prolungati dritti
  const s = SBANDA / 0.02, r = Math.round(3 * s), w = []; let tot = 0; for (let j = -r; j <= r; j++) { w.push(Math.exp(-0.5 * (j / s) ** 2)); tot += w[w.length - 1]; }
  const N = linea.length, a = (i) => i < 0 ? [linea[0][0] + Math.cos(dirA) * 0.02 * i, linea[0][1] + Math.sin(dirA) * 0.02 * i] : i >= N ? [linea[N - 1][0] + Math.cos(dirB) * 0.02 * (i - N + 1), linea[N - 1][1] + Math.sin(dirB) * 0.02 * (i - N + 1)] : linea[i];
  const M = linea.map((_, i) => { let x = 0, y = 0; for (let j = -r; j <= r; j++) { const q = a(i + j); x += q[0] * w[j + r]; y += q[1] * w[j + r]; } return [x / tot, y / tot]; });
  for (const [e, vero] of [[0, P[0]], [N - 1, P[n - 1]]]) { const dx = vero[0] - M[e][0], dy = vero[1] - M[e][1]; for (let i = 0; i < Math.min(N, 70); i++) { const k = 1 - dolce(i / 70), q = M[e ? N - 1 - i : i]; q[0] += dx * k; q[1] += dy * k; } }   // parte e arriva nei punti esatti
  const S = [0]; for (let i = 1; i < N; i++) S.push(S[i - 1] + Math.hypot(M[i][0] - M[i - 1][0], M[i][1] - M[i - 1][1]));
  const lungo = S[N - 1], out = [], K = Math.max(2, Math.round(lungo / 0.02)); let j = 0;
  for (let i = 0; i <= K; i++) { const t = lungo * i / K; while (j < N - 2 && S[j + 1] < t) j++; const u = (t - S[j]) / Math.max(1e-9, S[j + 1] - S[j]); out.push([M[j][0] + (M[j + 1][0] - M[j][0]) * u, M[j][1] + (M[j + 1][1] - M[j][1]) * u, 0]); }
  let prima = dirA; for (let i = 0; i <= K; i++) { const p = out[Math.max(0, i - 4)], q = out[Math.min(K, i + 4)]; prima += giro(Math.atan2(q[1] - p[1], q[0] - p[0]) - prima); out[i][2] = prima; }
  const e0 = giro(dirA - out[0][2]), e1 = giro(dirB - out[K][2]); for (let i = 0; i <= K; i++) out[i][2] += e0 * (1 - dolce(entro(i / 45, 0, 1))) + e1 * (1 - dolce(entro((K - i) / 45, 0, 1)));
  const passo = lungo / K; return { lungo, passo, punti: out, in(s) { const x = entro(s / passo, 0, K), i = Math.min(K - 1, Math.floor(x)), u = x - i, a = out[i], b = out[i + 1]; return [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u]; } };
}

const GARZONE = { tappe: TAPPE, andata: ANDATA, ritorno: RITORNO, ritmo: RITMO, attesa: 0.91, dissolvi: 1 };

export class Cammino {
  constructor(dati, scala, tappa = 0, chi = GARZONE) {
    this.chi = chi; this.N = dati.ciclo ?? 32; this.stacco = Math.round(STACCO * this.N / 32); this.dati = dati; this.scala = scala; this.fps = dati.fps; this.giri = 0; this.tappa = tappa; const T = chi.tappe[tappa];
    this.x = T.a[0]; this.y = T.a[1]; this.dir = Math.atan2(T.verso[1] - T.a[1], T.verso[0] - T.a[0]);
    // velocita' della registrazione, fotogramma per fotogramma, nel sistema del corpo (m a fotogramma)
    this.vel = {}; for (const [n, c] of Object.entries(dati.clip)) { const R = c.radice; this.vel[n] = R.slice(1).map((q, i) => { const p = R[i], a = -(p[2] + q[2]) / 2, dx = q[0] - p[0], dy = q[1] - p[1]; return [(dx * Math.cos(a) - dy * Math.sin(a)) * scala, (dx * Math.sin(a) + dy * Math.cos(a)) * scala, q[2] - p[2]]; }); }
    this.mezzo = this.avanza('passo', 0, this.N / 2); this.arresto = this.avanza('ferma', 0, this.durata('ferma'));
    this.strati = [{ nome: 'attesa', f: 0, a: 1 }]; this.ampio = 1; this.vuole = 1; this.ritmo = 1; this.velocita = 0; this.attesaLibera = 0;
    this.stato = 'sosta'; this.resta = tra(T.sosta); this.visto = null; this.eventi = [];
  }
  durata(n) { return n === 'attesa' ? Infinity : this.dati.clip[n].radice.length - 1; }
  /** strada percorsa in avanti fra due fotogrammi di una registrazione */
  avanza(n, da, a) { const v = this.vel[n]; let s = 0; for (let i = Math.floor(da); i < a; i++) { const q = v[n === 'passo' ? i % v.length : Math.min(v.length - 1, i)], k = Math.min(i + 1, a) - Math.max(i, da); s += Math.max(0, Math.hypot(q[0], q[1]) * Math.sign(q[0])) * k; } return s; }
  metti(nome, f = 0) { this.strati.push({ nome, f, a: 0 }); }
  get ultimo() { return this.strati[this.strati.length - 1]; }
  /** pesi finali delle registrazioni in vista */
  pesi() { let resto = 1; const o = []; for (let i = this.strati.length - 1; i >= 0; i--) { const s = this.strati[i], w = i ? dolce(s.a) * resto : resto; if (w > 1e-4) o.push({ s, w }); resto -= w; } return o; }
  /** strada per la prossima tappa: prima la svolta registrata (allungata o accorciata all'angolo giusto), poi la curva */
  parte() {
    const T = this.chi.tappe[this.tappa], N = this.chi.tappe[1 - this.tappa], [nome, gradi] = T.svolta, v = this.vel[nome], fine = v.length - this.stacco; let y = 0; for (let i = 0; i < fine; i++) y += v[i][2]; const k = gradi * RAD / y;
    let x = this.x, z = this.y, d = this.dir; const Q = [[x, z, d]]; for (let i = 0; i < fine; i++) { const h = d + v[i][2] * k / 2; x += v[i][0] * Math.cos(h) - v[i][1] * Math.sin(h); z += v[i][0] * Math.sin(h) + v[i][1] * Math.cos(h); d += v[i][2] * k; Q.push([x, z, d]); }
    const via = (this.tappa ? this.chi.ritorno : this.chi.andata), arr = Math.atan2(N.verso[1] - N.a[1], N.verso[0] - N.a[0]); let prec = [x, z];
    const P = [[x, z], ...via.map(([a, b, s], i) => { const q = via[i + 1] ?? N.a, l = Math.hypot(q[0] - prec[0], q[1] - prec[1]), e = (Math.random() * 2 - 1) * s, n = [-(q[1] - prec[1]) / l, (q[0] - prec[0]) / l]; prec = [a, b]; return [a + n[0] * e, b + n[1] * e]; }), [...N.a]];
    this.strada = traccia(P, d, arr); this.curva = Q; this.s = 0; this.ritmo = tra(this.chi.ritmo); this.fine = fine; this.ampio = this.vuole = 1;
    this.stato = 'svolta'; this.metti(nome);
  }
  /** distanza lungo la strada a cui conviene fermarsi per chi sta davanti (Infinity = libera) */
  libera(v, da = 0) {
    if (!v || !this.strada || (Math.cos(Math.atan2(v[1] - this.y, v[0] - this.x) - this.dir) < -0.1 && this.stato !== 'sosta')) return Infinity; let primo = Infinity, dentro = false;
    for (let d = da; d <= VEDE && this.s + d <= this.strada.lungo + 0.01; d += 0.1) { const p = this.strada.in(this.s + d), q = Math.hypot(p[0] - v[0], p[1] - v[1]); if (q < FERMO_A && primo === Infinity) primo = d; if (q < LARGO) { dentro = true; break; } if (q >= FERMO_A) primo = Infinity; }
    return dentro ? primo : Infinity;
  }
  aggiorna(dt, visitatore = null) { for (let r = dt; r > 1e-6; r -= 1 / 60) this.passo(Math.min(r, 1 / 60), visitatore); }
  passo(dt, vis) {
    const df = dt * this.fps * (this.stato === 'svolta' ? 1 : this.ritmo), prima = this.ultimo.f; this.visto = null;
    for (const s of this.strati) { s.f += s.nome === 'attesa' ? dt : df; if (s.nome !== 'passo') s.f = Math.min(s.f, this.durata(s.nome)); s.a = Math.min(1, s.a + dt / (DISSOLVI[s.nome] * this.chi.dissolvi)); }
    const pieno = this.strati.findLastIndex((s) => s.a >= 1); if (pieno > 0) this.strati.splice(0, pieno);
    const u = this.ultimo, vicino = vis ? Math.hypot(vis[0] - this.x, vis[1] - this.y) : Infinity, davanti = vis ? Math.abs(giro(Math.atan2(vis[1] - this.y, vis[0] - this.x) - this.dir)) : 9;
    let nx = this.x, ny = this.y, nd = this.dir;
    if (this.stato === 'sosta') {
      if (vicino < 2 && davanti < 1.0) this.visto = 'forse';
      if ((this.resta -= dt) <= 0) {
        const s0 = Object.assign({}, { strada: this.strada, s: this.s }); this.parte();
        const libero = vicino > 1.05 && this.libera(vis) > 2.2; if (!libero) { this.strati.pop(); Object.assign(this, s0); this.stato = 'sosta'; this.resta = 0.7; }   // qualcuno sulla strada: aspetta ancora un po'
      }
    } else if (this.stato === 'svolta') {
      const i = Math.min(this.fine, u.f), j = Math.min(this.fine - 1, Math.floor(i)), k = i - j, a = this.curva[j], b = this.curva[j + 1]; nx = a[0] + (b[0] - a[0]) * k; ny = a[1] + (b[1] - a[1]) * k; nd = a[2] + (b[2] - a[2]) * k;
      if (u.f >= this.fine) { this.stato = 'passo'; this.metti('passo', (u.f + this.dati.aggancio[u.nome]) % this.N); }
      else if (vis && Math.hypot(vis[0] - nx, vis[1] - ny) < MINIMO && Math.hypot(vis[0] - nx, vis[1] - ny) < vicino) { this.curva = this.curva.map((q) => [q[0] - nx + this.x, q[1] - ny + this.y, q[2]]); this.spostata = true; nx = this.x; ny = this.y; }   // gli si e' messo addosso: gira senza avanzare
      if (this.stato === 'passo' && this.spostata) { this.spostata = false; this.riprendiStrada(nx, ny, nd); }
    } else {   // sulla strada: partenza, passo, arresto
      let v = 0; for (const { s, w } of this.pesi()) if (s.nome !== 'attesa') { const V = this.vel[s.nome], q = V[s.nome === 'passo' ? Math.floor(s.f) % V.length : Math.min(V.length - 1, Math.floor(s.f))]; if (s.f < this.durata(s.nome) || s.nome === 'passo') v += w * Math.max(0, q[0]) * df / dt; }
      const R = this.strada.lungo - this.s, stop = this.libera(vis);
      if (this.stato === 'parti' && u.f >= this.durata('parti') - this.stacco) { this.stato = 'passo'; this.metti('passo', (u.f + this.dati.aggancio.parti) % this.N); }
      else if (this.stato === 'passo') {
        const n = this.N, m2 = n / 2, f = u.f % n, meta = (f - 1 + n) % m2, D = this.arresto * 1.0;   // l'arresto comincia uguale al passo: si puo' entrare nei primi fotogrammi di ogni mezzo passo
        const nuovo = Math.floor((u.f - 1 + n) / m2) !== Math.floor((prima - 1 + n) / m2);
        const entra = (causa) => { const nome = Math.floor(((f - 1 + n) % n) / m2) ? 'ferma_d' : 'ferma'; this.metti(nome, meta); this.stato = 'arresto'; this.causa = causa; };
        if (nuovo) { const m = Math.max(0, Math.round((R - D) / this.mezzo)); this.vuole = m ? entro((R - D) / (m * this.mezzo), 0.85, 1.15) : this.vuole; if (!m) entra('arrivo'); }
        if (this.stato === 'passo' && stop < D + this.mezzo * (1 - meta / m2) + 0.15 && meta < 10 * n / 32) entra('visitatore');
      }
      if (this.stato === 'arresto') {   // il passo si accorcia quanto serve per fermarsi nel punto giusto
        const manca = this.avanza(this.ultimo.nome, this.ultimo.f, this.durata('ferma')), meta = this.causa === 'arrivo' ? R : Math.min(R, stop === Infinity ? manca * this.ampio : stop); this.vuole = manca > 0.02 ? entro(meta / manca, this.causa === 'arrivo' ? 0.4 : 0.05, 1.3) : this.ampio;
        if (this.ultimo.f >= this.durata('ferma') - 3) { const arrivato = R < 0.30; this.metti('attesa', Math.random() * 10); if (arrivato) { this.tappa = 1 - this.tappa; if (!this.tappa) this.giri++; this.stato = 'sosta'; this.resta = tra(this.chi.tappe[this.tappa].sosta); this.strada = null; } else { this.stato = 'aspetta'; this.attesaLibera = tra(RIPARTE); } this.eventi.push([arrivato ? 'arrivato' : 'fermato', this.x, this.y]); }
      }
      if (this.stato === 'aspetta') {
        this.visto = 'visitatore';
        if (vicino > 1.0 && this.libera(vis) > Math.min(2.4, R)) { if ((this.attesaLibera -= dt) <= 0) { this.stato = 'parti'; this.ampio = this.vuole = entro(R / (this.arresto + this.avanza('parti', 0, this.durata('parti'))), 0.35, 1); this.metti('parti'); } } else this.attesaLibera = Math.max(this.attesaLibera, RIPARTE[0]);
      } else if (this.stato === 'arresto' && this.causa === 'visitatore') this.visto = 'visitatore';
      if (this.strada) {
        this.ampio += (this.vuole - this.ampio) * (1 - Math.exp(-dt / (this.stato === 'arresto' ? 0.07 : 0.18))); const s = Math.min(this.strada.lungo, this.s + v * this.ampio * dt), p = this.strada.in(s), d2 = vis ? Math.hypot(vis[0] - p[0], vis[1] - p[1]) : 9;
        if (d2 >= MINIMO || d2 >= vicino) { this.s = s; [nx, ny, nd] = p; }
      }
    }
    this.velocita = Math.hypot(nx - this.x, ny - this.y) / dt; this.x = nx; this.y = ny; this.dir = nd;
  }
  /** Fermo di fronte a qualcuno che a sua volta aspetta: gli gira attorno, se di lato c'e' posto. v = [x, y] dell'altro; spazio(x, y) = metri liberi attorno a un punto. */
  aggira(v, spazio) {
    const o = this.strada; if (!o || o.lungo - this.s < 1.5) return false; let k = this.s, m = 9; for (let s = this.s; s <= Math.min(o.lungo, this.s + 3); s += 0.05) { const p = o.in(s), q = Math.hypot(p[0] - v[0], p[1] - v[1]); if (q < m) { m = q; k = s; } }
    const p = o.in(k), l = (v[0] - p[0]) * -Math.sin(p[2]) + (v[1] - p[1]) * Math.cos(p[2]);   // l > 0: l'altro sta alla sua sinistra
    for (const lato of l >= 0 ? [-1, 1] : [1, -1]) {
      const largo = AGGIRA + lato * l, P = [[this.x, this.y]]; let ok = true;
      for (let s = this.s + 0.5; s < o.lungo - 0.6; s += 0.5) { const q = o.in(s), e = Math.exp(-0.5 * ((s - k) / 0.95) ** 2) * largo * lato, a = [q[0] - Math.sin(q[2]) * e, q[1] + Math.cos(q[2]) * e]; if (Math.abs(e) > 0.05 && spazio(...a) < 0.36) { ok = false; break; } P.push(a); }
      if (!ok) continue; const T = traccia([...P, o.in(o.lungo).slice(0, 2)], this.dir, o.in(o.lungo)[2]); let min = 9; for (let s = 0; s < Math.min(T.lungo, 4); s += 0.1) { const q = T.in(s); min = Math.min(min, Math.hypot(q[0] - v[0], q[1] - v[1])); }
      if (min < 0.62) continue; this.strada = T; this.s = 0; return true;
    }
    return false;
  }
  riprendiStrada(x, y, d) { const o = this.strada, r = [[x, y]]; for (let s = 1.2; s < o.lungo - 0.6; s += 1.0) r.push(o.in(s).slice(0, 2)); r.push(o.in(o.lungo).slice(0, 2)); this.strada = traccia(r, d, o.in(o.lungo)[2]); this.s = 0; }
}

/**
 * Chi deve far passare 'io' (chi cammina): il piu' vicino, entro 5 m, fra il visitatore e gli altri che camminano. altri: [{ cammino, suolo }].
 * Se l'altro sta fermo anche lui, dopo ATTESA_PARI secondi 'io' gli gira attorno; se di lato non c'e' posto riprova, e alla fine passa per primo.
 */
export function chiPassa(io, visitatore, altri, dt, spazio) {
  const c = io.cammino, P = io.precedenza ??= { chi: null, t: 0, prove: 0 }, dist = (q) => Math.hypot(q.cammino.x - c.x, q.cammino.y - c.y); let m = visitatore, d = m ? Math.hypot(m[0] - c.x, m[1] - c.y) : 5, chi = null;
  if (P.chi && dist(P.chi) > 2.2) P.chi = null;
  for (const q of altri) { if (q === io || q === P.chi) continue; const e = dist(q); if (e < 5 && e < d) { d = e; chi = q; m = [q.cammino.x, q.cammino.y, q.suolo + 1.6]; } }
  if (!chi || c.stato !== 'aspetta' || !/aspetta|sosta/.test(chi.cammino.stato)) { P.t = 0; return m; }
  if ((P.t += dt) < ATTESA_PARI * (1 + 0.3 * (io.turno ?? 0))) return m;   // turni diversi: non si muovono insieme
  P.t = 0; if (c.aggira([chi.cammino.x, chi.cammino.y], spazio) || ++P.prove > 3) { P.chi = chi; P.prove = 0; }
  return m;
}

// ------------------------------ posa ------------------------------------
const _a = new THREE.Vector3(), _b = new THREE.Vector3(), _c = new THREE.Vector3(), _q = new THREE.Quaternion(), _q2 = new THREE.Quaternion(), _q3 = new THREE.Quaternion(), SU = new THREE.Vector3(0, 1, 0);

/** ruota un osso nel mondo di 'q' (premoltiplicata) */
function ruota(o, q) { o.parent.getWorldQuaternion(_q3); o.quaternion.premultiply(_q3).premultiply(q).premultiply(_q3.invert()); o.updateWorldMatrix(false, true); }

export class Passi {
  constructor({ radice, persona, mixer, clip, dati, cammino, base, quota }) {
    Object.assign(this, { radice, persona, mixer, dati, c: cammino, base, quota }); this.azioni = {};
    for (const k of clip) { const n = dati.clip[k.name] ? k.name : 'attesa'; if (n !== 'attesa' && !dati.clip[n]) continue; const a = mixer.clipAction(k); a.play(); a.timeScale = 0; a.setEffectiveWeight(0); this.azioni[n] = a; }
    const o = {}; radice.traverse((x) => { if (x.isBone) o[x.name.replace(/^Bip01_/, '')] = x; }); this.bacino = o.Pelvis;
    this.gambe = ['L', 'R'].map((s) => ({ s, coscia: o[`${s}_Thigh`], stinco: o[`${s}_Calf`], piede: o[`${s}_Foot`], punta: o[`${s}_Toe0`], o: new THREE.Vector3(), v: new THREE.Vector3(), psi: 0, vpsi: 0, m0: new THREE.Matrix4(), m1: new THREE.Matrix4(), av: [0, 0], yaw: 0, punto: null, alto: 0, tocca: 0, C: new THREE.Vector3() }));
    this.giu = 0; this.nuovo = true; this.gonna = dati.gonna ? new Gonna(radice, persona, dati.gonna) : null; this.mantello = dati.mantello ? new Mantello(radice, persona, dati.mantello, this.gonna) : null; this.pieghe = dati.mantello ? new Pieghe(radice, this.gonna) : null; this.scalaAttesa = cammino.chi.attesa;
  }
  /** dt = tempo dall'ultima posa; salto = era fuori vista: i piedi ripartono dalla registrazione */
  posa(dt, salto, stoffa = true) {   // stoffa = false: da lontano (folla.js) si ricalcola una posa ogni tante, e recupera il tempo
    const { c, persona } = this, pesi = c.pesi(); if (salto) this.nuovo = this.salta = true;
    for (const a of Object.values(this.azioni)) a.setEffectiveWeight(0);
    for (const { s, w } of pesi) { const a = this.azioni[s.nome]; a.enabled = true; a.setEffectiveWeight(a.getEffectiveWeight() + w); a.time = s.nome === 'attesa' ? (s.f * this.scalaAttesa) % a.getClip().duration : s.nome === 'passo' ? (s.f % c.N) / this.dati.fps : Math.min(s.f, c.durata(s.nome)) / this.dati.fps; }
    this.mixer.update(0);
    const fx = Math.cos(c.dir), fz = -Math.sin(c.dir); persona.position.x = c.x; persona.position.z = -c.y; persona.rotation.y = Math.atan2(fx, fz); persona.updateWorldMatrix(true, true);
    const capo = pesi.reduce((m, p) => p.w > m.w ? p : m), via = 1 - pesi.filter((p) => p.s.nome === 'attesa').reduce((t, p) => t + p.w, 0), lam = 1 + (c.ampio - 1) * via * (c.stato === 'svolta' ? 0 : 1), app = capo.s.nome === 'attesa' ? null : this.dati.clip[capo.s.nome].appoggi, fr = capo.s.nome === 'passo' ? Math.round(capo.s.f) % c.N : Math.min(Math.round(capo.s.f), c.durata(capo.s.nome));
    let giu = 0; const M = [];
    for (const g of this.gambe) {
      const A = g.piede.getWorldPosition(new THREE.Vector3()), av = ((A.x - c.x) * fx + (A.z + c.y) * fz) * (lam - 1), M0 = g.piede.matrixWorld, M1 = g.punta.matrixWorld;   // passo piu' corto o piu' lungo: il piede appoggia in proporzione
      A.x += fx * av; A.z += fz * av; const D = g.piede.getWorldDirection(_a), yaw = Math.atan2(D.x, D.z);
      const tocca = app ? app[g.s][fr] : this.dati.riposo[g.s], t = tocca || g.punto, in_ = (p, m0, m1, a) => { const v = new THREE.Vector3(p[1], p[2], p[3]).applyMatrix4(p[0] ? m1 : m0); v.x += a[0]; v.z += a[1]; return v; }, ora = [fx * av, fz * av];
      if (this.nuovo) { g.o.set(0, 0, 0); g.v.set(0, 0, 0); g.psi = g.vpsi = 0; g.m0.copy(M0); g.m1.copy(M1); g.av = ora; g.yaw = yaw; g.punto = t; g.alto = 0; }
      const p = in_(t, M0, M1, ora);   // punto della suola che tocca adesso
      if (g.punto !== t) { const d = in_(g.punto, M0, M1, ora).sub(p); d.y = 0; g.o.add(d).sub(_a.copy(d).applyAxisAngle(SU, g.psi)); g.punto = t; }   // il perno si sposta: il piede no
      const dy = giro(yaw - g.yaw);
      if (tocca) { const s = _a.copy(p).sub(in_(t, g.m0, g.m1, g.av)); g.o.x -= s.x; g.o.z -= s.z; g.psi = entro(g.psi - dy, -0.9, 0.9); g.v.set(0, 0, 0); g.vpsi = 0; }   // a terra: fermo nel mondo
      else { const w = 13, n = Math.max(1, Math.ceil(dt * 120)), k = dt / n; for (let i = 0; i < n; i++) { for (const e of ['x', 'z']) { g.v[e] += (-w * w * g.o[e] - 2 * w * g.v[e]) * k; g.o[e] += g.v[e] * k; } g.vpsi += (-w * w * g.psi - 2 * w * g.vpsi) * k; g.psi += g.vpsi * k; } }   // in aria: torna piano sulla registrazione
      g.m0.copy(M0); g.m1.copy(M1); g.av = ora; g.yaw = yaw; g.tocca = tocca ? 1 : 0;
      const T = A.clone().sub(p).applyAxisAngle(SU, g.psi).add(p); T.x += g.o.x; T.z += g.o.z;
      const q = this.quota ? this.quota(T.x + fx * 0.05, -(T.z + fz * 0.05)) : null, su = q === null ? 0 : entro(q - this.base, -0.15, 0.15); g.alto += (su - g.alto) * (this.nuovo ? 1 : 1 - Math.exp(-dt / 0.06)); T.y += g.alto;
      const H = g.coscia.getWorldPosition(new THREE.Vector3()), l1 = g.stinco.getWorldPosition(_a).distanceTo(H), l2 = g.piede.getWorldPosition(_c).distanceTo(_a), L = (l1 + l2) * 0.9985, o2 = (T.x - H.x) ** 2 + (T.z - H.z) ** 2;
      giu = Math.max(giu, H.y - T.y - Math.sqrt(Math.max(0.04, L * L - o2))); M.push({ g, T, l1, l2 });
    }
    this.giu = this.nuovo ? Math.max(0, giu) : Math.max(giu, this.giu * Math.exp(-dt / 0.12)); this.nuovo = false;   // se una gamba non arriva scende il bacino, mai il piede in aria
    if (this.giu > 1e-5) { this.bacino.parent.updateWorldMatrix(true, false); this.bacino.getWorldPosition(_a); _a.y -= this.giu; this.bacino.position.copy(this.bacino.parent.worldToLocal(_a)); this.bacino.updateWorldMatrix(false, true); }
    for (const { g, T, l1, l2 } of M) {
      const piedeQ = g.piede.getWorldQuaternion(new THREE.Quaternion()).premultiply(_q.setFromAxisAngle(SU, g.psi)), H = g.coscia.getWorldPosition(new THREE.Vector3()), G0 = g.stinco.getWorldPosition(new THREE.Vector3()), F0 = g.piede.getWorldPosition(new THREE.Vector3());
      const v = T.clone().sub(H), L = Math.min(v.length(), (l1 + l2) * 0.9999), u = v.normalize(), h = G0.clone().sub(H); h.addScaledVector(u, -h.dot(u)); if (h.lengthSq() < 1e-8) h.set(fx, 0, fz); h.normalize();
      const x = (l1 * l1 - l2 * l2 + L * L) / (2 * L), G = H.clone().addScaledVector(u, x).addScaledVector(h, Math.sqrt(Math.max(0, l1 * l1 - x * x)));
      ruota(g.coscia, _q.setFromUnitVectors(_a.copy(G0).sub(H).normalize(), _b.copy(G).sub(H).normalize()));
      g.stinco.getWorldPosition(_a); g.piede.getWorldPosition(_b).sub(_a).normalize(); ruota(g.stinco, _q.setFromUnitVectors(_b, _c.copy(T).sub(_a).normalize()));
      g.stinco.getWorldQuaternion(_q2); g.piede.quaternion.copy(_q2.invert().multiply(piedeQ)); g.piede.updateWorldMatrix(false, true);
g.C.set(g.punto[1], g.punto[2], g.punto[3]).applyMatrix4(g.punto[0] ? g.punta.matrixWorld : g.piede.matrixWorld);   // prove: punto d'appoggio vero nel mondo
    }
    const ds = this.indietro = (this.indietro ?? 0) + dt; if (!stoffa && !this.salta) return; this.indietro = 0;
    this.gonna?.posa(ds, this.salta); this.mantello?.posa(ds, this.salta); this.pieghe?.aggiorna(ds, c.velocita > 0.12 || c.stato === 'svolta', this.salta); this.salta = false;   // la stoffa per ultima: vede le gambe dove sono davvero
  }
}

/** Dove guarda: la strada davanti, i banchi ogni tanto, il carico o il pane quando e' fermo, chi gli sta davanti. */
export class Sguardo {
  constructor(cammino) { this.c = cammino; this.y = 0; this.p = -0.2; this.vy = this.vp = 0; this.tra = tra(OCCHIATE); this.occhiata = null; this.dura = 0; this.mira = 0; this.cambia = 4; this.testa = new THREE.Vector3(); }
  aggiorna(dt, testa, visitatore, suolo) {
    const c = this.c; this.testa.copy(testa); let m;   // punto guardato, coordinate Blender (z assoluta)
    if (c.visto === 'visitatore' && visitatore) m = [visitatore[0], visitatore[1], visitatore[2]];
    else if (c.stato === 'sosta') { const l = c.chi.tappe[c.tappa].mire; if ((this.cambia -= dt) <= 0) { this.mira = Math.floor(Math.random() * l.length); this.cambia = tra([2.5, 6]); } const q = l[this.mira]; m = [q[0], q[1], suolo + q[2]]; }
    else {
      const p = c.strada ? c.strada.in(c.s + (c.stato === 'svolta' ? 1.6 : 3.4)) : [c.x + Math.cos(c.dir) * 3, c.y + Math.sin(c.dir) * 3]; m = [p[0], p[1], testa.y - 0.42];
      if (this.occhiata) { if ((this.dura -= dt) <= 0) { this.occhiata = null; this.tra = tra(OCCHIATE); } else m = [this.occhiata[0], this.occhiata[1], suolo + this.occhiata[2]]; }
      else if (c.stato === 'passo' && (this.tra -= dt) <= 0) { const l = BANCHI.filter((b) => { const a = Math.abs(giro(Math.atan2(b[1] - c.y, b[0] - c.x) - c.dir)) / RAD, d = Math.hypot(b[0] - c.x, b[1] - c.y); return a > 12 && a < 62 && d > 1.4 && d < 9; }); if (l.length) { this.occhiata = l[Math.floor(Math.random() * l.length)]; this.dura = tra(OCCHIATA); } else this.tra = 0.6; }
    }
    const dx = m[0] - testa.x, dy = m[1] + testa.z, gy = entro(giro(Math.atan2(dy, dx) - c.dir), -0.87, 0.87), gp = entro(Math.atan2(m[2] - testa.y, Math.hypot(dx, dy)), -0.62, 0.25), w = 5.5, n = Math.max(1, Math.ceil(dt * 60)), k = Math.min(dt, 1) / n;
    for (let i = 0; i < n; i++) { this.vy += (w * w * (gy - this.y) - 2 * w * this.vy) * k; this.y += this.vy * k; this.vp += (w * w * (gp - this.p) - 2 * w * this.vp) * k; this.p += this.vp * k; }
  }
  /** punto (three) nella direzione dello sguardo */
  centro(v) { const a = this.c.dir + this.y, r = 3 * Math.cos(this.p); return v.set(this.testa.x + Math.cos(a) * r, this.testa.y + 3 * Math.sin(this.p), this.testa.z - Math.sin(a) * r); }
}
