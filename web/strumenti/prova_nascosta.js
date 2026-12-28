// Citta' nascosta: nessun pezzo deve mancare. Gira nel browser (Playwright, sito acceso su 4173, preset telefono). Da punti a caso
// dei percorsi (web/_esportazione/punti_nascosta.json, scritto da calcola_nascosta.mjs) guarda in 8 direzioni e
// disegna lo stesso istante con e senza la citta' nascosta: i pixel devono essere uguali. PARTE = [da, a] sceglie i punti, PUNTI = l'elenco, VERI = true per escludere i trapelamenti (si sostituiscono nel testo prima di lanciarla).
async (page) => {
  const [da, a] = PARTE; await page.setViewportSize({ width: 800, height: 393 }); const err = []; page.on('console', (m) => ['error', 'warning'].includes(m.type()) && err.push(m.text().slice(0, 300)));
  await page.goto('http://localhost:4173/?bench&audio=0&q=telefono'); await page.waitForFunction(() => window.__tutto, null, { timeout: 100000 });
  const punti = PUNTI;
  return page.evaluate(async ([punti, da, a, veri]) => { window.__pixel(1);
    if (veri) window.__scena.traverse((o) => { if (o.material?.polygonOffset) o.material.polygonOffset = false; });   // il selciato, disegnato un po' in avanti, trapela dal piede dei muri: cosi' restano solo i pezzi veri
    window.__vento({ fermo: true }); const male = [], t0 = performance.now(); const istogramma = [0, 0, 0, 0, 0, 0]; let n = 0, acceso = 0, dis = 0;
    for (let i = da; i < a && i < punti.length; i++) { const [x, y, z] = punti[i], g = (i * 37) % 45; for (let k = 0; k < 8; k++) {
      window.__vista(x, -z, y + 1.7, g + k * 45, k % 2 ? 8 : -4, true, 75); const r = window.__confrontaNascosta(); n++; if (r.diversi) istogramma[Math.min(5, Math.floor(Math.log10(r.diversi) * 2))]++; acceso += r.acceso; dis += r.disegnati; if (r.diversi) male.push({ i, posto: [x, -z, +(y + 1.7).toFixed(2)], yaw: g + k * 45, ...r }); }
      if (i % 5 === 0) await new Promise((ok) => setTimeout(ok, 0)); }
    return { prove: n, acceso, pezziMedi: Math.round(dis / n), male: male.length, istogramma, esempi: male.sort((p, q) => q.diversi - p.diversi).slice(0, 12), secondi: Math.round((performance.now() - t0) / 1000) }; }, [punti, da, a, VERI]).then((r) => ({ ...r, err }));
}
