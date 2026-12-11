// Suoni d'ambiente del borgo (Web Audio). Caricato da main.js solo dopo l'ingresso (import dinamico), con il contesto
// audio gia' creato e avviato dentro il clic o tocco di "Entra" (i browser lo impongono). ?audio=0 = niente audio.
// - sorgenti con posizione (public/suoni/sorgenti.json, da strumenti/posizioni_suoni.py): attive solo le piu' udibili,
//   al massimo VOCI.telefono / VOCI.altri insieme; panner equalpower (HRTF costa una convoluzione per voce e serve
//   solo in cuffia); il fossato e' una linea: una voce sola, nel punto della linea piu' vicino a chi ascolta;
// - sottofondi senza posizione (vento della campagna, vento cupo delle mura, uccelli) con il volume dato dalla zona;
// - loop senza buchi: loopStart/loopEnd dalla durata esatta (public/suoni/suoni.json, da strumenti/prepara_suoni.py),
//   anche se il browser lascia il ritardo iniziale dell'AAC;
// - campane: campanile sull'ora del dispositivo (ore e quarti), campanella della Torre dei Nobili dopo l'ora;
// - muto (pulsante "Suoni" e tasto M), ricordato in localStorage; pausa quando la scheda e' nascosta (ferma il
//   contesto audio, la preferenza non cambia); le altre schede aperte del sito seguono la preferenza (evento storage).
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
const SFUMA_ZONE = 0.5;                  // s (costante di tempo): i volumi di zona cambiano in circa 1 s
// ponti del fossato (sorgenti.json, ponti): sopra un ponte o entro 'vicino' m il fossato scende di 'dB', cosi' i passi
// sul legno non ne sono coperti (ascolto dei passi, 10/12/2026)
const PONTE_FOSSATO = { dB: -5, vicino: 2 };
// stesso meccanismo per il vento cupo delle mura (misura dell'11/12/2026: sui ponti copriva il legno fra 125 e 1000 Hz,
// 6-8 dB sopra i passi; il fossato era 12 dB sotto). Sul camminamento e vicino alle mura resta pieno.
const PONTE_MURA = { dB: -8, vicino: 2 };
const PAUSE_UCCELLI = { ogniMin: 20, ogniMax: 40, minimo: 0.15, tau: 3 };   // il canto sale e scende, non e' un disco
// passi: ogni file e' riportato alla stessa loudness momentanea massima (LUFS, finestra di 400 ms, misurata da
// prepara_suoni.py in suoni.json) = VOLUME_PASSI_LUFS, prima del volume generale e del livello per superficie.
// -40 = la media di pietra e terra prima del pareggio (approvate al primo ascolto: -42,4 e -37,8). Fontana a 5 m: ~-30
const VOLUME_PASSI_LUFS = -40;
const PASSI = {
  cammino: 1.4, corsa: 2.0, acqua: 1.2,   // metri fra due passi
  sogliaCorsa: 4.8,                       // m/s (cammino 3,2, corsa 6,5): oltre si conta il passo di corsa
  tono: 0.08, volMin: 0.8,                // tono +-8%, volume fra 0,8 e 1
  aTerraTolleranza: 0.15,                 // s: staccati da terra piu' a lungo (salto, caduta) niente passi
  salto: 1.0,                             // m in un fotogramma: teletrasporto (prove, ritorno alla partenza)
  file: { pietra: 6, legno: 6, terra: 6, acqua: 6, erba: 1 },
  livello: { pietra: 0, legno: 4, terra: 0, acqua: 3, erba: 3 },    // dB per superficie, dopo il pareggio (ascolto 10/12;
                                                                     // legno +4 dalla misura sui ponti dell'11/12)
  // superfici miste: a ogni passo una delle due a caso (terra erbosa: 70% terra, 30% erba)
  misti: { terra_erbosa: [['terra', 0.7], ['erba', 0.3]] },
};
// erba: un file solo, variato di piu' (tono, passa-basso, piede sinistro e destro appena spostati)
const ERBA = { tonoMin: -0.15, tonoMax: 0.12, taglioMin: 2500, taglioMax: 6000, lato: 0.12 };
// campane (tappa 3): campana del campanile sull'ora del dispositivo: ore 1-12 rintocchi (mezzanotte e mezzogiorno 12)
// uno ogni 'ogni' s, un rintocco a :15, :30, :45; campanella della Torre dei Nobili (ruolo A): 'dopo' s dopo l'ultimo
// rintocco dell'ora, 'colpi' colpi brevi, udibile entro 'raggio' m (sfuma negli ultimi 'sfuma' m).
// Rintocchi persi (scheda nascosta, muto) si saltano; entrando nel borgo si aspetta il prossimo quarto.
// Prove: ?ora=HH:MM:SS (l'orologio segna quell'ora quando le campane sono pronte, dopo "Entra") o __suoni({ ora }).
const CAMPANE = {
  ogni: 2.8,          // s fra due rintocchi dell'ora
  tono: 0.012,        // tono di ogni rintocco a caso entro +-1,2% (circa 20 cent)
  ritardo: 0.5,       // s: un rintocco in ritardo oltre questo (scheda nascosta, muto) si salta
  anticipo: 0.15,     // s: i rintocchi si programmano con questo anticipo, col tempo preciso del contesto audio
  // attenuazione dolce: a 60 m (piazza) circa -6 dB, a 120 m (Porta Est) circa -11 dB rispetto al piede del campanile
  campana:    { file: 'campana', vol: 1.0, ref: 25, rolloff: 0.7 },
  campanella: { file: 'campanella', vol: 1.0, ref: 6, rolloff: 1, raggio: 80, sfuma: 20,
                dopo: 3, colpi: 2, fra: 0.45, durata: 1.6 },   // durata: colpo breve, poi si spegne in ~0,3 s
};
const QUARTO = 15 * 60000;   // ms
// =======================================================================

