// Gonna di lana del garzone (30/12/2026). Sotto la cintura la tunica e' un telo unico con ossa sue: NC colonne attorno, NR file
// in altezza, la prima ferma alla cintura. Le ossa di coscia e ginocchio non la toccano: a ogni fotogramma, dopo che i piedi sono
// a posto, si guarda dove sono davvero le gambe (punti dei calzoni) e la stoffa
//   1. cade dritta dalla cintura (forma da ferma), 2. e' spinta da dentro: contiene l'inviluppo teso attorno alle DUE gambe,
//   3. non si allunga: dove e' tirata avanti e dietro si stringe ai lati, e l'orlo si alza, 4. ha peso e ritardo (molla smorzata).
import * as THREE from 'three';
const AGIO = 0.014;                 // m fra calzoni e stoffa
const MOLLA = [16, 8.5], SMORZA = 0.32;   // prontezza (1/s) vicino alla cintura e all'orlo; smorzamento (1 = nessuna oscillazione)
const INERZIA = 0.8;               // quanto partenze e fermate la fanno oscillare
const LARGHEZZA = 1.01;             // giro massimo rispetto a quello da ferma, prima di stringersi
const STRINGE = 0.10;               // m: quanto al piu' rientra ai lati
const MANO = 0.032;                 // m fra il centro delle dita e la stoffa
const APRE = 0.015;                 // m: quanto si apre in piu', fra una fila e la sotto, rispetto a quando e' ferma
const VERSI = 40, FINESTRA = 0.055; // direzioni dell'inviluppo; mezza altezza (m) della fascia di gamba che tocca una fila
const V3 = THREE.Vector3, M4 = THREE.Matrix4, TAU = Math.PI * 2;
const ipo = (a, b) => Math.sqrt(a * a + b * b);   // Math.hypot e' molto piu' lento
const v0 = new V3(), v1 = new V3(), v2 = new V3(), m0 = new M4(), m1 = new M4(), m2 = new M4(), mi = new M4();

