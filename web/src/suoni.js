// Suoni d'ambiente del borgo (Web Audio). Caricato da main.js solo dopo l'ingresso (import dinamico), con il contesto
// audio gia' creato e avviato dentro il clic o tocco di "Entra" (i browser lo impongono). ?audio=0 = niente audio.
// - sorgenti con posizione (public/suoni/sorgenti.json, da strumenti/posizioni_suoni.py): attive solo le piu' udibili,
//   al massimo VOCI.telefono / VOCI.altri insieme; panner equalpower (HRTF costa una convoluzione per voce e serve
//   solo in cuffia); il fossato e' una linea: una voce sola, nel punto della linea piu' vicino a chi ascolta;
// - sottofondi senza posizione (vento della campagna, vento cupo delle mura, uccelli) con il volume dato dalla zona;
// - loop senza buchi: loopStart/loopEnd dalla durata esatta (public/suoni/suoni.json, da strumenti/prepara_suoni.py),
//   anche se il browser lascia il ritardo iniziale dell'AAC;
// - muto (pulsante "Suoni" e tasto M), ricordato in localStorage; pausa quando la scheda e' nascosta.
// Coordinate del sito (three): x est, y alto, z = -nord.
import { uniformiVento, VENTO } from './citta.js';

// ============================== PARAMETRI ==============================
const VOLUME = 0.4;                      // volume generale (medio-basso)
const VOCI = { telefono: 6, altri: 10 }; // sorgenti con posizione attive insieme
const AGGIORNA = 0.25;                   // s fra due scelte delle voci e dei volumi di zona
const DISSOLVI = 0.8;                    // s: entrata e uscita di una voce
const PREFERENZA = 'borgo.suoni';        // chiave in localStorage: '0' = muto
const SCARICA_DOPO = 60;                 // s senza bisogno (e lontano) -> il suono decodificato si libera (memoria)
const PRIMING_AAC = 1024;                // campioni di ritardo iniziale dell'encoder AAC di ffmpeg
// tipi di sorgente: file, volume (tarato sul livello medio di ogni file; da ritoccare all'ascolto), distanza di
// riferimento e attenuazione (modello 'inverse' del PannerNode), raggio oltre il quale non si considera, voci massime.
// Primo ascolto (10/12/2026): teli -10 dB e al massimo 2 voci, fossato -4 dB, canneti +3 dB, insegna +4 dB; pozzo tolto
// (tolto anche da sorgenti.json; se posizioni_suoni.py lo rimette, senza tipo qui non suona; l'abbeveratoio accanto resta).
// Secondo ascolto: fossato altri -3 dB, canneti altri +2 dB, insegna altri +6 dB e riferimento da 2 a 4 m,
// fontana con raggio 25 m (era 45), attenuazione doppia e 'sfuma' = metri finali del raggio in cui il volume scende a 0
const TIPI = {
  fontana:      { file: 'fontana', vol: 1.5, ref: 4, rolloff: 2, raggio: 25, sfuma: 6 },
  abbeveratoio: { file: 'abbeveratoio', vol: 0.5, ref: 1.5, rolloff: 1, raggio: 18, max: 2 },
  forgia:       { file: 'fuoco_forgia', vol: 2.5, ref: 2.5, rolloff: 1, raggio: 28 },
  forno:        { file: 'fuoco_forno', vol: 1.4, ref: 2.5, rolloff: 1, raggio: 25 },
  teli:         { file: 'teli', vol: 0.174, ref: 3, rolloff: 1, raggio: 22, max: 2 },
  canneto:      { file: 'canneti', vol: 0.622, ref: 4, rolloff: 1, raggio: 35, max: 2 },
  fossato:      { file: 'fossato', vol: 0.536, ref: 4, rolloff: 1, raggio: 40 },
  // insegna: niente loop, un cigolio quando il pendolo inverte il moto (stessa formula di citta.js, VENTO.insegna)
  insegna:      { file: 'insegna_cigolii', vol: 1.265, ref: 4, rolloff: 1, raggio: 20, colpi: true },
};
const INSEGNA = { probabilita: 0.4, pausaMin: 3.5, ventoMin: 0.3 };   // cigolio a una inversione su ~2,5; non sovrapposti
// sottofondi: volume pieno (zona giusta) e forma delle zone. distanza dalle mura con segno: + fuori, - dentro (m).
// Primo ascolto: vento della campagna +4 dB solo fuori (dentro resta 0,07 assoluto), uccelli -4 dB
const SOTTOFONDI = {
  vento:   { file: 'vento_campagna', vol: 0.444, dentro: 0.158, taglioDentro: 900, taglioFuori: 16000,
             fuoriDa: -10, fuoriA: 10 },     // dentro le mura: 0,158 del volume (= 0,07) e senza acuti (piazza e vicoli)
  mura:    { file: 'vento_campagna', vol: 0.887, taglio: 700, vicino: 25, sopra: 4 },  // passa-basso doppio = cupo;
                                             // dopo il secondo ascolto: +4 dB e taglio da 450 a 700 Hz
                                             // pieno sul camminamento (piedi oltre 'sopra' m), sfuma entro 'vicino' m
  campagna:{ file: 'uccelli_campagna', vol: 0.082, fuoriDa: -25, fuoriA: 5 },          // sfuma nei primi ~25 m dentro
  piazza:  { file: 'uccelli_piazza', vol: 0.063, pieno: 20, nullo: 55 },              // distanza dalla fontana (m)
};
const PAUSE_UCCELLI = { ogniMin: 20, ogniMax: 40, minimo: 0.15, tau: 3 };   // il canto sale e scende, non e' un disco
// =======================================================================

