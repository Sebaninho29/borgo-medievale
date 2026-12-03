// A cosa serve: diagnosi delle prestazioni sul telefono (solo misure, non cambia nulla nel sito).
// Si lancia con lo strumento Playwright "run code" (parametro filename: web/strumenti/diagnosi_telefono.js) con
// l'anteprima servita su http://localhost:4173 (vite preview della build).
// Emula un telefono Android di fascia media (393x800 CSS, dpr 2,75, touch: il sito sceglie da solo il livello telefono) con la CPU
// rallentata RALLENTA volte, alla partenza (ponte della Porta Est). Q = '' lascia scegliere al sito, oppure forza un livello.
// 1) caricamento: fps ogni 500 ms e attivita' lunghe del thread principale (oltre 50 ms), fino a 12 s dopo la fine
//    del caricamento; a parte quelle venute dopo __pronto (cioe' a pagina gia' giocabile);
// 2) a regime, dalla partenza: triangoli, draw call, tempo GPU e fps togliendo una cosa alla volta.
// La GPU resta quella del PC: valgono i confronti fra le righe, non i valori assoluti.
// "Meta' lontana" = ovest: i quadranti 0 e 2 (livelli col quadranti) o i riquadri con colonna negativa (livello telefono,
// riquadri da 50 m: citta.js, chiaveRiquadro). Nel livello telefono l'HUD mostra anche i triangoli delle ombre.
async (page) => {
  const RALLENTA = 4, Q = '';
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('Emulation.setDeviceMetricsOverride', { width: 393, height: 800, deviceScaleFactor: 2.75, mobile: true });
  await cdp.send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: RALLENTA });
  await page.addInitScript(() => {
    const d = window.__diag = { fotogrammi: [], lunghi: [], pronto: null, tutto: null };
    const giro = (t) => { d.fotogrammi.push(t);
      if (!d.pronto && window.__pronto) d.pronto = t; if (!d.tutto && window.__tutto) d.tutto = t; requestAnimationFrame(giro); };
    requestAnimationFrame(giro);
    try { new PerformanceObserver((l) => { for (const e of l.getEntries()) d.lunghi.push([Math.round(e.startTime), Math.round(e.duration)]); })
      .observe({ type: 'longtask', buffered: true }); } catch (e) {}
  });
  await page.goto('http://localhost:4173/?bench' + (Q ? '&q=' + Q : ''));
  await page.waitForFunction(() => window.__tutto, null, { timeout: 600000 });
  await page.waitForTimeout(12000);
  const car = await page.evaluate(() => {
    const d = window.__diag, f = d.fotogrammi, fine = f[f.length - 1], fasi = [];
    for (let t = 0; t < fine; t += 500) {
      const n = f.filter((x) => x >= t && x < t + 500).length;
      const lung = d.lunghi.filter(([s, du]) => s < t + 500 && s + du > t).reduce((a, [s, du]) => a + Math.min(s + du, t + 500) - Math.max(s, t), 0);
      fasi.push([+(t / 1000).toFixed(1), n * 2, Math.round(lung)]);
    }
    const pronto = window.__pronto;
    return { touch: matchMedia('(pointer: coarse)').matches, qualita: pronto.qualita, gpu: pronto.gpu,
      tela: [innerWidth, innerHeight, devicePixelRatio], pronto_s: +(d.pronto / 1000).toFixed(1), tutto_s: +(d.tutto / 1000).toFixed(1),
      lunghi_oltre_200ms: d.lunghi.filter(([, du]) => du > 200).map(([s, du]) => [+(s / 1000).toFixed(1), du]),
      lunghi_dopo_pronto: d.lunghi.filter(([s]) => s >= d.pronto).map(([s, du]) => [+(s / 1000).toFixed(1), du]),
      pixel: window.__statistiche().pixel, fasi };
  });
  // --- a regime: stessa vista della partenza; una cosa alla volta ---
  const misura = async (nome) => {
    await page.waitForTimeout(2500);
    return await page.evaluate(async (nome) => {
      const hud = document.getElementById('hud').textContent;
      const f0 = window.__diag.fotogrammi.length, t0 = performance.now();
      const gpu = await window.__tempoGPU(90);
      const fps = (window.__diag.fotogrammi.length - f0) * 1000 / (performance.now() - t0);
      return { nome, hud, fps: +fps.toFixed(1), gpu_ms: gpu ? +gpu.mediana.toFixed(2) : null };
    }, nome);
  };
  const S = (fn, arg) => page.evaluate(fn, arg);
  const ris = [];
  ris.push(await misura('tutto (preset del telefono)'));
  // ombre del sole spente
  await S(() => window.__scena.traverse((o) => { if (o.isSunLight) o.castShadow = false; }));
  ris.push(await misura('senza ombre'));
  await S(() => window.__scena.traverse((o) => { if (o.isSunLight) o.castShadow = true; }));
  // campagna (oltre il fossato) nascosta
  await S(() => window.__scena.traverse((o) => { if (o.isMesh && /^citta:c:/.test(o.name)) o.visible = false; }));
  ris.push(await misura('senza campagna'));
  await S(() => window.__scena.traverse((o) => { if (o.isMesh && /^citta:c:/.test(o.name)) o.visible = true; }));
  // meta' ovest della citta' (quadranti 0 e 2, oltre ~116 m dalla partenza) nascosta: effetto di una distanza di vista
  await S(() => window.__scena.traverse((o) => { if (o.isMesh && /^citta:(?:[02]|r-\d+_-?\d+):/.test(o.name)) o.visible = false; }));
  ris.push(await misura('senza la meta\' lontana della citta\''));
  await S(() => window.__scena.traverse((o) => { if (o.isMesh && /^citta:(?:[02]|r-\d+_-?\d+):/.test(o.name)) o.visible = true; }));
  // alberi (impostori e alberi veri)
  await S(() => window.__scena.traverse((o) => { if (/^(impostori|alberi):/.test(o.name)) o.visible = false; }));
  ris.push(await misura('senza alberi'));
  await S(() => window.__scena.traverse((o) => { if (/^(impostori|alberi):/.test(o.name)) o.visible = true; }));
  // texture: tutte le mappe di colore sostituite da una texture 1x1 dello stesso tipo (niente ricompilazione)
  await S(() => { window.__mappe = [];
    window.__scena.traverse((o) => { const m = o.material; if (!o.isMesh || !m || !m.map || m.map.__uno) return;
      if (!window.__uno) { window.__uno = m.map.clone(); window.__uno.image = Object.assign(document.createElement('canvas'), { width: 1, height: 1 }); window.__uno.needsUpdate = true; window.__uno.__uno = true; }
      window.__mappe.push([m, m.map, m.normalMap, m.roughnessMap]); m.map = window.__uno;
      if (m.normalMap) m.normalMap = window.__uno; if (m.roughnessMap) m.roughnessMap = window.__uno; }); });
  ris.push(await misura('texture 1x1 (costo delle texture)'));
  await S(() => { for (const [m, a, b, c] of window.__mappe) { m.map = a; m.normalMap = b; m.roughnessMap = c; } });
  // risoluzione: meta' dei pixel in ogni direzione (un quarto dei pixel)
  await cdp.send('Emulation.setDeviceMetricsOverride', { width: 197, height: 400, deviceScaleFactor: 2.75, mobile: true });
  ris.push(await misura('un quarto dei pixel (risoluzione 0,5)'));
  await cdp.send('Emulation.setDeviceMetricsOverride', { width: 393, height: 800, deviceScaleFactor: 2.75, mobile: true });
  ris.push(await misura('di nuovo tutto (controllo)'));
  // dentro la citta' (piazza), per confronto con i 40 fps del telefono
  await S(() => window.__vista(0, -7, 1.7, 0, 0, true));
  ris.push(await misura('in piazza, verso nord'));
  // triangoli per categoria nell'intera scena (non solo quelli in vista)
  await S(() => window.__vista(127, 15.6, 1.7, 90, 0, true));
  await page.waitForTimeout(1500);
  const conti = await S(() => {
    const cats = {};
    window.__scena.traverse((o) => { if (!o.isMesh || !o.visible || !o.geometry) return;
      const g = o.geometry, tri = (g.index ? g.index.count : g.attributes.position.count) / 3 * (o.isInstancedMesh ? o.count : 1);
      const k = /^citta:c:/.test(o.name) ? 'campagna' : /^citta:(?:[13]|r\d+_-?\d+):/.test(o.name) ? 'citta est (vicina)' : /^citta:(?:[02]|r-\d+_-?\d+):/.test(o.name) ? 'citta ovest (lontana)'
        : /^ombra:/.test(o.name) ? 'tessere ombre' : /^(impostori|alberi):/.test(o.name) ? 'alberi' : 'altro';
      cats[k] = cats[k] || { mesh: 0, tri: 0 }; cats[k].mesh++; cats[k].tri += tri; });
    for (const k in cats) cats[k].tri = Math.round(cats[k].tri / 1000) + 'k';
    return cats;
  });
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 1 });
  await cdp.send('Emulation.clearDeviceMetricsOverride');
  return { rallentamento_cpu: RALLENTA, caricamento: car, regime: ris, categorie: conti };
}