export class Gonna {
  constructor(radice, persona, dati) {
    const o = {}; radice.traverse((x) => { if (x.isBone) o[x.name.replace(/ /g, '_')] = x; });
    this.persona = persona; this.spina = o.Bip01_Spine; this.nc = dati.nc; this.nr = dati.nr; const { nc, nr } = this;
    this.S = new M4().makeBasis(new V3(...dati.spina.map((r) => r[0])), new V3(...dati.spina.map((r) => r[1])), new V3(...dati.spina.map((r) => r[2])));
    this.Si = this.S.clone().invert(); this.cx = dati.centro[0]; this.cz = dati.centro[2];
    this.ossa = []; this.L = []; this.riposo = []; this.F0 = [];
    for (let j = 0; j < nr; j++) for (let i = 0; i < nc; i++) { const b = o[`gonna_${j}_${i}`]; b.updateMatrix(); this.ossa.push(b); this.L.push(b.matrix.clone().setPosition(0, 0, 0)); this.riposo.push(new V3(...dati.nodi[j][i])); b.userData.p = b.position.clone(); b.matrixAutoUpdate = false; }
    // colonna = direzione dal centro; file sotto: raggio, discesa e lunghezza del telo fra una fila e l'altra
    this.phi = []; this.r0 = new Float64Array(nc * nr); this.u = [];
    for (let i = 0; i < nc; i++) { const p = this.riposo[i], a = Math.atan2(p.x - this.cx, p.z - this.cz); this.phi.push(a); this.u.push([Math.sin(a), Math.cos(a)]); for (let j = 0; j < nr; j++) { const q = this.riposo[j * nc + i]; this.r0[j * nc + i] = ipo(q.x - this.cx, q.z - this.cz); } }
    this.giro0 = Array.from({ length: nr }, (_, j) => this.giro(this.r0, j)); this.P = this.riposo.map((p) => p.clone()); this.V = this.riposo.map(() => [0, 0]);
    this.lung = new Float64Array(nc * nr); for (let k = nc; k < nc * nr; k++) this.lung[k] = this.riposo[k].distanceTo(this.riposo[k - nc]);
    this.quota = this.riposo.map((p) => p.y); this.n = new Float64Array(VERSI * nr); this.r = new Float64Array(nc * nr); this.guscio = new Float64Array(nc * nr); this.nodo = this.riposo.map((p) => p.clone());
    this.versi = Array.from({ length: VERSI }, (_, k) => [Math.sin(k * TAU / VERSI), Math.cos(k * TAU / VERSI)]);
    this.vx = Float64Array.from(this.versi, (v) => v[0]); this.vz = Float64Array.from(this.versi, (v) => v[1]); this.iv = Int32Array.from(this.versi, (_, k) => Math.round(k * nc / VERSI) % nc);
    this.mani = ['L', 'R'].flatMap((s) => ['Hand', 'Finger1', 'Finger12', 'Finger2', 'Finger22', 'Finger4', 'Finger42', 'Finger02'].map((x) => o[`Bip01_${s}_${x}`])).filter(Boolean); this.H = this.mani.map(() => new V3());
    this.F0 = this.terne(this.riposo).map((m) => m.invert());
    // da ferma vale la forma approvata: dove passa gia' piu' vicina alla gamba, l'agio e' quello che c'e'
    this.inviluppo(dati.gambe0.map(([x, y, z]) => ({ x: x - this.cx, y, z: z - this.cz }))); this.sosta = this.guscio.map((g, k) => THREE.MathUtils.clamp(g - this.r0[k] + 0.001, 0, AGIO - 0.003));
    this.gambe = dati.gambe.map((g) => g.map(([nome, w, x, y, z]) => ({ b: o[nome.replace(/ /g, '_')], w, p: new V3(x, y, z) }))); this.G = this.gambe.map(() => new V3()); this.nuova = true; this.prima = new V3(); this.vel = new V3();
  }
  giro(r, j) { const { nc, u } = this; let s = 0; for (let i = 0; i < nc; i++) { const k = (i + 1) % nc, a = r[j * nc + i], b = r[j * nc + k]; s += ipo(a * u[i][0] - b * u[k][0], a * u[i][1] - b * u[k][1]); } return s; }
  /** per ogni nodo: verso attorno, verso in giu', fuori */
  terne(N, Q) {
    const { nc, nr } = this, T = Q ?? this.riposo.map(() => new M4());
    for (let j = 0; j < nr; j++) for (let i = 0; i < nc; i++) { const a = v0.copy(N[j * nc + (i + 1) % nc]).sub(N[j * nc + (i + nc - 1) % nc]).normalize(), g = v1.copy(N[Math.min(nr - 1, j + 1) * nc + i]).sub(N[Math.max(0, j - 1) * nc + i]), n = v2.crossVectors(a, g).normalize(); g.crossVectors(n, a); T[j * nc + i].makeBasis(a, g, n); }
    return T;
  }
  /** per ogni nodo il raggio minimo: il contorno teso che contiene le due gambe a quell'altezza, piu' l'agio */
  inviluppo(punti) {
    const { nc, nr, n, versi, guscio, quota, u } = this; n.fill(-9);
    const { vx, vz, iv } = this;
    // un punto piu' interno del contorno gia' trovato in tutte le direzioni non conta: si salta (stesso risultato, meno conti)
    const m = punti.length, minimo = this.minimo ??= new Float64Array(nr), Q = this.Qv ??= new Float64Array(nr * VERSI); for (let j = 1; j < nr; j++) for (let k = 0; k < VERSI; k++) Q[j * VERSI + k] = quota[j * nc + iv[k]]; minimo.fill(-9);
    const F0 = FINESTRA * 0.8, F1 = FINESTRA * 2.6, passo = m % 7 ? 7 : 11;   // in ordine sparso: il contorno cresce subito
    for (let w = 0, c = 0; w < m; w++, c = (c + passo) % m) { const q = punti[c], x = q.x, y = q.y, z = q.z, R = Math.sqrt(x * x + z * z) + 1e-9;
      for (let j = 1; j < nr; j++) { if (R <= minimo[j] || Math.abs(y - quota[j * nc]) > F1) continue; const o = j * VERSI;
        for (let k = 0; k < VERSI; k++) { const s = x * vx[k] + z * vz[k]; if (s <= n[o + k]) continue; const d = Math.abs(y - Q[o + k]) - F0, t = d > 0 ? s - d * 3 : s; if (d < 0.05 && t > n[o + k]) n[o + k] = t; }   // ai margini della fascia conta sempre meno: la stoffa non scatta
        if ((w & 7) === 7) { let a = 9; for (let k = 0; k < VERSI; k++) if (n[o + k] < a) a = n[o + k]; minimo[j] = a; } } }
    if (!this.coseni) { this.coseni = []; for (let i = 0; i < nc; i++) this.coseni.push(versi.map((v, k) => [k, v[0] * u[i][0] + v[1] * u[i][1]]).filter((v) => v[1] > 0.12)); this.ck = this.coseni.map((l) => Int32Array.from(l, (v) => v[0])); this.cc = this.coseni.map((l) => Float64Array.from(l, (v) => v[1])); }
    for (let j = 1; j < nr; j++) for (let i = 0; i < nc; i++) { let t = 9; const K = this.ck[i], C = this.cc[i], o = j * VERSI; for (let e = 0; e < K.length; e++) { const g = n[o + K[e]]; if (g > -8) { const r = (g + AGIO > 0 ? g + AGIO : 0) / C[e]; if (r < t) t = r; } } guscio[j * nc + i] = t > 8 ? 0 : t; }
  }
  posa(dt, salto) {
    const { nc, nr, u } = this; if (salto || dt > 0.3) this.nuova = true;
    // sistema del corpo: origine ai suoi piedi, gira con la cintura (z = avanti), sempre dritto
    this.spina.updateWorldMatrix(true, false); m0.multiplyMatrices(this.spina.matrixWorld, this.Si); const av = v0.setFromMatrixColumn(m0, 2), im = Math.atan2(av.x, av.z), sc = av.length(); const cs = Math.cos(im), sn = Math.sin(im);
    for (let i = 0; i < nc; i++) this.nodo[i].copy(this.ossa[i].userData.p).applyMatrix4(this.spina.matrixWorld);
    const C = new V3(), C0 = new V3(); for (let i = 0; i < nc; i++) { C.add(this.nodo[i]); C0.add(this.riposo[i]); } C.multiplyScalar(1 / nc); C0.multiplyScalar(1 / nc); C.x -= sc * (cs * (C0.x - this.cx) + sn * (C0.z - this.cz)); C.z -= sc * (-sn * (C0.x - this.cx) + cs * (C0.z - this.cz)); C.y -= sc * C0.y;
    const dentro = (p, q) => { const x = (p.x - C.x) / sc, z = (p.z - C.z) / sc; return q.set(cs * x - sn * z, (p.y - C.y) / sc, sn * x + cs * z); }, fuori = (p, q) => q.set(C.x + sc * (cs * p.x + sn * p.z), C.y + sc * p.y, C.z + sc * (-sn * p.x + cs * p.z));   // x, z attorno all'asse della gonna
    const N = this.N ??= this.riposo.map((p) => p.clone()); for (let i = 0; i < nc; i++) dentro(this.nodo[i], N[i]);
    for (let k = 0; k < this.G.length; k++) { const q = this.G[k].set(0, 0, 0); for (const { b, w, p } of this.gambe[k]) q.addScaledVector(v0.copy(p).applyMatrix4(b.matrixWorld), w); dentro(q, q); }
    // 2. inviluppo teso attorno alle gambe, fila per fila
    const { guscio, r, r0, quota } = this; this.inviluppo(this.G); for (let k = nc; k < nc * nr; k++) guscio[k] = Math.max(0, guscio[k] - this.sosta[k]);
    // la stoffa e' tesa fra la cintura e il punto piu' in fuori, e sotto quel punto pende
    const W = this.W ??= new Float64Array(nc * nr); for (let i = 0; i < nc; i++) W[i] = ipo(N[i].x, N[i].z);
    for (let i = 0; i < nc; i++) { let g = 0; for (let j = 1; j < nr; j++) { const d = guscio[j * nc + i] - r0[j * nc + i] - (W[i] - r0[i]); g = Math.max(g, d); for (let k = 1; k < j; k++) if (d > 0) guscio[k * nc + i] = Math.max(guscio[k * nc + i], r0[k * nc + i] + W[i] - r0[i] + d * k / j); } }
    // 3. il giro non si allunga: ai lati rientra fino alle gambe
    for (let j = 1; j < nr; j++) { const lim = this.giro0[j] * LARGHEZZA, met = (a) => { for (let i = 0; i < nc; i++) { const l = r0[j * nc + i] + (W[i] - r0[i]) * (1 - j / nr * 0.5) - a * STRINGE * j / (nr - 1); r[j * nc + i] = Math.max(guscio[j * nc + i], l); } return this.giro(r, j); };
      if (met(0) > lim) { let a = 0, b = 1; for (let k = 0; k < 6; k++) { const c = (a + b) / 2; if (met(c) > lim) a = c; else b = c; } met(b); } }
    for (let j = 1; j < nr; j++) this.liscia(r, j, 0.5);
    // 4. peso e ritardo, in un sistema che non gira col corpo
    const ax = this.acc ??= [0, 0]; { const vx = dt > 0 ? (C.x - this.prima.x) / dt : 0, vz = dt > 0 ? (C.z - this.prima.z) / dt : 0; if (this.nuova) { this.vel.set(vx * 0, 0, 0); this.v2 = [0, 0]; ax[0] = ax[1] = 0; } else if (dt > 0) { const k = 1 - Math.exp(-dt / 0.10), px = this.vel.x, pz = this.vel.z; this.vel.x += (vx - px) * k; this.vel.z += (vz - pz) * k; ax[0] = THREE.MathUtils.clamp((this.vel.x - px) / dt, -5, 5); ax[1] = THREE.MathUtils.clamp((this.vel.z - pz) / dt, -5, 5); } this.prima.copy(C); }
    const passi = Math.max(1, Math.ceil(dt * 120)), h = dt / passi;
    for (let j = 1; j < nr; j++) { const w = MOLLA[0] + (MOLLA[1] - MOLLA[0]) * (j - 1) / (nr - 2), g = INERZIA * j / (nr - 1);
      for (let i = 0; i < nc; i++) { const k = j * nc + i, x = r[k] * u[i][0], z = r[k] * u[i][1], tx = cs * x + sn * z, tz = -sn * x + cs * z, p = this.P[k], v = this.V[k];
        if (this.nuova) { p.x = tx; p.z = tz; v[0] = v[1] = 0; } else for (let s = 0; s < passi; s++) { v[0] += (w * w * (tx - p.x) - 2 * SMORZA * w * v[0] - g * ax[0]) * h; v[1] += (w * w * (tz - p.z) - 2 * SMORZA * w * v[1] - g * ax[1]) * h; p.x += v[0] * h; p.z += v[1] * h; }
        const lx = cs * p.x - sn * p.z, lz = sn * p.x + cs * p.z; W[k] = Math.max(0.03, lx * u[i][0] + lz * u[i][1]); } }
    // la mano che passa accanto preme la stoffa: non ci entra
    this.mani.forEach((b, m) => { const q = dentro(this.H[m].setFromMatrixPosition(b.matrixWorld), this.H[m]); for (let j = 1; j < nr; j++) for (let i = 0; i < nc; i++) { const k = j * nc + i, d = q.x * u[i][0] + q.z * u[i][1]; if (d > 0 && Math.abs(q.y - quota[k]) < 0.09 && Math.abs(q.x * u[i][1] - q.z * u[i][0]) < 0.09) W[k] = Math.min(W[k], d - MANO); } });
    // la gamba vince sempre: la stoffa non puo' stare dentro l'inviluppo, ne' gonfiarsi troppo
    for (let j = 1; j < nr; j++) { for (let i = 0; i < nc; i++) { const k = j * nc + i; W[k] = Math.min(Math.max(W[k], guscio[k]), r[k] + 0.055); } this.liscia(W, j, 0.6); for (let i = 0; i < nc; i++) W[j * nc + i] = Math.max(W[j * nc + i], guscio[j * nc + i]); }
    // niente punte: da una fila all'altra la stoffa si apre poco (a meno che la gamba non la spinga), e lo stesso fra colonne vicine
    for (let j = 1; j < nr; j++) for (let i = 0; i < nc; i++) { const k = j * nc + i; W[k] = Math.max(guscio[k], Math.min(W[k], W[k - nc] + Math.max(0, r0[k] - r0[k - nc]) + APRE)); }
    this.liscia(W, nr - 1, 0.5); for (let i = 0; i < nc; i++) { const k = (nr - 1) * nc + i; W[k] = Math.max(W[k], guscio[k]); }
    for (let j = 1; j < nr; j++) for (let i = 0; i < nc; i++) { const k = j * nc + i, q = N[k], s = N[k - nc]; q.x = W[k] * u[i][0]; q.z = W[k] * u[i][1]; const l = this.lung[k], d = ipo(q.x - s.x, q.z - s.z); q.y = s.y - Math.sqrt(Math.max(l * l * 0.25, l * l - d * d)); quota[k] = q.y;
      const p = this.P[k], tx = cs * q.x + sn * q.z, tz = -sn * q.x + cs * q.z; if (!this.nuova && dt > 0) { const dx = tx - p.x, dz = tz - p.z, m = ipo(dx, dz); if (m > 1e-5) { const a = Math.min(0, (this.V[k][0] * dx + this.V[k][1] * dz) / (m * m)); this.V[k][0] -= a * dx; this.V[k][1] -= a * dz; } } p.x = tx; p.z = tz; }
    // le ossa
    const T = this.terne(N, this.T ??= this.riposo.map(() => new M4())); mi.copy(this.spina.matrixWorld).invert(); m2.makeRotationY(im);
    for (let k = 0; k < nc * nr; k++) { const b = this.ossa[k]; if (k < nc) { b.matrix.copy(this.L[k]).setPosition(b.userData.p); b.matrixWorldNeedsUpdate = true; continue; }
      m1.multiplyMatrices(m2, T[k]).multiply(this.F0[k]).multiply(this.S).multiply(this.L[k]).scale(v0.set(sc, sc, sc)); fuori(N[k], v1); m1.setPosition(v1); b.matrix.multiplyMatrices(mi, m1); b.matrixWorldNeedsUpdate = true; }
    this.nuova = false;   // le matrici nel mondo le aggiorna il disegno
  }
  /** liscia sul giro solo lo scostamento dalla forma da ferma */
  liscia(r, j, q) { const { nc, r0 } = this, a = this._t ??= new Float64Array(nc), b = j * nc, d = (i) => r[b + i] - r0[b + i]; for (let i = 0; i < nc; i++) a[i] = d(i) * (1 - q) + q * 0.5 * (d((i + 1) % nc) + d((i + nc - 1) % nc)); for (let i = 0; i < nc; i++) r[b + i] = r0[b + i] + a[i]; }
}