export function avviaSuoni({ ctx, base, camera, altezza, telefono, borgoIntero }) {
  const cartella = base + 'suoni/';
  const master = ctx.createGain(); master.gain.value = VOLUME; master.connect(ctx.destination);
  const listener = ctx.listener;
  const maxVoci = telefono ? VOCI.telefono : VOCI.altri;
  let muto = leggiMuto(), dati = null, elenco = null, pronti = false, tAgg = 0, tScarica = 0;
  const buffer = new Map();      // nome -> { buf, inizio, fine, eccesso } | Promise
  const serve = new Map();       // nome -> ultimo istante (ctx) in cui una sorgente vicina lo voleva
  const voci = new Map();        // chiave sorgente -> voce attiva
  const sotto = {};              // sottofondi
  const zona = { mura: 0, esterno: 0, piazza: 0, piedi: 0 };
  let coda = Promise.resolve();  // un file alla volta

  // --- pulsante e tasto M ---------------------------------------------------
  const btn = document.createElement('button');
  btn.id = 'btn-suoni'; btn.title = 'Suoni sì/no (M)';
  document.getElementById('strumenti')?.prepend(btn);
  const scriviBtn = () => { btn.textContent = muto ? 'Suoni: no' : 'Suoni: sì'; };
  scriviBtn();
  btn.addEventListener('click', () => impostaMuto(!muto));
  addEventListener('keydown', (e) => {
    if (e.code !== 'KeyM' || e.repeat || /^(INPUT|TEXTAREA)$/.test(e.target?.tagName || '')) return;
    impostaMuto(!muto);
  });
  function impostaMuto(m) {
    muto = m; scriviBtn();
    try { localStorage.setItem(PREFERENZA, m ? '0' : '1'); } catch (e) { /* archivio non disponibile: vale per la visita */ }
    applicaStato();
    if (!m) avviaCaricamento();
  }
  // --- pausa: muto, scheda nascosta (anche telefono bloccato), contesto interrotto (Safari: chiamate) ---------
  const deveSuonare = () => !muto && document.visibilityState === 'visible';
  function applicaStato() {
    if (deveSuonare()) { if (ctx.state !== 'running') ctx.resume().catch(() => {}); }
    else if (ctx.state === 'running') ctx.suspend().catch(() => {});
  }
  document.addEventListener('visibilitychange', applicaStato);
  addEventListener('pagehide', () => { if (ctx.state === 'running') ctx.suspend().catch(() => {}); });
  addEventListener('pageshow', applicaStato);
  ctx.addEventListener('statechange', () => { if (ctx.state !== 'running' && deveSuonare()) ctx.resume().catch(() => {}); });
  // dove il browser rifiuta di ripartire senza un gesto (iPhone), riparte al primo tocco o clic
  const riprendi = () => { if (deveSuonare() && ctx.state !== 'running') ctx.resume().catch(() => {}); };
  addEventListener('pointerdown', riprendi, true); addEventListener('touchend', riprendi, true);
  applicaStato();

  // --- dati e caricamento (solo dopo il borgo intero, mai col muto) --------------------------------
  let caricamentoAvviato = false;
  function avviaCaricamento() {
    if (caricamentoAvviato || muto) return;
    caricamentoAvviato = true;
    Promise.resolve(borgoIntero).then(async () => {
      [dati, elenco] = await Promise.all([fetch(cartella + 'sorgenti.json').then((r) => r.json()),
        fetch(cartella + 'suoni.json').then((r) => r.json()).then((j) => j.file)]);
      preparaFossato();
      pronti = true;
      for (const k of ['vento', 'campagna', 'piazza']) carica(SOTTOFONDI[k].file);
    }).catch((e) => console.warn('Suoni: dati non caricati', e));
  }
  avviaCaricamento();

  const falliti = new Set();      // file che non si sono scaricati: non si richiedono di nuovo in questa visita
  function carica(nome) {
    if (buffer.has(nome) || falliti.has(nome)) return buffer.get(nome);
    const p = coda = coda.then(async () => {
      const r = await fetch(cartella + nome + '.m4a', { priority: 'low' });
      const buf = await ctx.decodeAudioData(await r.arrayBuffer());
      buffer.set(nome, regioneLoop(nome, buf));
    }).catch((e) => { buffer.delete(nome); falliti.add(nome); console.warn('Suoni: ' + nome, e); });
    buffer.set(nome, p);
    return p;
  }
  // durata voluta in campioni del contesto; se il buffer e' piu' lungo, il browser ha lasciato il ritardo dell'AAC
  function regioneLoop(nome, buf) {
    const e = elenco[nome], sr = buf.sampleRate, voluti = Math.round(e.campioni * sr / e.hz);
    const eccesso = buf.length - voluti;
    let inizio = 0;
    if (eccesso > 2) inizio = Math.min(eccesso, Math.round(PRIMING_AAC * sr / e.hz));
    return { buf, inizio: inizio / sr, fine: (inizio + Math.min(voluti, buf.length - inizio)) / sr, eccesso };
  }
  const pronto = (nome) => { const b = buffer.get(nome); return b && !(b instanceof Promise) ? b : null; };

  // --- fossato: linea chiusa ------------------------------------------------------------------------
  let fossato = null;
  function preparaFossato() {
    const l = dati.fossato.linea;
    fossato = { y: dati.fossato.quota + 0.3, x: l.map((p) => p[0]), z: l.map((p) => p[1]) };
  }
  function puntoFossato(px, pz, out) {   // punto della linea piu' vicino (in pianta)
    const { x, z } = fossato, n = x.length;
    let best = Infinity;
    for (let i = 0; i < n; i++) {
      const j = (i + 1) % n, ax = x[i], az = z[i], dx = x[j] - ax, dz = z[j] - az;
      const t = Math.max(0, Math.min(1, ((px - ax) * dx + (pz - az) * dz) / (dx * dx + dz * dz || 1)));
      const qx = ax + dx * t, qz = az + dz * t, d = (px - qx) ** 2 + (pz - qz) ** 2;
      if (d < best) { best = d; out[0] = qx; out[1] = qz; }
    }
    return Math.sqrt(best);
  }
  // distanza dal contorno delle mura con segno (+ fuori, - dentro)
  function distanzaMura(px, pz) {
    const m = dati.mura, n = m.length;
    let best = Infinity, dentro = false;
    for (let i = 0, j = n - 1; i < n; j = i++) {
      const [ax, az] = m[j], [bx, bz] = m[i];
      if ((bz > pz) !== (az > pz) && px < (ax - bx) * (pz - bz) / (az - bz) + bx) dentro = !dentro;
      const dx = bx - ax, dz = bz - az, t = Math.max(0, Math.min(1, ((px - ax) * dx + (pz - az) * dz) / (dx * dx + dz * dz || 1)));
      best = Math.min(best, Math.hypot(px - ax - dx * t, pz - az - dz * t));
    }
    return dentro ? -best : best;
  }

  // --- voci con posizione ---------------------------------------------------------------------------
  function nuovaVoce(chiave, tipo, b) {
    const T = TIPI[tipo], g = ctx.createGain(), p = ctx.createPanner();
    Object.assign(p, { panningModel: 'equalpower', distanceModel: 'inverse', refDistance: T.ref,
      rolloffFactor: T.rolloff, maxDistance: 10000 });
    g.gain.value = 0; g.connect(p); p.connect(master);
    const v = { chiave, tipo, g, p, src: null, pausaFino: 0, fase: null };
    if (!T.colpi) {
      const s = ctx.createBufferSource();
      s.buffer = b.buf; s.loop = true; s.loopStart = b.inizio; s.loopEnd = b.fine;
      s.connect(g); s.start(0, b.inizio + Math.random() * (b.fine - b.inizio));   // partenza a caso: niente fasi uguali
      v.src = s;
    }
    return v;
  }
  function chiudiVoce(v) {
    const t = ctx.currentTime;
    v.g.gain.cancelScheduledValues(t); v.g.gain.setTargetAtTime(0, t, DISSOLVI / 3);
    if (v.src) v.src.stop(t + DISSOLVI * 2);
    setTimeout(() => { v.g.disconnect(); v.p.disconnect(); }, DISSOLVI * 2000 + 100);
  }
  const _q = [0, 0];
  function scegliVoci(px, py, pz) {
    const cand = [];
    for (const [i, s] of dati.sorgenti.entries()) {
      const T = TIPI[s.tipo]; if (!T) continue;
      const d = Math.max(0, Math.hypot(s.p[0] - px, s.p[1] - py, s.p[2] - pz) - s.r);
      if (d > T.raggio) continue;
      cand.push({ chiave: 's' + i, tipo: s.tipo, d, pos: s.p, r: s.r });
    }
    if (fossato) {
      const d = puntoFossato(px, pz, _q), dv = Math.hypot(d, py - fossato.y);
      if (dv <= TIPI.fossato.raggio) cand.push({ chiave: 'fossato', tipo: 'fossato', d: dv, pos: [_q[0], fossato.y, _q[1]], r: 0 });
    }
    const ora = ctx.currentTime;
    for (const c of cand) {
      const T = TIPI[c.tipo];
      c.udibile = T.vol * (T.sfuma ? Math.max(0, Math.min(1, (T.raggio - c.d) / T.sfuma)) : 1) * T.ref / (T.ref + T.rolloff * (Math.max(c.d, T.ref) - T.ref)) * (voci.has(c.chiave) ? 1.5 : 1);
      serve.set(T.file, ora);
    }
    cand.sort((a, b) => b.udibile - a.udibile);
    const scelte = new Map(), perTipo = {};
    for (const c of cand) {
      if (scelte.size >= maxVoci) break;
      const T = TIPI[c.tipo];
      if ((perTipo[c.tipo] || 0) >= (T.max || 1e9)) continue;
      const b = pronto(T.file);
      if (!b) { carica(T.file); continue; }
      perTipo[c.tipo] = (perTipo[c.tipo] || 0) + 1;
      scelte.set(c.chiave, c);
    }
    for (const [k, v] of voci) if (!scelte.has(k)) { chiudiVoce(v); voci.delete(k); }
    for (const [k, c] of scelte) {
      let v = voci.get(k);
      if (!v) { v = nuovaVoce(k, c.tipo, pronto(TIPI[c.tipo].file)); voci.set(k, v); }
      // sorgenti estese (teli della piazza, canneti): il suono viene dal punto dell'area piu' vicino a chi ascolta
      const T = TIPI[c.tipo];
      let [x, y, z] = c.pos;
      if (c.r > 0) {
        const dx = px - x, dz = pz - z, d = Math.hypot(dx, dz);
        if (d > 1e-3) { const k2 = Math.min(c.r * 0.8, d) / d; x += dx * k2; z += dz * k2; }
      }
      const tau = v.fase === null ? 0.001 : 0.2; v.fase = 0;
      v.p.positionX.setTargetAtTime(x, ora, tau); v.p.positionY.setTargetAtTime(y, ora, tau); v.p.positionZ.setTargetAtTime(z, ora, tau);
      v.d = c.d;
      const bordo = T.sfuma ? Math.max(0, Math.min(1, (T.raggio - c.d) / T.sfuma)) : 1;   // niente taglio netto al raggio
      if (v.volVoluto !== T.vol * bordo) { v.volVoluto = T.vol * bordo; v.g.gain.setTargetAtTime(v.volVoluto, ora, DISSOLVI / 3); }
    }
  }
  // insegna: un cigolio quando il pendolo inverte il moto (fase come nello shader di citta.js)
  let segnoInsegna = 0, nCigolii = 0, nInversioni = 0;   // contatori per window.__suoni()
  function cigolii() {
    const v = [...voci.values()].find((x) => x.tipo === 'insegna'); if (!v) return;
    const N = VENTO.insegna, t = uniformiVento.uTempo.value - N.ritardo;
    const s = Math.sign(Math.cos(t * N.w + 0.6 * Math.sin(t * 0.37)));
    if (s !== segnoInsegna && segnoInsegna !== 0) nInversioni++;
    if (s !== segnoInsegna && segnoInsegna !== 0 && uniformiVento.uVento.value >= INSEGNA.ventoMin
        && ctx.currentTime >= v.pausaFino && Math.random() < INSEGNA.probabilita) {
      const b = pronto(TIPI.insegna.file);
      if (b) {
        const src = ctx.createBufferSource(); src.buffer = b.buf;
        src.playbackRate.value = 0.94 + Math.random() * 0.12;
        src.connect(v.g); src.start(0, b.inizio, b.fine - b.inizio); nCigolii++;
        v.pausaFino = ctx.currentTime + Math.max(INSEGNA.pausaMin, (b.fine - b.inizio) / src.playbackRate.value);
      }
    }
    segnoInsegna = s;
  }

  // --- sottofondi -----------------------------------------------------------------------------------
  function preparaSottofondi() {
    if (sotto.pronti) return;
    const bv = pronto(SOTTOFONDI.vento.file), bc = pronto(SOTTOFONDI.campagna.file), bp = pronto(SOTTOFONDI.piazza.file);
    if (!bv) return;
    const giro = (b, offset) => {
      const s = ctx.createBufferSource(); s.buffer = b.buf; s.loop = true; s.loopStart = b.inizio; s.loopEnd = b.fine;
      s.start(0, b.inizio + offset * (b.fine - b.inizio)); return s;
    };
    const gain = () => { const g = ctx.createGain(); g.gain.value = 0; return g; };
    const passaBasso = (f) => { const q = ctx.createBiquadFilter(); q.type = 'lowpass'; q.frequency.value = f; return q; };
    if (!sotto.vento) {
      const s = giro(bv, Math.random() * 0.5), f = passaBasso(SOTTOFONDI.vento.taglioDentro), g = gain();
      s.connect(f).connect(g).connect(master); sotto.vento = { s, f, g };
      const s2 = giro(bv, 0.5 + Math.random() * 0.5), f1 = passaBasso(SOTTOFONDI.mura.taglio), f2 = passaBasso(SOTTOFONDI.mura.taglio), g2 = gain();
      s2.connect(f1).connect(f2).connect(g2).connect(master); sotto.mura = { s: s2, g: g2 };
    }
    for (const [k, b] of [['campagna', bc], ['piazza', bp]]) {
      if (sotto[k] || !b) continue;
      const s = giro(b, Math.random()), pausa = gain(), g = gain();
      pausa.gain.value = 1; s.connect(pausa).connect(g).connect(master);
      sotto[k] = { s, g, pausa, prossima: 0 };
    }
    sotto.pronti = !!(sotto.vento && sotto.campagna && sotto.piazza);
  }
  const rampa = (v, da, a) => Math.max(0, Math.min(1, (v - da) / (a - da)));
  function volumiZona(px, py, pz) {
    const S = SOTTOFONDI, ora = ctx.currentTime;
    zona.mura = distanzaMura(px, pz); zona.piedi = py - altezza;
    zona.esterno = rampa(zona.mura, S.vento.fuoriDa, S.vento.fuoriA);
    zona.piazza = Math.hypot(px - dati.riferimenti.piazza[0], pz - dati.riferimenti.piazza[2]);
    const imposta = (p, v) => p.setTargetAtTime(v, ora, 0.5);
    if (sotto.vento) {
      imposta(sotto.vento.g.gain, S.vento.vol * (S.vento.dentro + (1 - S.vento.dentro) * zona.esterno));
      imposta(sotto.vento.f.frequency, S.vento.taglioDentro * (S.vento.taglioFuori / S.vento.taglioDentro) ** zona.esterno);
      const sopra = zona.piedi > S.mura.sopra && Math.abs(zona.mura) < 6 ? 1 : 0;
      imposta(sotto.mura.g.gain, S.mura.vol * Math.max(sopra, 1 - Math.abs(zona.mura) / S.mura.vicino));
    }
    if (sotto.campagna) imposta(sotto.campagna.g.gain, S.campagna.vol * rampa(zona.mura, S.campagna.fuoriDa, S.campagna.fuoriA));
    if (sotto.piazza) imposta(sotto.piazza.g.gain, S.piazza.vol * (1 - rampa(zona.piazza, S.piazza.pieno, S.piazza.nullo)));
    for (const k of ['campagna', 'piazza']) {   // pause del canto
      const u = sotto[k]; if (!u || ora < u.prossima) continue;
      const P = PAUSE_UCCELLI;
      u.pausa.gain.setTargetAtTime(P.minimo + (1 - P.minimo) * Math.random(), ora, P.tau);
      u.prossima = ora + P.ogniMin + Math.random() * (P.ogniMax - P.ogniMin);
    }
  }

  // --- memoria: i suoni con posizione lontani da tempo si liberano --------------------------------------------
  function liberaLontani() {
    const usati = new Set([...voci.values()].map((v) => TIPI[v.tipo].file));
    for (const k of ['vento', 'campagna', 'piazza']) usati.add(SOTTOFONDI[k].file);
    for (const [nome, b] of buffer) {
      if (b instanceof Promise || usati.has(nome)) continue;
      if (ctx.currentTime - (serve.get(nome) ?? -1e9) > SCARICA_DOPO) buffer.delete(nome);
    }
  }

  // --- ogni fotogramma ------------------------------------------------------------------------------
  const avanti = { x: 0, y: 0, z: 0 }, su = { x: 0, y: 1, z: 0 };
  function aggiorna(dt) {
    if (ctx.state !== 'running' || !pronti) return;
    const c = camera.position, e = camera.matrixWorld.elements;
    avanti.x = -e[8]; avanti.y = -e[9]; avanti.z = -e[10]; su.x = e[4]; su.y = e[5]; su.z = e[6];
    if (listener.positionX) {
      listener.positionX.value = c.x; listener.positionY.value = c.y; listener.positionZ.value = c.z;
      listener.forwardX.value = avanti.x; listener.forwardY.value = avanti.y; listener.forwardZ.value = avanti.z;
      listener.upX.value = su.x; listener.upY.value = su.y; listener.upZ.value = su.z;
    } else {   // Firefox: il modo vecchio
      listener.setPosition(c.x, c.y, c.z); listener.setOrientation(avanti.x, avanti.y, avanti.z, su.x, su.y, su.z);
    }
    cigolii();
    tAgg += dt; if (tAgg < AGGIORNA) return; tAgg = 0;
    preparaSottofondi();
    volumiZona(c.x, c.y, c.z);
    scegliVoci(c.x, c.y, c.z);
    tScarica += AGGIORNA; if (tScarica > 5) { tScarica = 0; liberaLontani(); }
  }

  // --- prove: window.__suoni() stato; __suoni({ muto: true|false }) -------------------------------------
  window.__suoni = (o = {}) => {
    if (o.muto !== undefined) impostaMuto(!!o.muto);
    let mem = 0;
    const caricati = {};
    for (const [n, b] of buffer) {
      if (b instanceof Promise) { caricati[n] = 'in caricamento'; continue; }
      mem += b.buf.length * b.buf.numberOfChannels * 4;
      caricati[n] = { campioni: b.buf.length, eccesso: b.eccesso, inizio: +b.inizio.toFixed(5), fine: +b.fine.toFixed(4) };
    }
    const g = (x) => (x ? +x.g.gain.value.toFixed(3) : null);
    return { stato: ctx.state, hz: ctx.sampleRate, muto, pronti, memoriaMB: +(mem / 1048576).toFixed(1), caricati,
      voci: [...voci.values()].map((v) => ({ tipo: v.tipo, chiave: v.chiave, d: +(v.d ?? 0).toFixed(1), vol: +v.g.gain.value.toFixed(3) })),
      sottofondi: { vento: g(sotto.vento), mura: g(sotto.mura), campagna: g(sotto.campagna), piazza: g(sotto.piazza),
        taglioVento: sotto.vento ? Math.round(sotto.vento.f.frequency.value) : null },
      zona: { mura: +zona.mura.toFixed(1), esterno: +zona.esterno.toFixed(2), piazza: +zona.piazza.toFixed(1), piedi: +zona.piedi.toFixed(2) },
      insegna: { inversioni: nInversioni, cigolii: nCigolii, vento: uniformiVento.uVento.value },
      sorgenti: dati ? dati.sorgenti.length : 0 };
  };
  return { aggiorna, deveSuonare };
}

function leggiMuto() {
  try { return localStorage.getItem(PREFERENZA) === '0'; } catch (e) { return false; }
}