export function avviaSuoni({ ctx, base, camera, altezza, telefono, borgoIntero, giocatore, citta, passiAttivi }) {
  const cartella = base + 'suoni/';
  const master = ctx.createGain(); master.gain.value = VOLUME; master.connect(ctx.destination);
  const listener = ctx.listener;
  const maxVoci = telefono ? VOCI.telefono : VOCI.altri;
  let muto = leggiMuto(), dati = null, elenco = null, pronti = false, tAgg = 0, tScarica = 0;
  const buffer = new Map();      // nome -> { buf, inizio, fine, eccesso } | Promise
  const serve = new Map();       // nome -> ultimo istante (ctx) in cui una sorgente vicina lo voleva
  const voci = new Map();        // chiave sorgente -> voce attiva
  const sotto = {};              // sottofondi
  const zona = { mura: 0, esterno: 0, piazza: 0, piedi: 0, ponte: Infinity };
  let coda = Promise.resolve();  // un file alla volta
  // orologio delle campane: scarto (ms) fra l'orologio e quello del dispositivo; prossimo quarto; rintocchi in coda
  const orologio = { scarto: 0, finta: oraDaTesto(new URLSearchParams(location.search).get('ora')), avviato: false,
    prossimo: null, coda: [], attivi: new Set(), pCampana: null, pCampanella: null, rintocchi: 0, colpi: 0, saltati: 0 };

  // --- pulsante e tasto M ---------------------------------------------------
  const btn = document.createElement('button');
  btn.id = 'btn-suoni'; btn.title = 'Suoni sì/no (M)';
  document.getElementById('strumenti')?.prepend(btn);
  const scriviBtn = () => { btn.textContent = muto ? 'Suoni: no' : 'Suoni: sì'; };
  scriviBtn();
  // La preferenza salvata cambia SOLO con un clic vero sul pulsante o con M (senza Ctrl/Alt/Cmd) fuori dai campi
  // di testo. Difetto dell'11/12/2026: dopo il clic il pulsante teneva il fuoco e Spazio o Invio lo "ripremevano"
  // (clic con detail 0); anche Ctrl+M cambiava il muto. Ora il pulsante non prende il fuoco col mouse e i clic
  // generati da tastiera o da script si ignorano.
  btn.addEventListener('mousedown', (e) => e.preventDefault());   // il fuoco resta dov'era (niente Spazio/Invio)
  btn.addEventListener('click', (e) => {
    btn.blur();
    if (!e.isTrusted || e.detail === 0) return;   // clic da tastiera (Spazio/Invio sul pulsante) o da script
    impostaMuto(!muto, true);
  });
  addEventListener('keydown', (e) => {
    if (e.code !== 'KeyM' || e.repeat || !e.isTrusted || e.isComposing || e.ctrlKey || e.altKey || e.metaKey) return;
    const t = e.target;
    if (t?.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t?.tagName || '')) return;
    impostaMuto(!muto, true);
  });
  // un'altra scheda del sito ha cambiato la preferenza: questa si adegua senza riscriverla
  addEventListener('storage', (e) => {
    if (e.key === PREFERENZA || e.key === null) impostaMuto(leggiMuto(), false);
  });
  // salva = false: cambia solo lo stato di questa visita (altra scheda, prove con __suoni)
  function impostaMuto(m, salva) {
    muto = m; scriviBtn();
    if (salva) try { localStorage.setItem(PREFERENZA, m ? '0' : '1'); } catch (e) { /* archivio non disponibile: vale per la visita */ }
    applicaStato();
    if (!m) avviaCaricamento();
  }
  // --- pausa: muto, scheda nascosta (anche telefono bloccato), contesto interrotto (Safari: chiamate) ---------
  const deveSuonare = () => !muto && document.visibilityState === 'visible';
  function applicaStato() {
    if (deveSuonare()) { if (ctx.state !== 'running') ctx.resume().catch(() => {}); }
    else {
      fermaCampane();   // al ritorno nessuna coda di campana riprende: i rintocchi persi si saltano
      if (ctx.state === 'running') ctx.suspend().catch(() => {});
    }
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
      for (const [sup, n] of Object.entries(PASSI.file)) for (let i = 1; i <= n; i++) carica(`passi_${sup}_${i}`);
      carica(CAMPANE.campana.file); carica(CAMPANE.campanella.file);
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
    const r = { buf, inizio: inizio / sr, fine: (inizio + Math.min(voluti, buf.length - inizio)) / sr, eccesso };
    if (nome.startsWith('passi_')) r.norma = 10 ** ((VOLUME_PASSI_LUFS - (e.lufs ?? VOLUME_PASSI_LUFS)) / 20);
    return r;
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
      const ponte = c.tipo === 'fossato' && zona.ponte <= PONTE_FOSSATO.vicino ? 10 ** (PONTE_FOSSATO.dB / 20) : 1;
      const vol = T.vol * bordo * ponte;
      if (v.volVoluto !== vol) {   // all'entrata la dissolvenza della voce, poi i cambi di zona
        v.g.gain.setTargetAtTime(vol, ora, v.volVoluto === undefined ? DISSOLVI / 3 : SFUMA_ZONE); v.volVoluto = vol;
      }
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
    const imposta = (p, v) => p.setTargetAtTime(v, ora, SFUMA_ZONE);
    zona.ponte = Infinity;   // distanza dal ponte piu' vicino (0 = sopra)
    for (const { a, b, mezza } of dati.ponti || []) {
      // distanza dal rettangolo del tavolato: lungo l'asse oltre i capi, di traverso oltre la mezza larghezza
      const L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, ux = (b[0] - a[0]) / L, uz = (b[1] - a[1]) / L;
      const lungo = (px - a[0]) * ux + (pz - a[1]) * uz, traverso = Math.abs(-(px - a[0]) * uz + (pz - a[1]) * ux);
      const fuori = Math.max(0, -lungo, lungo - L), fianco = Math.max(0, traverso - mezza);
      zona.ponte = Math.min(zona.ponte, Math.hypot(fuori, fianco));
    }
    if (sotto.vento) {
      imposta(sotto.vento.g.gain, S.vento.vol * (S.vento.dentro + (1 - S.vento.dentro) * zona.esterno));
      imposta(sotto.vento.f.frequency, S.vento.taglioDentro * (S.vento.taglioFuori / S.vento.taglioDentro) ** zona.esterno);
      const sopra = zona.piedi > S.mura.sopra && Math.abs(zona.mura) < 6 ? 1 : 0;
      const ponteMura = zona.ponte <= PONTE_MURA.vicino ? 10 ** (PONTE_MURA.dB / 20) : 1;
      imposta(sotto.mura.g.gain, S.mura.vol * Math.max(sopra, (1 - Math.abs(zona.mura) / S.mura.vicino) * ponteMura));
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

  // --- passi: contati sulla strada fatta davvero (contro un muro non si avanza), solo a terra e giocando -----
  const passi = { ux: 0, uz: 0, primo: true, strada: 0, vel: 0, staccato: 0, ultimo: {}, n: 0, lato: 1, sup: null, conta: {} };
  const _piedi = { x: 0, y: 0, z: 0 };
  function contaPassi(dt) {
    if (!giocatore || !citta) return;
    const p = giocatore.pos, dx = p.x - passi.ux, dz = p.z - passi.uz, d = Math.hypot(dx, dz);
    passi.ux = p.x; passi.uz = p.z;
    if (passi.primo || !passiAttivi() || d > PASSI.salto || dt <= 0) { passi.primo = false; passi.strada = 0; passi.vel = 0; return; }
    passi.staccato = giocatore.aTerra ? 0 : passi.staccato + dt;
    const fermoPrima = passi.vel < 0.3;
    passi.vel += (d / dt - passi.vel) * Math.min(1, dt * 8);
    if (passi.staccato > PASSI.aTerraTolleranza || d < 1e-4) return;
    _piedi.x = p.x; _piedi.y = p.y - altezza; _piedi.z = p.z;
    const inAcqua = _piedi.y < dati.fossato.quota - 0.02;
    const lungo = inAcqua ? PASSI.acqua : passi.vel > PASSI.sogliaCorsa ? PASSI.corsa : PASSI.cammino;
    if (fermoPrima && passi.strada === 0) passi.strada = lungo * 0.6;   // partendo da fermi il primo passo arriva presto
    passi.strada += d;
    if (passi.strada < lungo) return;
    passi.strada = 0;
    const s = citta.superficieSotto(_piedi);
    passi.sup = s;
    if (s?.superficie) suonaPasso(s.superficie);
  }
  function suonaPasso(sup) {
    const misto = PASSI.misti[sup];
    if (misto) { let x = Math.random(); sup = misto.find(([, p]) => (x -= p) < 0)?.[0] ?? misto[misto.length - 1][0]; }
    const n = PASSI.file[sup]; if (!n) return;
    let i = 1 + Math.floor(Math.random() * n);
    if (n > 1 && i === passi.ultimo[sup]) i = 1 + (i % n);   // mai lo stesso file due volte di fila
    passi.ultimo[sup] = i;
    const b = pronto(`passi_${sup}_${i}`); if (!b) return;
    const t = ctx.currentTime, src = ctx.createBufferSource(), g = ctx.createGain();
    src.buffer = b.buf;
    g.gain.value = b.norma * 10 ** (PASSI.livello[sup] / 20) * (PASSI.volMin + (1 - PASSI.volMin) * Math.random());
    let ultimo = g;
    src.connect(g);
    if (sup === 'erba') {
      src.playbackRate.value = 1 + ERBA.tonoMin + Math.random() * (ERBA.tonoMax - ERBA.tonoMin);
      const f = ctx.createBiquadFilter(); f.type = 'lowpass';
      f.frequency.value = ERBA.taglioMin + Math.random() * (ERBA.taglioMax - ERBA.taglioMin);
      passi.lato = -passi.lato;
      const pan = ctx.createStereoPanner(); pan.pan.value = passi.lato * ERBA.lato;
      g.connect(f).connect(pan); ultimo = pan;
    } else src.playbackRate.value = 1 - PASSI.tono + Math.random() * 2 * PASSI.tono;
    ultimo.connect(master);
    src.start(t, b.inizio, b.fine - b.inizio);
    src.onended = () => { src.disconnect(); g.disconnect(); if (ultimo !== g) ultimo.disconnect(); };
    passi.n++; passi.conta[sup] = (passi.conta[sup] || 0) + 1;
  }

  // --- memoria: i suoni con posizione lontani da tempo si liberano --------------------------------------------
  function liberaLontani() {
    const usati = new Set([...voci.values()].map((v) => TIPI[v.tipo].file));
    for (const k of ['vento', 'campagna', 'piazza']) usati.add(SOTTOFONDI[k].file);
    usati.add(CAMPANE.campana.file); usati.add(CAMPANE.campanella.file);   // servono a ogni quarto d'ora
    for (const [nome, b] of buffer) {
      if (b instanceof Promise || usati.has(nome) || nome.startsWith('passi_')) continue;
      if (ctx.currentTime - (serve.get(nome) ?? -1e9) > SCARICA_DOPO) buffer.delete(nome);
    }
  }

  // --- campane --------------------------------------------------------------------------------------
  const adesso = () => Date.now() + orologio.scarto;          // ms dell'orologio delle campane
  function impostaOra(msGiorno) {                              // l'orologio segna da ora quell'ora del giorno
    const d = new Date();
    const reale = ((d.getHours() * 60 + d.getMinutes()) * 60 + d.getSeconds()) * 1000 + d.getMilliseconds();
    orologio.scarto = msGiorno - reale;
    orologio.prossimo = null; orologio.coda.length = 0; fermaCampane();
  }
  function quartoDopo(t) {   // il primo quarto d'ora (ora locale) dopo t
    const d = new Date(t); d.setSeconds(0, 0); d.setMinutes(Math.floor(d.getMinutes() / 15) * 15 + 15);
    return d.getTime();
  }
  function preparaCampane() {
    const panner = (T, p) => {
      const n = ctx.createPanner();
      Object.assign(n, { panningModel: 'equalpower', distanceModel: 'inverse', refDistance: T.ref,
        rolloffFactor: T.rolloff, maxDistance: 10000 });
      n.positionX.value = p[0]; n.positionY.value = p[1]; n.positionZ.value = p[2];
      n.connect(master); return n;
    };
    orologio.pCampana = panner(CAMPANE.campana, dati.riferimenti.campanile);
    orologio.pCampanella = panner(CAMPANE.campanella, dati.riferimenti.torre_nobili);
  }
  function accoda(b) {   // b = istante del quarto (ms dell'orologio)
    const d = new Date(b);
    if (d.getMinutes() !== 0) { orologio.coda.push({ t: b, tipo: 'campana' }); return; }
    const n = d.getHours() % 12 || 12, L = CAMPANE.campanella;
    for (let i = 0; i < n; i++) orologio.coda.push({ t: b + i * CAMPANE.ogni * 1000, tipo: 'campana' });
    const u = b + ((n - 1) * CAMPANE.ogni + L.dopo) * 1000;
    for (let i = 0; i < L.colpi; i++) orologio.coda.push({ t: u + i * L.fra * 1000, tipo: 'campanella' });
  }
  function suonaCampana(e, quando) {
    const T = CAMPANE[e.tipo], b = pronto(T.file); if (!b) return;
    let vol = T.vol;
    if (T.raggio) {   // campanella: solo entro il raggio
      const c = camera.position, p = dati.riferimenti.torre_nobili;
      vol *= Math.max(0, Math.min(1, (T.raggio - Math.hypot(c.x - p[0], c.y - p[1], c.z - p[2])) / T.sfuma));
      if (vol <= 0) return;
    }
    const src = ctx.createBufferSource(), g = ctx.createGain();
    src.buffer = b.buf; src.playbackRate.value = 1 + (Math.random() * 2 - 1) * CAMPANE.tono;
    g.gain.value = vol;
    if (T.durata) g.gain.setTargetAtTime(0, quando + T.durata, 0.1);
    src.connect(g); g.connect(e.tipo === 'campana' ? orologio.pCampana : orologio.pCampanella);
    src.start(quando, b.inizio, b.fine - b.inizio);
    orologio.attivi.add(src);
    src.onended = () => { orologio.attivi.delete(src); src.disconnect(); g.disconnect(); };
    if (e.tipo === 'campana') orologio.rintocchi++; else orologio.colpi++;
  }
  function fermaCampane() {
    for (const s of orologio.attivi) { try { s.stop(); } catch (e) { /* gia' fermo */ } }
    orologio.attivi.clear(); orologio.saltati += orologio.coda.length; orologio.coda.length = 0;
  }
  function campane() {   // ogni fotogramma, solo col contesto audio acceso
    if (!pronto(CAMPANE.campana.file) || !pronto(CAMPANE.campanella.file)) return;
    if (!orologio.avviato) {
      orologio.avviato = true; preparaCampane();
      if (orologio.finta !== null) impostaOra(orologio.finta);
    }
    const ora = adesso();
    if (orologio.prossimo === null) orologio.prossimo = quartoDopo(ora);   // all'ingresso: niente fuori orario
    while (ora >= orologio.prossimo) {
      if (ora - orologio.prossimo <= CAMPANE.ritardo * 1000) accoda(orologio.prossimo); else orologio.saltati++;
      orologio.prossimo = quartoDopo(orologio.prossimo);
    }
    const c = orologio.coda;
    for (let i = 0; i < c.length;) {
      const e = c[i], tra = (e.t - ora) / 1000;
      if (tra > CAMPANE.anticipo) { i++; continue; }
      c.splice(i, 1);
      if (tra < -CAMPANE.ritardo) { orologio.saltati++; continue; }
      suonaCampana(e, ctx.currentTime + Math.max(0, tra));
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
    contaPassi(dt);
    campane();
    tAgg += dt; if (tAgg < AGGIORNA) return; tAgg = 0;
    preparaSottofondi();
    volumiZona(c.x, c.y, c.z);
    scegliVoci(c.x, c.y, c.z);
    tScarica += AGGIORNA; if (tScarica > 5) { tScarica = 0; liberaLontani(); }
  }

  // --- prove: window.__suoni() stato; __suoni({ muto: true|false }) solo per questa visita (non salvato) --------
  window.__suoni = (o = {}) => {
    if (o.muto !== undefined) impostaMuto(!!o.muto, false);
    if (o.ora !== undefined) {   // __suoni({ ora: 'HH:MM:SS' }): l'orologio delle campane segna da subito quell'ora
      const ms = oraDaTesto(o.ora);
      if (ms !== null) { orologio.finta = null; impostaOra(ms); }
    }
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
      zona: { mura: +zona.mura.toFixed(1), esterno: +zona.esterno.toFixed(2), piazza: +zona.piazza.toFixed(1), piedi: +zona.piedi.toFixed(2),
        ponte: Number.isFinite(zona.ponte) ? +zona.ponte.toFixed(1) : null },
      insegna: { inversioni: nInversioni, cigolii: nCigolii, vento: uniformiVento.uVento.value },
      passi: { superficie: sottoOra(), ultimoPasso: passi.sup, n: passi.n, perSuperficie: { ...passi.conta },
        velocita: +passi.vel.toFixed(2), strada: +passi.strada.toFixed(2),
        blender: giocatore ? [+giocatore.pos.x.toFixed(2), +(-giocatore.pos.z).toFixed(2), +(giocatore.pos.y - altezza).toFixed(2)] : null },
      campane: { pronte: orologio.avviato, ora: testoOra(adesso()), prossimo: orologio.prossimo && testoOra(orologio.prossimo),
        inCoda: orologio.coda.length, suonano: orologio.attivi.size, rintocchi: orologio.rintocchi, colpiCampanella: orologio.colpi,
        saltati: orologio.saltati },
      sorgenti: dati ? dati.sorgenti.length : 0 };
  };
  function sottoOra() {   // superficie sotto il giocatore adesso (per __suoni)
    if (!giocatore || !citta) return null;
    const p = giocatore.pos;
    return citta.superficieSotto({ x: p.x, y: p.y - altezza, z: p.z });
  }
  return { aggiorna, deveSuonare };
}


// 'HH:MM' o 'HH:MM:SS' -> ms dall'inizio del giorno (null se non valida)
function oraDaTesto(s) {
  const m = /^(\d{1,2}):(\d{2})(?::(\d{2}))?$/.exec(String(s ?? '').trim());
  if (!m || +m[1] > 23 || +m[2] > 59 || +(m[3] || 0) > 59) return null;
  return ((+m[1] * 60 + +m[2]) * 60 + +(m[3] || 0)) * 1000;
}
const testoOra = (t) => new Date(t).toTimeString().slice(0, 8);

function leggiMuto() {
  try { return localStorage.getItem(PREFERENZA) === '0'; } catch (e) { return false; }
}
