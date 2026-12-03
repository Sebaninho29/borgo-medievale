// A cosa serve: conta nel browser le superfici di terreno che ne hanno un'altra sotto (regola del generatore: 0 m2).
// Si lancia con lo strumento Playwright "run code" (parametro filename: web/strumenti/sovrapposizioni_suolo.js) con
// l'anteprima servita su http://localhost:4173 (vite preview della build).
// Superfici di terreno: le facce rivolte in su delle mesh con materiale selciato_web, lastricato_web, terra_web, prato_web (terra_erbosa no: e' il
// suolo di base, sta sotto tutto). Si campiona il centro di ogni cella da 0,25 m fino a RAGGIO m dalla fontana.
// I punti a meno di LATO m dal lato di un triangolo non contano: sul web le posizioni sono quantizzate per riquadro
// (~0,4 mm), e un lato in comune fra due triangoli di riquadri diversi si sposta di decimi di millimetro in modo
// diverso nei due: un centro di cella che cade proprio sul lato risultava dentro entrambi (sovrapposizione finta di
// una cella intera, 0,06 m2, per una scheggia larga 0,1 mm; nella scena di Blender il lato e' unico).
// Due misure:
//  - sovrapposte: celle con due o piu' superfici (a quote diverse o di materiale diverso) una sopra l'altra;
//  - toppe: le sovrapposte dove quella sotto (entro 3 cm) ha uno spostamento di profondita' piu' forte di quella sopra
//    (citta.js: selciato -4, terra_ -2, il resto 0) e quindi il browser la disegna davanti appena lo sguardo e' radente.
// Le celle vicine si raggruppano (grappoli, con centro in coordinate di Blender: x est, y nord).
async (page) => {
  const RAGGIO = 170;   // m: borgo, porte e strade che escono dalle porte
  const LATO = 0.002;   // m: distanza minima dai lati dei triangoli (oltre la quantizzazione del web)
  await page.goto('http://localhost:4173/?bench&q=medio');
  await page.waitForFunction(() => window.__tutto, null, { timeout: 300000 });
  return await page.evaluate(([RAGGIO, LATO]) => {
    const SUOLI = /^(selciato_web|lastricato_web|terra_web|prato_web)$/;
    const P = 0.25, key = (i, j) => i * 100003 + j, celle = new Map();
    const tris = (o, f) => { const g = o.geometry, Po = g.attributes.position, I = g.index; const n = I ? I.count : Po.count;
      o.updateMatrixWorld(); const e = o.matrixWorld.elements;
      const v = (k) => { const a = I ? I.getX(k) : k; const x = Po.getX(a), y = Po.getY(a), z = Po.getZ(a);
        return [e[0]*x+e[4]*y+e[8]*z+e[12], e[1]*x+e[5]*y+e[9]*z+e[13], e[2]*x+e[6]*y+e[10]*z+e[14]]; };
      for (let t = 0; t < n; t += 3) { const A = v(t), B = v(t+1), C = v(t+2); if (Math.max(A[1], B[1], C[1]) > 0.2) continue;
        // solo le facce rivolte in su (le facce di sotto di aiuole e vialetti non si vedono e non contano)
        const ux = B[0]-A[0], uy = B[1]-A[1], uz = B[2]-A[2], wx = C[0]-A[0], wy = C[1]-A[1], wz = C[2]-A[2];
        const nx = uy*wz - uz*wy, ny = uz*wx - ux*wz, nz = ux*wy - uy*wx;
        if (ny < 0.99 * Math.hypot(nx, ny, nz)) continue;
        f(A, B, C); } };
    // centro della cella (i+0,5; j+0,5)*P: lontano dalle griglie da 0,25 e 0,05 m su cui il generatore traccia i bordi
    const raster = (A, B, C, cb) => { const x0 = Math.min(A[0],B[0],C[0]), x1 = Math.max(A[0],B[0],C[0]), z0 = Math.min(A[2],B[2],C[2]), z1 = Math.max(A[2],B[2],C[2]);
      const d = (B[0]-A[0])*(C[2]-A[2]) - (B[2]-A[2])*(C[0]-A[0]); if (Math.abs(d) < 1e-9) return;
      const lAB = Math.hypot(B[0]-A[0], B[2]-A[2]), lBC = Math.hypot(C[0]-B[0], C[2]-B[2]), lCA = Math.hypot(A[0]-C[0], A[2]-C[2]);
      for (let i = Math.ceil(x0/P - 0.5); (i+0.5)*P <= x1; i++) for (let j = Math.ceil(z0/P - 0.5); (j+0.5)*P <= z1; j++) { const x = (i+0.5)*P, z = (j+0.5)*P;
        if (x * x + z * z > RAGGIO * RAGGIO) continue;
        const u = ((B[0]-x)*(C[2]-z) - (B[2]-z)*(C[0]-x)) / d, w = ((C[0]-x)*(A[2]-z) - (C[2]-z)*(A[0]-x)) / d, s = 1 - u - w;
        // dentro, ad almeno LATO da ogni lato (distanza dal lato opposto a un vertice = coordinata baricentrica x altezza)
        if (u * Math.abs(d) > LATO * lBC && w * Math.abs(d) > LATO * lCA && s * Math.abs(d) > LATO * lAB) cb(i, j, u*A[1] + w*B[1] + s*C[1]); } };
    window.__scena.traverse((o) => {
      if (!o.isMesh || o.isInstancedMesh || !SUOLI.test(o.material.name)) return;
      const m = o.material, off = m.polygonOffset ? m.polygonOffsetFactor : 0;
      tris(o, (A, B, C) => raster(A, B, C, (i, j, y) => { const k = key(i, j); let l = celle.get(k); if (!l) celle.set(k, l = []);
        if (!l.some((s) => s.n === m.name && Math.abs(s.y - y) < 1e-4)) l.push({ y, n: m.name, off, mesh: o.name }); }));
    });
    const sovr = new Map(), toppe = new Map();
    for (const [k, l] of celle) {
      if (l.length < 2) continue;
      l.sort((a, b) => b.y - a.y); const top = l[0];
      sovr.set(k, { top, sotto: l[1], dz: top.y - l[1].y });
      const vince = l.slice(1).filter((s) => top.y - s.y < 0.03 && s.off < top.off).sort((a, b) => a.off - b.off)[0];
      if (vince) toppe.set(k, { top, sotto: vince, dz: top.y - vince.y });
    }
    const kij = (k) => { const i = Math.round(k / 100003); return [i, k - i * 100003]; };
    const grappoli = (male) => {
      const vis = new Set(), gr = [];
      for (const k of male.keys()) { if (vis.has(k)) continue; vis.add(k); const q = [k], el = [];
        while (q.length) { const kk = q.pop(); el.push([kk, male.get(kk)]); const [i, j] = kij(kk);
          for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) { const k2 = key(i + a, j + b); if (male.has(k2) && !vis.has(k2)) { vis.add(k2); q.push(k2); } } }
        const xs = el.map(([kk]) => (kij(kk)[0] + 0.5) * P), ys = el.map(([kk]) => -(kij(kk)[1] + 0.5) * P);
        const coppie = {}; for (const [, v] of el) { const c = v.sotto.n + ' sotto ' + v.top.n; coppie[c] = (coppie[c] || 0) + 1; }
        gr.push({ area: +(el.length * P * P).toFixed(2), centro: [+(xs.reduce((a, b) => a + b) / xs.length).toFixed(1), +(ys.reduce((a, b) => a + b) / ys.length).toFixed(1)],
          larg: [+(Math.max(...xs) - Math.min(...xs) + P).toFixed(1), +(Math.max(...ys) - Math.min(...ys) + P).toFixed(1)], coppie,
          dz: +(el.reduce((s, [, v]) => s + v.dz, 0) / el.length).toFixed(4), mesh: el[0][1].sotto.mesh + ' / ' + el[0][1].top.mesh });
      }
      gr.sort((a, b) => b.area - a.area);
      const tot = {}; for (const g of gr) for (const [c, n] of Object.entries(g.coppie)) tot[c] = +((tot[c] || 0) + n * P * P).toFixed(2);
      return { grappoli: gr.length, area: +gr.reduce((s, g) => s + g.area, 0).toFixed(2), perCoppia: tot, grandi: gr.filter((g) => g.area >= 1).length,
               lista: gr.slice(0, 30).map((g) => JSON.stringify(g)) };
    };
    return { celle: celle.size, raggio: RAGGIO, sovrapposte: grappoli(sovr), toppe: grappoli(toppe) };
  }, [RAGGIO, LATO]);
}
