// A cosa serve: trova nel browser le toppe di terra scoperta in mezzo al selciato (macchie che il generatore doveva lastricare).
// Si lancia con lo strumento Playwright "run code" (parametro filename: web/strumenti/toppe_scoperte.js) con
// l'anteprima servita su http://localhost:4173 (vite preview della build).
// Cella 0,25 m: suolo in cima = il terreno piu' alto (selciato/lastricato = pavimentato; terra_erbosa = terra delle toppe).
// Confini: le celle sotto un tetto o un solaio (facce rivolte in su di mesh non di suolo, sopra 1,5 m) e i piedi dei muri
// (celle attraversate a PIEDE m da un triangolo di una mesh non di suolo). Sotto le case il suolo e' la stessa terra
// erbosa: senza confini una striscia fra due case si univa alla terra sotto gli edifici e diventava una macchia enorme.
// Toppa = gruppo di celle di terra a cielo aperto, fuori dai muri, area 0,3-40 m2, con un bordo libero (non tetto, non
// muro) lastricato almeno per meta'. bordoLibero = parte del bordo non chiusa da muri o tetti.
// Giardini e orti esclusi (come nel generatore, "terra vicino a terra"): la terra delle toppe e' solo terra_erbosa; un
// gruppo che tocca la terra (terra_web: aiuole degli orti, vialetti dei giardini, terra battuta) o il prato dei giardini
// (prato_web) non e' una toppa e va nell'elenco 'escluse'.
async (page) => {
  await page.goto('http://localhost:4173/?bench&q=medio');
  await page.waitForFunction(() => window.__tutto, null, { timeout: 300000 });
  return await page.evaluate(() => {
    const RAGGIO = 120, P = 0.25, PIEDE = 0.3, key = (i, j) => i * 100003 + j;
    const PAV = /^(selciato_web|lastricato_web)$/, TER = /^terra_erbosa_web$/, GIARDINO = /^(terra_web|prato_web)$/, SUOLO = /^(selciato_web|lastricato_web|terra_web|terra_erbosa_web|prato_web|terra_fossato_web)$/;
    const top = new Map(), cop = new Set(), muro = new Set();
    const tris = (o, f, nmin) => { const g = o.geometry, Po = g.attributes.position, I = g.index; const n = I ? I.count : Po.count;
      o.updateMatrixWorld(); const e = o.matrixWorld.elements;
      const v = (k) => { const a = I ? I.getX(k) : k; const x = Po.getX(a), y = Po.getY(a), z = Po.getZ(a);
        return [e[0]*x+e[4]*y+e[8]*z+e[12], e[1]*x+e[5]*y+e[9]*z+e[13], e[2]*x+e[6]*y+e[10]*z+e[14]]; };
      for (let t = 0; t < n; t += 3) { const A = v(t), B = v(t+1), C = v(t+2);
        const ux = B[0]-A[0], uy = B[1]-A[1], uz = B[2]-A[2], wx = C[0]-A[0], wy = C[1]-A[1], wz = C[2]-A[2];
        const nx = uy*wz - uz*wy, ny = uz*wx - ux*wz, nz = ux*wy - uy*wx;
        if (Math.abs(ny) < nmin * Math.hypot(nx, ny, nz)) continue; f(A, B, C); } };
    const raster = (A, B, C, cb) => { const x0 = Math.min(A[0],B[0],C[0]), x1 = Math.max(A[0],B[0],C[0]), z0 = Math.min(A[2],B[2],C[2]), z1 = Math.max(A[2],B[2],C[2]);
      if (x1 < -RAGGIO || x0 > RAGGIO || z1 < -RAGGIO || z0 > RAGGIO) return;
      const d = (B[0]-A[0])*(C[2]-A[2]) - (B[2]-A[2])*(C[0]-A[0]); if (Math.abs(d) < 1e-9) return;
      for (let i = Math.ceil(x0/P - 0.5); (i+0.5)*P <= x1; i++) for (let j = Math.ceil(z0/P - 0.5); (j+0.5)*P <= z1; j++) { const x = (i+0.5)*P, z = (j+0.5)*P;
        if (x*x + z*z > RAGGIO*RAGGIO) continue;
        const u = ((B[0]-x)*(C[2]-z) - (B[2]-z)*(C[0]-x)) / d, w = ((C[0]-x)*(A[2]-z) - (C[2]-z)*(A[0]-x)) / d, s = 1 - u - w;
        if (u > -1e-7 && w > -1e-7 && s > -1e-7) cb(i, j, u*A[1] + w*B[1] + s*C[1]); } };
    window.__scena.traverse((o) => {
      if (!o.isMesh || o.isInstancedMesh || !o.visible) return;
      const nome = o.material && o.material.name;
      if (SUOLO.test(nome)) tris(o, (A, B, C) => { if (Math.max(A[1], B[1], C[1]) > 0.3) return;
        raster(A, B, C, (i, j, y) => { const k = key(i, j), t = top.get(k); if (!t || y > t.y + 1e-4) top.set(k, { y, n: nome }); }); }, 0.99);
      else {
        tris(o, (A, B, C) => { if (Math.min(A[1], B[1], C[1]) < 1.5) return; raster(A, B, C, (i, j) => cop.add(key(i, j))); }, 0.3);
        // piedi dei muri: segmento dove il triangolo taglia il piano a quota PIEDE, campionato ogni P/3
        tris(o, (A, B, C) => { if (Math.min(A[1], B[1], C[1]) > PIEDE || Math.max(A[1], B[1], C[1]) < PIEDE) return;
          const q = []; for (const [U, V] of [[A, B], [B, C], [C, A]]) { if ((U[1] - PIEDE) * (V[1] - PIEDE) > 0 || U[1] === V[1]) continue;
            const t = (PIEDE - U[1]) / (V[1] - U[1]); q.push([U[0] + t * (V[0] - U[0]), U[2] + t * (V[2] - U[2])]); }
          if (q.length < 2) return; const [a, b] = q, n = Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / (P / 3)) + 1;
          if (Math.abs(a[0]) > RAGGIO + 5 || Math.abs(a[1]) > RAGGIO + 5) return;
          for (let s = 0; s <= n; s++) { const x = a[0] + (b[0] - a[0]) * s / n, z = a[1] + (b[1] - a[1]) * s / n; muro.add(key(Math.floor(x / P), Math.floor(z / P))); } }, 0);
      }
    });
    const kij = (k) => { const i = Math.round(k / 100003); return [i, k - i * 100003]; };
    const chiusa = (k) => cop.has(k) || muro.has(k);   // confine: sotto un tetto o al piede di un muro
    const aperta = (k) => { const t = top.get(k); return t && TER.test(t.n) && !chiusa(k); };
    const vis = new Set(), out = [], escluse = [];
    for (const k of top.keys()) {
      if (vis.has(k) || !aperta(k)) continue;
      vis.add(k); const q = [k], el = []; let troppo = false;
      while (q.length) { const kk = q.pop(); el.push(kk); if (el.length > 40 / (P*P)) { troppo = true; }
        const [i, j] = kij(kk);
        for (const [a, b] of [[1,0],[-1,0],[0,1],[0,-1]]) { const k2 = key(i+a, j+b);
          if (!vis.has(k2) && aperta(k2)) { vis.add(k2); q.push(k2); } } }
      if (troppo) continue;
      const area = el.length * P * P; if (area < 0.3) continue;
      const S = new Set(el), bordo = new Set();
      for (const kk of el) { const [i, j] = kij(kk); for (const [a, b] of [[1,0],[-1,0],[0,1],[0,-1]]) { const k2 = key(i+a, j+b); if (!S.has(k2)) bordo.add(k2); } }
      let pav = 0, libero = 0;
      for (const b of bordo) { if (chiusa(b)) continue; libero++; const t2 = top.get(b); if (t2 && PAV.test(t2.n)) pav++; }
      if (!libero || pav < 0.5 * libero) continue;
      const xs = el.map((kk) => (kij(kk)[0] + 0.5) * P), zs = el.map((kk) => (kij(kk)[1] + 0.5) * P);
      const cx = xs.reduce((a, b) => a + b) / xs.length, cz = zs.reduce((a, b) => a + b) / zs.length;
      const giardino = {}; for (const b of bordo) { const t2 = top.get(b); if (t2 && GIARDINO.test(t2.n)) giardino[t2.n] = (giardino[t2.n] || 0) + 1; }
      if (Object.keys(giardino).length) {   // accanto a orti, vialetti, prato dei giardini o terra battuta: voluta
        escluse.push({ area: +area.toFixed(2), blender: [+cx.toFixed(1), +(-cz).toFixed(1)], bordoGiardino: giardino }); continue; }
      const tipi = {}; for (const kk of el) { const n = top.get(kk).n; tipi[n] = (tipi[n] || 0) + 1; }
      out.push({ area: +area.toFixed(2), blender: [+cx.toFixed(1), +(-cz).toFixed(1)], bordoLibero: +(libero / bordo.size).toFixed(2),
                 bordoPav: +(pav / libero).toFixed(2), tipi });
    }
    out.sort((a, b) => b.area - a.area); escluse.sort((a, b) => b.area - a.area);
    return { toppe: out.length, area: +out.reduce((s, t) => s + t.area, 0).toFixed(2), lista: out,
             escluse_giardini_orti: escluse.length, escluse };
  });
}
