// Vicino e lontano mai insieme: gira nel browser (Playwright, sito acceso su 4173). Cammina per 240 punti fra le due porte, la
// collina, il sagrato e i giardini dei nobili e a ogni passo controlla ogni albero: o cartello o modello, uno solo, nello stesso posto e con la stessa scala.
async (page) => {
  const esiti = {};
  for (const q of ['telefono', 'medio', 'alto']) {
    await page.goto(`http://localhost:4173/?bench&audio=0&q=${q}`); await page.waitForFunction(() => window.__tutto, null, { timeout: 100000 });
    esiti[q] = await page.evaluate(async () => {
      const s = window.__scena, imp = s.getObjectByName('campagna:alberi'), tr = [], N = imp.count, r = { distanza: window.__alberi().distanza, controlli: 0, doppi: 0, assenti: 0, fuoriPosto: 0, vicini: 0 };
      s.traverse((o) => /^campagna:.*:tronco$/.test(o.name) && tr.push(o)); const ch = tr.map((o) => s.getObjectByName(o.name.replace('tronco', 'chioma')));
      const posto = Array(N).fill(null), punti = [], k3 = (e, i) => `${e[i * 16 + 12].toFixed(2)};${e[i * 16 + 13].toFixed(2)};${e[i * 16 + 14].toFixed(2)}`;
      for (const [a, b] of [[[116, 16], [262, 26]], [[262, 26], [352, 22]], [[9, -92], [20, -262]], [[176, 64], [150, -30]], [[-30, 30], [12, 44]], [[-80, 0], [-44, 58]]]) for (let i = 0; i < 40; i++) punti.push([a[0] + (b[0] - a[0]) * i / 39, a[1] + (b[1] - a[1]) * i / 39]);
      const visto = (e, i) => Math.hypot(e[i * 16], e[i * 16 + 1], e[i * 16 + 2]) > 1e-6;
      for (const [x, y] of punti) { window.__vista(x, y, 8, 0, 0, true, 70); await new Promise((ok) => setTimeout(ok, 115)); await new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok)));
        const E = imp.instanceMatrix.array, m = new Map(); tr.forEach((o, j) => { if (o.visible !== ch[j].visible || o.count !== ch[j].count) r.fuoriPosto++; if (o.visible) for (let i = 0; i < o.count; i++) { const k = k3(o.instanceMatrix.array, i); m.set(k, (m.get(k) || 0) + 1); } });
        let nascosti = 0; for (let i = 0; i < N; i++) { r.controlli++; if (visto(E, i)) { const k = k3(E, i); posto[i] ??= k; if (m.has(k)) r.doppi++; } else { nascosti++; if (posto[i] && !m.has(posto[i])) r.assenti++; } }
        let tot = 0; for (const v of m.values()) tot += v; if (tot !== nascosti) r.fuoriPosto++; r.vicini = Math.max(r.vicini, tot); }
      return r; });
  }
  return esiti;
}
