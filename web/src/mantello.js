// Mantello dell'anziano (31/12/2026): telo aperto davanti con ossa sue, NC colonne da un lembo all'altro e NR file dal collo
// all'orlo. Le prime file stanno sulle spalle; il resto pende. A ogni fotogramma, dopo piedi e tunica (gonna.js):
//   1. la forma approvata, appesa alle spalle e a piombo, fa da richiamo; 2. la stoffa ha peso e ritardo (molla smorzata, inerzia,
//   un filo d'aria quando cammina); 3. non si allunga, ma si puo' raccogliere; 4. sta sempre fuori da braccia, busto, tunica e
//   polpacci (punti veri del corpo: la stoffa si alza quanto basta, con dolcezza, e ricade piano).
import * as THREE from 'three';
const FERME = 2;                        // file attaccate alle spalle
const MOLLA = [24, 6.8], SMORZA = [0.75, 0.36];   // prontezza (1/s) e smorzamento, dalle spalle all'orlo
const INERZIA = 0.85, ARIA = 0.035;     // partenze e fermate; quanto il passo la porta indietro all'orlo (s)
const TIRA = 1.012, RACCOGLIE = 0.72;   // lunghezza massima e minima fra due ossa rispetto a quella da ferma
const AGIO = 0.012, AGIO_TUNICA = 0.014, CURVA = 4.2, VICINO = 0.15;   // m di spazio dal corpo; quanto e' tondo il rialzo attorno a un punto; raggio (m)
const SCOSTA = [0.03, 0.24];            // m: quanto al piu' si allontana dalla forma appesa, dalle spalle all'orlo
const DIETRO = 0.008;                   // m: quanto sta piu' dentro la tunica dietro la cintura
const SOTTO = 0.010;                    // m: quanto si abbassa la tunica nascosta sotto le spalle del mantello
const FETTA = 0.05, FETTE = 64;         // m: fette di altezza per cercare in fretta i punti del corpo vicini (nessun effetto sulla forma)
const V3 = THREE.Vector3, M4 = THREE.Matrix4, SU = new V3(0, 1, 0), lim = THREE.MathUtils.clamp, dolce = (a, b, x) => { const t = lim((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
const v0 = new V3(), v1 = new V3(), v2 = new V3(), m0 = new M4(), m1 = new M4();

export class Mantello {
  constructor(radice, persona, dati, gonna) {
    const o = {}; radice.traverse((x) => { if (x.isBone) o[x.name.replace(/ /g, '_')] = x; });
    this.persona = persona; this.gonna = gonna; this.spalle = o.Bip01_Spine2; this.bacino = o.Bip01_Pelvis; const nc = this.nc = dati.nc, nr = this.nr = dati.nr, n = nc * nr;
    const base = (r) => new M4().makeBasis(new V3(r[0][0], r[1][0], r[2][0]), new V3(r[0][1], r[1][1], r[2][1]), new V3(r[0][2], r[1][2], r[2][2]));
    this.S = base(dati.spina); this.Si = this.S.clone().setPosition(...dati.perno).invert(); this.Bi = base(dati.bacino).invert();
    this.R = dati.nodi.flat().map((p) => new V3(...p)); this.dentro = Float64Array.from(dati.dentro.flat());
    this.ossa = []; this.L = []; for (let j = 0; j < nr; j++) for (let i = 0; i < nc; i++) { const b = o[`mant_${j}_${i}`]; b.updateMatrix(); this.L.push(b.matrix.clone().setPosition(0, 0, 0)); b.matrixAutoUpdate = false; this.ossa.push(b); }
    this.abbassa(radice); this.cinta(radice);
    // perno: centro delle spalle; sotto, la forma pende a piombo da li'
    this.perno = new V3(); for (let i = 0; i < nc; i++) this.perno.add(this.R[2 * nc + i]); this.perno.multiplyScalar(1 / nc);
    const yb = Math.min(...this.R.map((p) => p.y)); this.segue = Float64Array.from(this.R, (p, k) => k < FERME * nc ? 1 : dolce(this.perno.y - 0.34, this.perno.y - 0.02, p.y)); this.giu = Float64Array.from(this.R, (p, k) => k < FERME * nc ? 0 : lim((this.perno.y + 0.05 - p.y) / (this.perno.y + 0.05 - yb), 0, 1));
    this.lati = []; const lato = (a, b, m) => this.lati.push([a, b, this.R[a].distanceTo(this.R[b]), m]);
    for (let j = FERME; j < nr; j++) for (let i = 0; i < nc; i++) { const k = j * nc + i; lato(k - nc, k, j === FERME ? 1 : 0.72); if (i) lato(k - 1, k, 0.5); if (j > FERME && i) { lato(k - nc - 1, k, 0.6); lato(k - nc, k - 1, 0.6); } }
    this.T = this.R.map(() => new V3()); this.P = this.R.map((p) => p.clone()); this.Q = this.R.map((p) => p.clone()); this.V = this.R.map(() => new V3()); this.N = this.R.map((p) => p.clone()); this.fr = this.R.map(() => new M4());
    this.F0 = this.terne(this.R).map((m) => m.clone().invert()); this.alza = new Float64Array(n); this.sosta = new Float64Array(n); this.n = this.R.map(() => new V3());
    const usate = new Map(); this.corpo = dati.corpo.map((q) => q.map(([nome, w, x, y, z]) => { const b = o[nome.replace(/ /g, '_')]; if (!usate.has(b)) usate.set(b, new M4()); return { m: usate.get(b), w, p: new V3(x, y, z) }; })); this.usate = [...usate];
    this.G = new Float64Array((this.corpo.length + (gonna ? gonna.nc * (gonna.nr * 2 - 1) : 0)) * 3); this.nuovo = true; this.primo = true; this.prima = new V3(); this.vel = new V3(); this.acc = [0, 0]; this.vicini = [];
  }
  /** la tunica sotto il mantello, su spalle e schiena (dove non si vede mai), sta piu' bassa: girando il busto non spunta */
  abbassa(radice) {
    radice.traverse((x) => {
      if (!x.isSkinnedMesh) return; const g = x.geometry; if (g.userData.abbassata) return; g.userData.abbassata = true; const P = g.attributes.position, n = g.attributes.normal, si = g.attributes.skinIndex, sw = g.attributes.skinWeight, N = x.skeleton.bones.map((b) => b.name), giu = new Map(); if (!N.some((q) => /^mant_/.test(q))) return;
      for (let i = 0; i < P.count; i++) {
        let m = 0, s = 0; for (let k = 0; k < 4; k++) { const q = N[si.getComponent(i, k)], w = sw.getComponent(i, k); if (/^mant_/.test(q)) m += w; else if (/Spine[12]|Clavicle|UpperArm/.test(q)) s += w; }
        const y = P.getY(i), z = P.getZ(i); if (m > 0 || s < 0.8 || y < 0.36 || y > 0.66 || z > -0.03) continue; const c = `${P.getX(i).toFixed(4)},${y.toFixed(4)},${z.toFixed(4)}`, q = giu.get(c) ?? giu.set(c, { l: [], n: new V3() }).get(c); q.l.push(i); q.n.add(v0.fromBufferAttribute(n, i));
      }
      for (const { l, n: d } of giu.values()) { d.normalize(); const y = P.getY(l[0]), z = P.getZ(l[0]), q = SOTTO * dolce(0.36, 0.42, y) * (1 - dolce(0.62, 0.66, y)) * dolce(0.03, 0.07, -z); for (const i of l) P.setXYZ(i, P.getX(i) - d.x * q, P.getY(i) - d.y * q, P.getZ(i) - d.z * q); }
      P.needsUpdate = true;
    });
  }
  /** la tunica coperta dalla cintura segue le stesse ossa della cintura e sta un po' piu' dentro: chinandosi non la copre piu' */
  cinta(radice) {
    radice.traverse((x) => {
      if (!x.isSkinnedMesh) return; const g = x.geometry; if (g.userData.cinta) return; g.userData.cinta = true; const P = g.attributes.position, si = g.attributes.skinIndex, sw = g.attributes.skinWeight, n = P.count, ix = g.index.array, N = x.skeleton.bones.map((b) => b.name); if (!N.some((q) => /^mant_/.test(q))) return;
      const pa = Int32Array.from({ length: n }, (_, i) => i), f = (i) => { while (pa[i] !== i) i = pa[i] = pa[pa[i]]; return i; }, H = new Map(), C = new Map();
      for (let i = 0; i < n; i++) { const k = `${P.getX(i).toFixed(4)},${P.getY(i).toFixed(4)},${P.getZ(i).toFixed(4)}`; if (H.has(k)) pa[f(i)] = f(H.get(k)); else H.set(k, i); } for (let t = 0; t < ix.length; t += 3) { pa[f(ix[t + 1])] = f(ix[t]); pa[f(ix[t + 2])] = f(ix[t]); }
      for (let i = 0; i < n; i++) (C.get(f(i)) ?? C.set(f(i), []).get(f(i))).push(i);
      const largo = (l, q) => { let a = 9, b = -9; for (const i of l) { const v = P.getComponent(i, q); a = Math.min(a, v); b = Math.max(b, v); } return b - a; }, pezzi = [...C.values()], cinta = pezzi.find((l) => l.length > 200 && largo(l, 0) > 0.35 && largo(l, 1) < 0.1), tunica = pezzi.find((l) => l.some((i) => { for (let k = 0; k < 4; k++) if (sw.getComponent(i, k) > 0.5 && /^gonna_5/.test(N[si.getComponent(i, k)])) return true; return false; })); if (!cinta || !tunica) return;
      const busto = pezzi.filter((l) => l !== tunica && l !== cinta && l.some((i) => /Clavicle/.test(N[si.getComponent(i, 0)]))).sort((a, b) => b.length - a.length)[0] ?? [];   // sopra la cintura la tunica e' un pezzo a parte
      let q = 0; for (const i of [...tunica, ...busto]) {
        const X = P.getX(i), Y = P.getY(i), Z = P.getZ(i); if (Y < 0.05 || Y > 0.25 || Math.abs(X) > 0.24) continue; let d = 9, v = -1, lo = 9, hi = -9; for (const c of cinta) { const e = Math.hypot(P.getX(c) - X, P.getZ(c) - Z); if (e > 0.035) continue; const y = P.getY(c); lo = Math.min(lo, y); hi = Math.max(hi, y); const r = e + Math.abs(y - Y); if (r < d) { d = r; v = c; } }
        if (v < 0 || Y < lo + 0.001 || Y > hi - 0.001) continue; const l = Math.hypot(X, Z) || 1, m = Math.min(DIETRO, (Math.min(Y - lo, hi - Y)) * 0.8); P.setXYZ(i, X - X / l * m, Y, Z - Z / l * m); for (let k = 0; k < 4; k++) { si.setComponent(i, k, si.getComponent(v, k)); sw.setComponent(i, k, sw.getComponent(v, k)); } q++;
      }
      this.sottoCinta = q; P.needsUpdate = si.needsUpdate = sw.needsUpdate = true;
    });
  }
  /** per ogni nodo: verso attorno, in giu', fuori */
  terne(N) {
    const { nc, nr, fr } = this; for (let j = 0; j < nr; j++) for (let i = 0; i < nc; i++) { const a = v0.copy(N[j * nc + Math.min(nc - 1, i + 1)]).sub(N[j * nc + Math.max(0, i - 1)]).normalize(), g = v1.copy(N[Math.min(nr - 1, j + 1) * nc + i]).sub(N[Math.max(0, j - 1) * nc + i]), f = v2.crossVectors(a, g).normalize(); g.crossVectors(f, a); fr[j * nc + i].makeBasis(a, g, f); }
    return fr;
  }
  /** punti del corpo e della tunica, nel sistema della persona (senza la sua scala) */
  punti(inv) {
    for (const [b, m] of this.usate) m.multiplyMatrices(inv, b.matrixWorld);
    const { G } = this; let k = 0; for (const q of this.corpo) { v0.set(0, 0, 0); for (const { m, w, p } of q) v0.addScaledVector(v1.copy(p).applyMatrix4(m), w); G[k++] = v0.x; G[k++] = v0.y; G[k++] = v0.z; }
    this.nCorpo = k / 3; const g = this.gonna; if (!g) return; m1.multiplyMatrices(inv, g.spina.matrixWorld); const E = this.E ??= g.ossa.map(() => new V3()); g.ossa.forEach((b, i) => E[i].setFromMatrixPosition(b.matrix).applyMatrix4(m1));
    for (let j = 0; j < g.nr; j++) for (let i = 0; i < g.nc; i++) { const a = E[j * g.nc + i]; G[k++] = a.x; G[k++] = a.y; G[k++] = a.z; if (j) { const b = E[(j - 1) * g.nc + i]; G[k++] = (a.x + b.x) / 2; G[k++] = (a.y + b.y) / 2; G[k++] = (a.z + b.z) / 2; } }
  }
  /** quanto va alzato ogni nodo perche' il corpo resti sotto; 'cerca' = rifa' l'elenco dei punti vicini */
  rialzo(P, cerca) {
    const { nc, G, n, dentro, sosta, alza, vicini } = this, tot = G.length / 3, quanti = this.quanti ??= new Int32Array(P.length), inizi = this.inizi ??= new Int32Array(FETTE + 1), ordine = this.ordine ??= new Int32Array(tot);
    let y0 = 0; if (cerca) {   // punti in fila per fette di altezza: ogni nodo guarda solo le fette vicine (stesso risultato, molto meno conti)
      y0 = Infinity; for (let i = 0; i < tot; i++) y0 = Math.min(y0, G[i * 3 + 1]); inizi.fill(0); const f = (i) => Math.min(FETTE - 1, Math.floor((G[i * 3 + 1] - y0) / FETTA));
      for (let i = 0; i < tot; i++) inizi[f(i) + 1]++; for (let b = 0; b < FETTE; b++) inizi[b + 1] += inizi[b]; const dove = this.dove ??= new Int32Array(FETTE); for (let b = 0; b < FETTE; b++) dove[b] = inizi[b]; for (let i = 0; i < tot; i++) ordine[dove[f(i)]++] = i;
    }
    for (let k = FERME * nc; k < P.length; k++) {
      const p = P[k], f = n[k], l = vicini[k] ??= new Int32Array(tot); if (cerca) { let c = 0; const b0 = Math.max(0, Math.floor((p.y - VICINO - y0) / FETTA)), b1 = Math.min(FETTE - 1, Math.floor((p.y + VICINO - y0) / FETTA)); if (b1 >= b0) for (let m = inizi[b0]; m < inizi[b1 + 1]; m++) { const i = ordine[m], y = G[i * 3 + 1] - p.y; if (y > VICINO || y < -VICINO) continue; const x = G[i * 3] - p.x, z = G[i * 3 + 2] - p.z; if (x * x + y * y + z * z < VICINO * VICINO) l[c++] = i; } quanti[k] = c; }
      let e = 0; const px = p.x, py = p.y, pz = p.z, fx = f.x, fy = f.y, fz = f.z, base = dentro[k], qk = quanti[k], nC = this.nCorpo; for (let m = 0; m < qk; m++) { const i = l[m], i3 = i * 3, x = px - G[i3], y = py - G[i3 + 1], z = pz - G[i3 + 2], h = x * fx + y * fy + z * fz, a = (i < nC ? AGIO : AGIO_TUNICA) + base; if (a - h <= e) continue; const l2 = x * x + y * y + z * z - h * h, d = a - CURVA * l2 - h; if (d > e) e = d; }
      alza[k] = Math.max(0, Math.min(e, 0.13) - sosta[k]);
    }
    return alza;
  }
  posa(dt, salto) {
    const { nc, nr, R, T, P, Q, V, N, persona } = this, tot = nc * nr; if (salto || dt > 0.3) this.nuovo = true;
    persona.updateWorldMatrix(true, false); const inv = this.inv ??= new M4(); inv.copy(persona.matrixWorld).invert(); this.spalle.updateWorldMatrix(true, false);
    const A = this.A ??= new M4(), X = this.X ??= new M4(); A.multiplyMatrices(inv, this.spalle.matrixWorld); X.multiplyMatrices(A, this.Si); this.punti(inv);
    // imbardata media di spalle e bacino rispetto a quella da fermo: la parte che pende segue quella
    const im = (m) => { const v = v0.setFromMatrixColumn(m, 2); return Math.atan2(v.x, v.z); }, y1 = im(X), y2 = im(m0.multiplyMatrices(inv, this.bacino.matrixWorld).setPosition(0, 0, 0).multiply(this.Bi)), psi = y1 * 0.5 + y2 * 0.5;
    const c0 = Math.cos(psi), s0 = Math.sin(psi), O = this.O ??= new V3(); O.copy(this.perno).applyMatrix4(X);
    const th = persona.rotation.y, cs = Math.cos(th), sn = Math.sin(th), gira = (p, q) => { const x = p.x; q.set(cs * x + sn * p.z, p.y, -sn * x + cs * p.z); return q; }, torna = (p, q) => { const x = p.x; q.set(cs * x - sn * p.z, p.y, sn * x + cs * p.z); return q; };
    for (let k = 0; k < tot; k++) { const p = R[k], w = this.segue[k], t = T[k].copy(p).applyMatrix4(X); if (w < 1) { const x = p.x - this.perno.x, y = p.y - this.perno.y, z = p.z - this.perno.z; t.multiplyScalar(w); t.x += (1 - w) * (O.x + c0 * x + s0 * z); t.y += (1 - w) * (O.y + y); t.z += (1 - w) * (O.z - s0 * x + c0 * z); } }
    if (this.primo) {   // da fermo: quanto e' gia' vicina la forma approvata, e da che parte e' fuori
      this.primo = false; this.terne(R); const f = v0.setFromMatrixColumn(this.fr[(nr - 3) * nc + (nc >> 1)], 2); this.verso = f.z < 0 ? 1 : -1; this.terne(T); for (let k = 0; k < tot; k++) this.n[k].setFromMatrixColumn(this.fr[k], 2).multiplyScalar(this.verso); this.rialzo(T, true); this.sosta.set(this.alza);
    }
    this.terne(T); for (let k = 0; k < tot; k++) this.n[k].setFromMatrixColumn(this.fr[k], 2).multiplyScalar(this.verso);   // fuori = fuori dalla forma appesa: non si rovescia mai
    // peso e ritardo: posizioni rispetto al corpo ma in assi che non girano con lui
    const sc = persona.scale.y, bx = persona.position.x / sc, bz = persona.position.z / sc, a = this.acc;
    if (this.nuovo) { this.vel.set(0, 0, 0); a[0] = a[1] = 0; } else if (dt > 0) { const k = 1 - Math.exp(-dt / 0.10), px = this.vel.x, pz = this.vel.z; this.vel.x += ((bx - this.prima.x) / dt - px) * k; this.vel.z += ((bz - this.prima.z) / dt - pz) * k; a[0] = lim((this.vel.x - px) / dt, -4, 4); a[1] = lim((this.vel.z - pz) / dt, -4, 4); } this.prima.set(bx, 0, bz);
    const passi = Math.max(1, Math.ceil(dt * 120)), h = dt / passi;
    for (let k = 0; k < tot; k++) {
      const t = gira(T[k], v0), p = P[k], v = V[k], q = this.giu[k]; if (k < FERME * nc || this.nuovo) { p.copy(t); v.set(0, 0, 0); Q[k].copy(p); continue; }
      const w = MOLLA[0] + (MOLLA[1] - MOLLA[0]) * Math.sqrt(q), z = 2 * (SMORZA[0] + (SMORZA[1] - SMORZA[0]) * q) * w, tx = t.x - this.vel.x * ARIA * q * q, tz = t.z - this.vel.z * ARIA * q * q, g = INERZIA * q;
      for (let s = 0; s < passi; s++) { v.x += (w * w * (tx - p.x) - z * v.x - g * a[0]) * h; v.y += (w * w * (t.y - p.y) - z * v.y) * h; v.z += (w * w * (tz - p.z) - z * v.z - g * a[1]) * h; p.addScaledVector(v, h); } Q[k].copy(p);
    }
    // lunghezze e corpo
    for (let k = 0; k < tot; k++) torna(P[k], N[k]);
    const tira = () => { for (const [i, j, l, m] of this.lati) { const p = N[i], q = N[j], d = p.distanceTo(q), v = d > l * TIRA ? l * TIRA : d < l * RACCOGLIE ? l * RACCOGLIE : 0; if (!v) continue; v0.copy(q).sub(p).multiplyScalar((v - d) / d); q.addScaledVector(v0, m); if (m < 1) p.addScaledVector(v0, m - 1); } for (let k = 0; k < FERME * nc; k++) torna(P[k], N[k]); };
    for (let k = FERME * nc; k < tot; k++) { const d = v0.copy(N[k]).sub(T[k]), l = d.length(), m = SCOSTA[0] + (SCOSTA[1] - SCOSTA[0]) * this.giu[k]; if (l > m) N[k].copy(T[k]).addScaledVector(d, m / l); }
    tira(); tira();
    const { alza } = this, E = this.B ??= new Float64Array(tot);
    for (let g = 0; g < 3; g++) {
      this.rialzo(N, g === 0);
      for (let s = 0; s < 2; s++) { for (let j = FERME; j < nr; j++) for (let i = 0; i < nc; i++) { const k = j * nc + i, m = (i ? alza[k - 1] : alza[k]) + (i < nc - 1 ? alza[k + 1] : alza[k]) + (j > FERME ? alza[k - nc] : 0) + (j < nr - 1 ? alza[k + nc] : alza[k]); E[k] = Math.max(alza[k], m * 0.2); } for (let k = FERME * nc; k < tot; k++) alza[k] = E[k]; }   // il rialzo si allarga ai nodi vicini: niente bozzi
      for (let k = FERME * nc; k < tot; k++) N[k].addScaledVector(this.n[k], alza[k]); if (g < 2) tira();
    }
    for (let k = FERME * nc; k < tot; k++) {   // la velocita' perde cio' che la stoffa tesa o il corpo hanno fermato
      const p = gira(N[k], v0), d = v1.copy(p).sub(Q[k]), m = d.lengthSq(); if (!this.nuovo && m > 1e-10) { const b = Math.min(0, V[k].dot(d) / m); V[k].addScaledVector(d, -b); } P[k].copy(p);
    }
    const F = this.terne(N), Ai = m0.copy(A).invert(); for (let k = 0; k < tot; k++) { const b = this.ossa[k]; m1.multiplyMatrices(F[k], this.F0[k]).multiply(this.S).multiply(this.L[k]).setPosition(N[k]); b.matrix.multiplyMatrices(Ai, m1); b.matrixWorldNeedsUpdate = true; }
    this.nuovo = false;
  }
}
