// Il borgo nel browser (Fase 2, passo 2): citta' intera caricata a zone, prima persona.
// Coordinate: il glTF di Blender ha Y in alto, quindi (x, y, z) Blender -> (x, z, -y) qui.
import * as THREE from 'three';
import { HDRLoader } from 'three/examples/jsm/loaders/HDRLoader.js';
import { SunLight } from 'three/examples/jsm/lights/SunLight.js';
import { OmbraSole, sfumaBordoOmbre } from './ombre.js';
import { nebbiaRadiale, grigliaCielo, nebbiaDelCielo } from './nebbia.js';
import { Citta, uniformiAO, opzioniTexture, opzioniCaricamento, pausa, uniformiVento, VENTO, areeCalpestabili } from './citta.js';
import { Campagna } from './campagna.js';
import { uniformiAcqua, creaSchizzi } from './fontana.js';
import { Giocatore } from './giocatore.js';
import { creaComposer } from './post.js';
import { Segnalazioni } from './segnalazioni.js';

// ============================== PARAMETRI ==============================
const BASE = import.meta.env.BASE_URL;                 // './' su GitHub Pages / Netlify
// Poly Haven, kloofendal_48d_partly_cloudy_puresky (CC0): 1k sul telefono e nel preset basso, 2k negli altri
const CIELO = (lato) => BASE + `cielo/kloofendal_48d_partly_cloudy_puresky_${lato}.hdr`;
const SOLE_AZIMUT = -15, SOLE_ALTEZZA = 40;          // come in genera_quartiere.py (0 = est, 90 = nord)
const ALTEZZA_OCCHI = 1.7;
const PARTENZA = [127, 15.6];                         // sul ponte fuori dalla Porta Est (Blender x, y)
// luce e cielo (scelti il 27/12/2026): sole caldo-neutro, ombre fredde e leggibili, cielo sereno con nubi sparse.
// coloreSole; rimbalzoCielo e rimbalzoTerra = i due colori della luce emisferica (il primo raffredda le ombre);
// minima = luce minima in ombra (citta.js); nebbia = colore della nebbia dei preset da PC; gradazione = uniformi di post.js
const LUCE = { sole: 5.3, cielo: 0.65, rimbalzo: 0.85, esposizione: 1.15,
  coloreSole: 0xfff3e2, rimbalzoCielo: 0xa9c8f7, rimbalzoTerra: 0x969284, minima: 0.1, nebbia: 0xc3d6ea,
  gradazione: { uCaldo: 0.02, uContrasto: 1.25, uSaturazione: 1.18, uVignetta: 0.08, uNeri: 0.01 } };
// l'HDRI si satura appena caricato: sfondo, luce ambiente, riflessi e nebbia del telefono restano cosi' d'accordo
const SATURAZIONE_CIELO = 1.25;
const PRESET = {                                      // ?q=telefono | basso | medio | alto
  // alberi = distanza (m) entro cui gli alberi sono modelli veri (oltre: cartelli, campagna.js); ?alberi=0 solo cartelli
  // ombra = lato in pixel di OGNUNA delle due cascate del sole (vedi OMBRE)
  // telefono (scelto da solo sugli schermi touch), obiettivo 30 fps su un telefono Android di fascia media:
  //   cascate 1 + vicinoOmbre = ombre del sole solo entro 30 m (una mappa sola, 2048 px), oltre luce piena;
  //   quadratoOmbre = la mappa copre un quadrato fisso di quel lato (m) attorno a cio' che si guarda (ombre.js);
  //   passataUnica = tone mapping e gradazione in una sola passata (post.js);
  //   pixelMin = risoluzione automatica: sotto 30 fps scende a gradini fino a 0,75 pixel per punto, poi risale;
  //   attesa = si entra solo a borgo intero, con shader, texture e geometria gia' sulla GPU (niente blocchi dopo);
  //   nebbia = variante predefinita della nebbia (NEBBIE; per le prove ?nebbia=1|2|3): la citta' e' a riquadri di
  //   'riquadro' m (citta.js, chiaveRiquadro) e quelli oltre la distanza di vista non si disegnano; nebbia col colore
  //   del cielo che sta dietro (nebbia.js). Predefinite scelte il 04/12/2026: nebbia 3, riquadri da 100 m (meno draw
  //   call; la prova sul telefono e' rimandata). Prove: ?nebbia=n, ?riquadro=m (50 o 100), ?vista=m
  telefono: { pixel: 1.0, pixelMin: 0.75, ombra: 2048, cascate: 1, vicinoOmbre: 30, quadratoOmbre: 50, msaa: 0, n8ao: false,
    tex512: true, alberi: 15, passataUnica: true, attesa: true, nebbia: 3, riquadro: 100 },
  basso: { pixel: 1.0, ombra: 1024, msaa: 0, n8ao: false, tex512: true, alberi: 15 },
  medio: { pixel: 1.25, ombra: 2048, msaa: 4, n8ao: false, tex512: false, alberi: 30 },
  alto:  { pixel: 2.0, ombra: 3072, msaa: 4, n8ao: true, tex512: false, alberi: 45 },
};
// ombre del sole (src/ombre.js): cascata vicina fino a 'vicino' m di profondita' di vista, cascata lontana = quadrato
// di 'lontano' m spostato 'avanti' m verso lo sguardo; raggio = morbidezza del bordo in texel (filtro PCF);
// bias in profondita' e lungo la normale contro le striature sulle superfici in luce (tele comprese)
const OMBRE = { vicino: 10, lontano: 100, avanti: 20, raggio: 2.5, bias: -0.0002, normalBias: 0.02 };
// varianti della nebbia del preset telefono: da = dove comincia (m); vista = dove e' piena, che e' anche la distanza di
// vista (oltre, i riquadri non si disegnano); esponente = forma della curva (1 = quella di three; piu' di 1 = resta
// trasparente piu' a lungo e si chiude solo verso la fine, cosi' a 'vista' m e' comunque piena)
const NEBBIE = {
  1: { da: 40, vista: 100, esponente: 1 },     // vicina e fitta
  2: { da: 70, vista: 150, esponente: 1 },     // piu' lontana
  3: { da: 70, vista: 150, esponente: 2.5 },   // stessa distanza della 2, piu' leggera e trasparente
};
// vento: tutti i parametri (direzione, VENTO.forza che scala tutte le ampiezze, riduzioni) stanno in citta.js
// =======================================================================

const parametri = new URLSearchParams(location.search);
const BENCH = parametri.has('bench');
const TOUCH = matchMedia('(pointer: coarse)').matches;
const Q = PRESET[parametri.get('q')] ? parametri.get('q') : (TOUCH ? 'telefono' : 'medio');
const qualita = PRESET[Q];
const LEGGERO = Q === 'basso' || Q === 'telefono';     // vento ridotto se gli fps calano, niente schizzi della fontana
// suoni d'ambiente (src/suoni.js, caricato solo dopo l'ingresso); ?audio=0 = niente audio, per le prove.
// Sul telefono il contesto audio lavora a 32 kHz: i suoni decodificati occupano 2/3 della memoria e l'AAC a 64 kbps
// non porta comunque frequenze oltre i ~16 kHz
const AUDIO = parametri.get('audio') !== '0';
const AUDIO_HZ_TELEFONO = 32000;
// persone in piazza (src/modelli_pronti.js): accese nei preset da PC, mai nel preset telefono; ?persone=0 le spegne.
// Si caricano dopo la citta' (caricaGente); ?persone=1 e' il borgo normale. ?modelli=... = prove, caricate prima di entrare
const MODELLI = parametri.has('modelli') && Q !== 'telefono';
const PERSONE = MODELLI && parametri.get('persone') !== '0';
const GENTE = !PERSONE && parametri.get('persone') !== '0' && Q !== 'telefono';
opzioniCaricamento.cedi = !!qualita.attesa;            // caricamento a pezzi, collisioni e meshopt nei worker
// distanza di vista (solo preset con 'vista', che ha anche 'attesa': nessun materiale si compila prima che il cielo
// sia caricato e la nebbia col suo colore pronta, vedi avviaTutto). Le modifiche agli shader (nebbia.js, bordo delle
// ombre in ombre.js) valgono per tutti i materiali: solo in questo preset
const VARIANTE_NEBBIA = qualita.nebbia ? (NEBBIE[parametri.get('nebbia')] ? Number(parametri.get('nebbia')) : qualita.nebbia) : 0;
const VISTA = VARIANTE_NEBBIA ? (() => {
  const n = NEBBIE[VARIANTE_NEBBIA], distanza = Number(parametri.get('vista')) || n.vista;
  return { variante: VARIANTE_NEBBIA, distanza, nebbiaDa: n.da * distanza / n.vista, esponente: n.esponente,
    riquadro: Number(parametri.get('riquadro')) || qualita.riquadro };
})() : null;
if (VISTA) nebbiaRadiale();
if (qualita.quadratoOmbre) sfumaBordoOmbre();
uniformiAO.minima.value = LUCE.minima;
const NEBBIA = LUCE.nebbia;
const daBlender = (x, y, z = 0) => new THREE.Vector3(x, z, -y);

// --- renderer, scena, camera, luce --------------------------------------
const renderer = new THREE.WebGLRenderer({ antialias: false, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(devicePixelRatio, qualita.pixel));
renderer.setSize(innerWidth, innerHeight);
renderer.toneMapping = THREE.AgXToneMapping; renderer.toneMappingExposure = LUCE.esposizione;
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap;
renderer.info.autoReset = false;   // con la post-produzione: statistiche dell'intero fotogramma
document.body.appendChild(renderer.domElement);

const scena = new THREE.Scene();
scena.fog = VISTA ? new THREE.Fog(NEBBIA, VISTA.nebbiaDa, VISTA.distanza) : new THREE.FogExp2(NEBBIA, 0.0018);
const camera = new THREE.PerspectiveCamera(70, innerWidth / innerHeight, 0.1, 2500);
const az = THREE.MathUtils.degToRad(SOLE_AZIMUT), al = THREE.MathUtils.degToRad(SOLE_ALTEZZA);
const dirSole = daBlender(Math.cos(al) * Math.cos(az), Math.cos(al) * Math.sin(az), Math.sin(al)).normalize();
// SunLight: luce direzionale (dalla sua posizione verso l'origine) con ombre a cascate, vedi OmbraSole
const sole = new SunLight(LUCE.coloreSole, LUCE.sole);
sole.position.copy(dirSole).multiplyScalar(100);
sole.castShadow = true; sole.shadow.dispose();
sole.shadow = new OmbraSole({ ...OMBRE, vicino: qualita.vicinoOmbre ?? OMBRE.vicino, cascate: qualita.cascate ?? 2,
  quadrato: qualita.quadratoOmbre ?? 0 });
sole.shadow.mapSize.set(qualita.ombra, qualita.ombra);
Object.assign(sole.shadow, { radius: OMBRE.raggio, bias: OMBRE.bias, normalBias: OMBRE.normalBias });
scena.add(sole);
const rimbalzo = new THREE.HemisphereLight(LUCE.rimbalzoCielo, LUCE.rimbalzoTerra, LUCE.rimbalzo);   // cielo azzurro, terra grigio-calda
scena.add(rimbalzo);
const { composer, gradazione } = creaComposer(renderer, scena, camera, qualita);
for (const [k, v] of Object.entries(LUCE.gradazione)) gradazione.uniforms[k].value = v;
// piano color prato sotto il terreno: chiude le fessure fra fossato e campagna (vertici aggiunti per l'AO)
const fondo = new THREE.Mesh(new THREE.PlaneGeometry(5000, 5000).rotateX(-Math.PI / 2),
  new THREE.MeshStandardMaterial({ color: 0x586f35, roughness: 1 }));
fondo.position.y = -1.6; fondo.receiveShadow = true; scena.add(fondo);   // sotto il fondo del fossato (-1,4 m)

// --- vento ---------------------------------------------------------------
const azVento = THREE.MathUtils.degToRad(VENTO.azimut);
uniformiVento.uVentoDir.value.set(Math.cos(azVento), -Math.sin(azVento));   // Blender (x, y) -> three (x, -z)
const riduciMovimento = matchMedia('(prefers-reduced-motion: reduce)');
let fpsBassi = false, fpsForzati = null, finestreLente = 0, finestreSvelte = 0, controllaDa = Infinity;   // durante il caricamento gli fps non contano
let schizzi = null;   // particelle della fontana (preset medio e alto)
function aggiornaVento(dt) {
  let forza = VENTO.forza, foglie = 1, acqua = 1;
  if (riduciMovimento.matches) { forza *= VENTO.ridotto; foglie = 0; acqua = VENTO.ridotto; }
  else if (fpsBassi) {
    acqua = VENTO.bassoLento;                                          // fontana: in ogni preset
    if (LEGGERO) { forza *= VENTO.bassoLento; foglie = 0; }            // vento: solo nei preset basso e telefono
  }
  const u = uniformiVento, k = Math.min(1, dt * 0.8);                  // passaggio graduale, niente scatti
  u.uVento.value += (forza - u.uVento.value) * k;
  u.uFoglie.value += (foglie - u.uFoglie.value) * k;
  if (u.uFoglie.value < 0.01 && foglie === 0) u.uFoglie.value = 0;      // 0 = calcolo delle foglie saltato
  uniformiAcqua.uAcqua.value += (acqua - uniformiAcqua.uAcqua.value) * k;
  if (schizzi) schizzi.material.uniforms.uScala.value = renderer.domElement.height / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)));
}
// fps bassi: sotto VENTO.fpsLento per 2 s si riducono il vento (preset basso) e la fontana; tornano dopo 5 s sopra fpsRipresa
function controllaFps(fps) {
  if (fpsForzati !== null) { fpsBassi = fpsForzati; return; }   // test: stato imposto con __vento({ lento })
  if (performance.now() < controllaDa) return;
  if (fps < VENTO.fpsLento) { finestreLente++; finestreSvelte = 0; } else if (fps > VENTO.fpsRipresa) { finestreSvelte++; finestreLente = 0; }
  if (!fpsBassi && finestreLente >= 4) fpsBassi = true;
  if (fpsBassi && finestreSvelte >= 10) fpsBassi = false;
}
// risoluzione automatica (preset con pixelMin): sotto 'giu' fps per 2 s si scende di 'passo' pixel per punto, fino a
// pixelMin; sopra 'su' fps per 10 s si risale. Se dopo una salita si deve riscendere, per 60 s niente altre salite
// (niente altalena fra due gradini). Cambiare risoluzione rifa' i bersagli di disegno: per questo i gradini sono pochi.
// Il cambio si applica all'inizio del fotogramma dopo, prima di disegnare: ridimensionare la tela la svuota, e se
// succede dopo il disegno quel fotogramma arriva allo schermo vuoto (lampeggio)
const RISOLUZIONE = { giu: 30, su: 50, passo: 0.125, finestreGiu: 4, finestreSu: 20, attesaSalita: 60000 };
let pixelOra = Math.min(devicePixelRatio, qualita.pixel), risLente = 0, risSvelte = 0, ultimaSalita = -Infinity, noSalitaFino = 0;
let pixelDaApplicare = null;
function impostaPixel(p) {
  pixelOra = p; pixelDaApplicare = p;
  risLente = 0; risSvelte = 0;
}
function applicaPixel() {   // all'inizio del fotogramma (ciclo), prima di composer.render
  renderer.setPixelRatio(pixelDaApplicare); composer.setPixelRatio(pixelDaApplicare); pixelDaApplicare = null;
}
function controllaRisoluzione(fps) {
  if (!qualita.pixelMin || fpsForzati !== null || performance.now() < controllaDa) return;
  const ora = performance.now(), massimo = Math.min(devicePixelRatio, qualita.pixel);
  if (fps < RISOLUZIONE.giu) { risLente++; risSvelte = 0; } else if (fps > RISOLUZIONE.su) { risSvelte++; risLente = 0; } else { risLente = 0; risSvelte = 0; }
  if (risLente >= RISOLUZIONE.finestreGiu && pixelOra > qualita.pixelMin + 1e-6) {
    if (ora - ultimaSalita < 15000) noSalitaFino = ora + RISOLUZIONE.attesaSalita;
    impostaPixel(Math.max(qualita.pixelMin, pixelOra - RISOLUZIONE.passo));
  } else if (risSvelte >= RISOLUZIONE.finestreSu && pixelOra < massimo - 1e-6 && ora > noSalitaFino) {
    ultimaSalita = ora; impostaPixel(Math.min(massimo, pixelOra + RISOLUZIONE.passo));
  }
}

// --- interfaccia --------------------------------------------------------
const $ = (id) => document.getElementById(id);
const riempimento = $('riempimento'), stato = $('stato'), ingresso = $('ingresso'), mirino = $('mirino');
const zoneTesto = $('zone'), hud = $('hud');
if (TOUCH) $('istruzioni').textContent = 'Levetta a sinistra per camminare, trascina a destra per guardare. Segnala salva posizione e screenshot.';

// --- cielo HDRI: allineato al sole, disco del sole tolto dalla luce ambiente ---
let datiCielo = null;
function caricaCielo() {
  return new Promise((ok, ko) => new HDRLoader().load(CIELO(LEGGERO ? '1k' : '2k'), (tex) => {
    const { data, width, height } = tex.image;
    const leggi = data instanceof Uint16Array ? THREE.DataUtils.fromHalfFloat : (v) => v;
    const scrivi = data instanceof Uint16Array ? THREE.DataUtils.toHalfFloat : (v) => v;
    let max = -1, imax = 0;
    for (let i = 0; i < width * height; i++) {
      const l = leggi(data[4 * i]) * 0.2126 + leggi(data[4 * i + 1]) * 0.7152 + leggi(data[4 * i + 2]) * 0.0722;
      if (l > max) { max = l; imax = i; }
    }
    for (let i = 0; i < data.length; i++) if ((i & 3) !== 3 && leggi(data[i]) > 24) data[i] = scrivi(24);
    for (let i = 0; i < data.length; i += 4) {
      const c = [leggi(data[i]), leggi(data[i + 1]), leggi(data[i + 2])], l = c[0] * 0.2126 + c[1] * 0.7152 + c[2] * 0.0722;
      for (let k = 0; k < 3; k++) data[i + k] = scrivi(Math.max(0, l + (c[k] - l) * SATURAZIONE_CIELO));
    }
    tex.needsUpdate = true; tex.mapping = THREE.EquirectangularReflectionMapping;
    const rot = Math.atan2(dirSole.z, dirSole.x) - (((imax % width) + 0.5) / width - 0.5) * 2 * Math.PI;
    scena.background = tex; scena.environment = tex;
    scena.backgroundRotation.set(0, rot, 0); scena.environmentRotation.set(0, rot, 0);
    scena.environmentIntensity = LUCE.cielo;
    datiCielo = { data, width, height, leggi, rot };   // per il colore della nebbia (preset con 'vista')
    ok();
  }, undefined, ko));
}

// --- avvio: centro subito, il resto in background ----------------------
opzioniTexture.anisotropia = Math.min(renderer.capabilities.getMaxAnisotropy(), qualita.tex512 ? 4 : 8);
const citta = new Citta(scena, BASE + 'citta/', qualita.tex512, VISTA ? VISTA.riquadro : 0);
const campagna = new Campagna(citta, VISTA);
const NASCOSTA = VISTA && !['0', 'calcola'].includes(parametri.get('nascosta'));   // ?nascosta=0: disegna anche cio' che sta dietro le case (per confronto)
// le copie per le ombre a tessere (citta.ombre) esistono solo per le mappe delle ombre, non per la vista
const disegnaOmbre = renderer.shadowMap.render.bind(renderer.shadowMap);
let triOmbre = 0;   // triangoli disegnati nelle mappe delle ombre in questo fotogramma (HUD del preset telefono)
renderer.shadowMap.render = (...a) => {
  const t0 = renderer.info.render.triangles;
  citta.ombre.visible = true; disegnaOmbre(...a); citta.ombre.visible = false;
  triOmbre += renderer.info.render.triangles - t0;
};
const giocatore = new Giocatore(camera, renderer.domElement, ALTEZZA_OCCHI, daBlender(...PARTENZA, ALTEZZA_OCCHI));
giocatore.collisori = citta.collisori;
camera.position.copy(giocatore.pos); camera.rotation.set(0, Math.PI / 2, 0, 'YXZ');   // verso la porta
let attivo = false;

// porta il giocatore in un punto (coordinate Blender) con lo sguardo dato (yaw, pitch in gradi)
function vaiA(pos, sguardo = [0, 0]) {
  giocatore.pos.copy(daBlender(pos[0], pos[1], pos[2] ?? ALTEZZA_OCCHI)); giocatore.vel.set(0, 0, 0);
  camera.position.copy(giocatore.pos);
  camera.rotation.set(THREE.MathUtils.degToRad(sguardo[1]), THREE.MathUtils.degToRad(sguardo[0]), 0, 'YXZ');
}
// ?pos=x,y,z,yaw,pitch : si parte dal punto di una segnalazione
if (parametri.get('pos')) {
  const v = parametri.get('pos').split(',').map(Number);
  if (v.length >= 2 && v.every(Number.isFinite)) vaiA([v[0], v[1], v[2] ?? ALTEZZA_OCCHI], [v[3] ?? 0, v[4] ?? 0]);
}
const segnalazioni = new Segnalazioni({ renderer, camera, vaiA, qualita: Q,
  sbloccaPuntatore: () => giocatore.controlli.isLocked && giocatore.controlli.unlock() });

// persone delle prove (PERSONE): caricate con la zona della piazza, prima che si entri; i piedi alla quota del suolo
let persone = null;
const _raggioGiu = new THREE.Ray(new THREE.Vector3(), new THREE.Vector3(0, -1, 0));
function quotaSuolo(x, y, senza = null) {   // 'senza': ostacolo da ignorare (il cilindro di chi cammina); coordinate Blender; raggio dall'alto di 1,2 m (sotto i teli delle bancarelle)
  _raggioGiu.origin.copy(daBlender(x, y, 1.2));
  let quota = null;
  for (const geo of citta.collisori) {
    if (geo === senza) continue;
    const hit = geo.boundsTree?.raycastFirst(_raggioGiu, THREE.DoubleSide, 0, 3);
    if (hit && (quota === null || hit.point.y > quota)) quota = hit.point.y;
  }
  return quota;
}
const chiVisita = () => (window.__visitatore !== undefined ? window.__visitatore : segui || fermo ? null : giocatore.pos);   // per il garzone che cammina
// ?segui=lato|dietro|davanti : la camera accompagna il garzone finche' non si preme un tasto per camminare (prova del 30/12/2026)
let segui = ({ lato: [-100, 2.7, 1.25], dietro: [180, 3.2, 1.65], davanti: [0, 3.0, 1.35] })[(parametri.get('segui') ?? '').replace('anziano-', '')] ?? null;
const SEGUI_CHI = /^anziano-/.test(parametri.get('segui') ?? '') ? 'anziano' : 'garzone';   // ?segui=anziano-lato|anziano-dietro|anziano-davanti
const _segui = { v: new THREE.Vector3(), m: new THREE.Vector3(), r: new THREE.Ray(), dir: null };
function seguiGarzone(dt) {
  const g = persone?.[SEGUI_CHI]?.(), t = giocatore.tasti; if (!g || !attivo && !BENCH) return;
  if (t.KeyW || t.KeyA || t.KeyS || t.KeyD || t.ArrowUp || t.ArrowDown || t.ArrowLeft || t.ArrowRight) { segui = null; giocatore.pos.y = g.suolo + ALTEZZA_OCCHI + 0.02; return; }   // si torna ad altezza d'occhi, senno' i piedi finiscono sotto il suolo
  const k = _segui, c = g.cammino; k.dir ??= c.dir; k.dir += Math.atan2(Math.sin(c.dir - k.dir), Math.cos(c.dir - k.dir)) * (1 - Math.exp(-dt / 0.9));
  k.m.set(c.x, g.suolo + 1.0, -c.y); k.r.origin.copy(k.m);
  const libero = (gradi) => { const a = k.dir + THREE.MathUtils.degToRad(gradi); let l = segui[1]; k.r.direction.set(Math.cos(a), 0, -Math.sin(a)); for (const q of [0.55, 1.0, 1.35]) { k.r.origin.y = g.suolo + q; for (const geo of citta.collisori) { if (geo === g.cil) continue; const h = geo.boundsTree?.raycastFirst(k.r, THREE.DoubleSide, 0, segui[1] + 0.35); if (h) l = Math.min(l, Math.max(1.1, h.distance - 0.35)); } } return l; };
  k.lato ??= segui[0]; if (Math.abs(segui[0]) < 150 && libero(-k.lato) > libero(k.lato) + 0.7) k.lato = -k.lato;   // di lato: dal fianco dove c'e' piu' spazio, passandogli dietro
  k.g ??= (k.lato + 360) % 360; k.g += ((k.lato + 360) % 360 - k.g) * (1 - Math.exp(-dt / 0.45));
  const a = k.dir + THREE.MathUtils.degToRad(k.g), l = libero(k.g); k.v.set(Math.cos(a), 0, -Math.sin(a));
  k.l = k.l === undefined ? l : k.l + (l - k.l) * (1 - Math.exp(-dt / (l < k.l ? 0.15 : 0.8)));
  giocatore.pos.copy(k.m).addScaledVector(k.v, k.l).setY(g.suolo + segui[2]); giocatore.vel.set(0, 0, 0); camera.position.copy(giocatore.pos); camera.lookAt(k.m.x, k.m.y - 0.05, k.m.z);
}
// prova di folla (?folla=N): un punto e' coperto da case, muri o terreno? E dove cade la punta dell'ombra di chi sta li'?
const _rf = new THREE.Ray();
/** Distanza (m) dall'ostacolo piu' vicino, fra 0,5 e 1,7 m da terra (coordinate Blender); senzaGente: non conta le persone. */
const spazioLibero = (x, y, max = 1, senzaGente = false) => {
  let d = max; const h = {}, p = new THREE.Vector3();
  for (const q of [0.5, 0.8, 1.1, 1.4, 1.7]) for (const g of citta.collisori) {
    if (senzaGente && g.userData.persona) continue;
    p.copy(daBlender(x, y, q)); if (g.boundingBox.distanceToPoint(p) >= d) continue;
    const r = g.boundsTree.closestPointToPoint(p, h, 0, Math.min(d, q - 0.12)); if (r && r.distance < d && r.point.y > 0.12) d = r.distance;
  }
  return d;
};
const VISTA_FOLLA = {
  coperto: (p, m = null) => {   // m.g = muro che copriva questo punto l'ultima volta: si prova per primo
    _rf.origin.copy(camera.position); _rf.direction.subVectors(p, camera.position); const d = _rf.direction.length() - 0.15; _rf.direction.normalize();
    if (m?.g?.boundsTree.raycastFirst(_rf, THREE.DoubleSide, 0, d)) return true;
    const g = citta.collisori.find((q) => !q.userData.persona && q.boundsTree?.raycastFirst(_rf, THREE.DoubleSide, 0, d)); if (m) m.g = g; return !!g; },
  ombra: (piede, quota, v) => v.copy(piede).addScaledVector(dirSole, -quota / dirSole.y).setY(piede.y + 0.05),
};
async function caricaPersone() {
  if (!PERSONE) return;
  try {
    const m = await import('./modelli_pronti.js');
    persone = await m.caricaPersone({ scena, vista: VISTA_FOLLA, spazio: (x, y) => spazioLibero(x, y, 0.6, true), base: BASE, renderer, camera, quotaSuolo, visitatore: chiVisita,
      aggiungiCollisore: (g, m) => citta.aggiungiCollisore(g, m) });
    window.__persone = () => persone.gruppo.children.map((p) => ({ nome: p.name, pos: p.position.toArray() }));
  } catch (e) { console.warn('Persone non caricate', e); }
}

// persone del borgo normale (GENTE): dopo la citta' intera, una alla volta, senza bloccare i fotogrammi; modelli_pronti.js
// le fa entrare in scena solo quando non sono in vista
const fotogramma = () => new Promise((ok) => requestAnimationFrame(ok));
const STRISCIA = 2 ** 18;   // pixel di texture mandati alla GPU in un fotogramma (una da 2048 tutta insieme ferma la pagina 40-90 ms)
const STRISCIA_BLOCCHI = 2 ** 20;   // byte di texture compressa mandati in un fotogramma
async function textureAPezzi(t) {
  if (t.isCompressedTexture) {   // gia' in blocchi 4x4 (texture_persone.js)
    await fotogramma(); t.source.dataReady = false; renderer.initTexture(t); t.source.dataReady = true;
    const g = renderer.getContext(), wt = renderer.properties.get(t).__webglTexture, f = formatoBlocchi(t); let mandati = 0;
    for (const [l, { data, width, height }] of t.mipmaps.entries()) {
      const bh = Math.ceil(height / 4), riga = data.byteLength / bh, passo = Math.max(1, Math.floor(STRISCIA_BLOCCHI / riga));
      for (let y = 0; y < bh; y += passo) {
        const n = Math.min(passo, bh - y); if ((mandati += n * riga) > STRISCIA_BLOCCHI) { await fotogramma(); mandati = n * riga; }
        renderer.state.bindTexture(g.TEXTURE_2D, wt);
        g.compressedTexSubImage2D(g.TEXTURE_2D, l, 0, y * 4, width, Math.min(n * 4, height - y * 4), f, data.subarray(y * riga, (y + n) * riga));
        renderer.state.unbindTexture();
      }
    }
    return;
  }
  const img = t.image, w = img?.width, h = img?.height;
  if (!(img instanceof ImageBitmap) || w * h <= STRISCIA || t.flipY || t.premultiplyAlpha) { await fotogramma(); renderer.initTexture(t); return; }
  await fotogramma();
  t.source.dataReady = false; renderer.initTexture(t); t.source.dataReady = true;   // solo lo spazio, vuoto
  const g = renderer.getContext(), wt = renderer.properties.get(t).__webglTexture, righe = Math.max(1, Math.floor(STRISCIA / w));
  const conTexture = (f) => { renderer.state.bindTexture(g.TEXTURE_2D, wt); f(); renderer.state.unbindTexture(); };
  for (let y = 0; y < h; y += righe) {
    const n = Math.min(righe, h - y), pezzo = await createImageBitmap(img, 0, y, w, n, { premultiplyAlpha: 'none', colorSpaceConversion: 'none' });
    await fotogramma();
    conTexture(() => {
      const st = renderer.state; st.pixelStorei(g.UNPACK_FLIP_Y_WEBGL, false); st.pixelStorei(g.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      st.pixelStorei(g.UNPACK_COLORSPACE_CONVERSION_WEBGL, g.NONE); st.pixelStorei(g.UNPACK_ALIGNMENT, 4);
      g.texSubImage2D(g.TEXTURE_2D, 0, 0, y, g.RGBA, g.UNSIGNED_BYTE, pezzo);
    });
    pezzo.close();
  }
  await fotogramma(); if (t.generateMipmaps) conTexture(() => g.generateMipmap(g.TEXTURE_2D));
}
function formatoBlocchi(t) {   // costante WebGL del formato (il colore in sRGB, come lo alloca three)
  const b = renderer.extensions.get('EXT_texture_compression_bptc'), r = renderer.extensions.get('EXT_texture_compression_rgtc');
  if (t.format === THREE.RGBA_BPTC_Format) return t.colorSpace === THREE.SRGBColorSpace ? b.COMPRESSED_SRGB_ALPHA_BPTC_UNORM_EXT : b.COMPRESSED_RGBA_BPTC_UNORM_EXT;
  return t.format === THREE.RED_GREEN_RGTC2_Format ? r.COMPRESSED_RED_GREEN_RGTC2_EXT : r.COMPRESSED_RED_RGTC1_EXT;
}
const _sullaGpu = new WeakSet();   // texture gia' mandate: la seconda guardia usa quelle della prima
async function preparaPersona(o) {   // shader (stessa variante del disegno vero), texture e geometria sulla GPU, un pezzo per fotogramma
  renderer.setRenderTarget(composer.readBuffer);
  const compila = renderer.compileAsync(o, camera, scena);
  renderer.setRenderTarget(null); await compila;
  const tex = new Set(), mesh = [];
  o.traverse((x) => { if (x.isMesh) mesh.push(x); for (const m of [x.material].flat()) if (m) for (const v of Object.values(m)) if (v?.isTexture) tex.add(v); });
  for (const t of tex) if (!_sullaGpu.has(t)) { await textureAPezzi(t); _sullaGpu.add(t); }
  // primo disegno sotto terra, una mesh alla volta: buffer e shader delle ombre si preparano qui e non quando compare
  const y = o.position.y; o.position.y = y - 40; for (const m of mesh) m.visible = false;
  scena.add(o);
  for (const m of mesh) { await fotogramma(); m.visible = true; await fotogramma(); await fotogramma(); m.visible = false; }
  scena.remove(o); for (const m of mesh) m.visible = true; o.position.y = y;
}
const _piramide = new THREE.Frustum(), _vp = new THREE.Matrix4(), _palla = new THREE.Sphere(), _raggioVista = new THREE.Ray();
function inVista(punti, raggio) {   // almeno un punto dentro l'inquadratura e non coperto da case, banchi o terreno
  camera.updateMatrixWorld(); _piramide.setFromProjectionMatrix(_vp.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
  return punti.some((p) => {
    if (!_piramide.intersectsSphere(_palla.set(p, raggio))) return false;
    _raggioVista.origin.copy(camera.position); _raggioVista.direction.subVectors(p, camera.position);
    const d = _raggioVista.direction.length() - 0.15; _raggioVista.direction.normalize();
    return !citta.collisori.some((g) => g.boundsTree?.raycastFirst(_raggioVista, THREE.DoubleSide, 0, d));
  });
}
async function caricaGente() {
  if (!GENTE) return;
  try {
    const m = await import('./modelli_pronti.js');
    persone = await m.caricaPersone({ scena, vista: VISTA_FOLLA, spazio: (x, y) => spazioLibero(x, y, 0.6, true), base: BASE, renderer, camera, quotaSuolo, visitatore: chiVisita, aggiungiCollisore: (g, mat) => citta.aggiungiCollisore(g, mat),
      graduale: { prepara: preparaPersona, respiro: fotogramma, visibile: inVista, distanza: (p) => p.distanceTo(camera.position),
        ombra: (piede, quota, v) => v.copy(piede).addScaledVector(dirSole, -quota / dirSole.y).setY(piede.y + 0.05) } });
    window.__persone = () => persone.gruppo.children.map((p) => ({ nome: p.name, pos: p.position.toArray() }));
  } catch (e) { console.warn('Persone non caricate', e); }
}

function entra() {
  if (AUDIO) avviaAudio();   // dentro il clic o tocco: i browser fanno partire l'audio solo cosi'
  if (TOUCH) { attivo = true; ingresso.style.display = 'none'; }
  else giocatore.controlli.lock();
}
// contesto audio creato e avviato subito (nel gesto); il modulo dei suoni arriva dopo, a parte (import dinamico)
let contestoAudio = null, suoni = null;
let segnaBorgoIntero; const borgoInteroPronto = new Promise((ok) => { segnaBorgoIntero = ok; });
function avviaAudio() {
  if (contestoAudio) { if (contestoAudio.state !== 'running' && suoni?.deveSuonare?.() !== false) contestoAudio.resume().catch(() => {}); return; }
  try {
    contestoAudio = new AudioContext({ latencyHint: 'balanced', ...(Q === 'telefono' ? { sampleRate: AUDIO_HZ_TELEFONO } : {}) });
  } catch (e) {
    try { contestoAudio = new AudioContext(); } catch (e2) { console.warn('Audio non disponibile', e2); return; }
  }
  contestoAudio.resume().catch(() => {});
  import('./suoni.js').then((m) => {
    suoni = m.avviaSuoni({ ctx: contestoAudio, base: BASE, camera, altezza: ALTEZZA_OCCHI, telefono: Q === 'telefono',
      borgoIntero: borgoInteroPronto, giocatore, citta,
      passiAttivi: () => attivo && !percorso && !fermo });   // niente passi nel percorso automatico e a camera ferma
  }).catch((e) => console.warn('Suoni non caricati', e));
}
if (!AUDIO) window.__suoni = () => ({ spento: true });
ingresso.addEventListener('click', entra);
giocatore.controlli.addEventListener('lock', () => { attivo = true; ingresso.style.display = 'none'; mirino.style.display = 'block'; });
giocatore.controlli.addEventListener('unlock', () => { attivo = false; if (!BENCH) ingresso.style.display = 'flex'; mirino.style.display = 'none'; });
if (TOUCH) giocatore.attivaTouch($('levetta'), $('pomello'));
addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); renderer.setSize(innerWidth, innerHeight);
});

async function avvia() {
  const info = await citta.dati();
  if (NASCOSTA) citta.attesaNascosta = citta.caricaNascosta();   // si scarica insieme alle zone
  if (qualita.attesa) { await avviaTutto(info); return; }
  const centro = info.zone[0], altre = info.zone.slice(1);
  let pc = 0, pz = 0;
  const barra = () => { riempimento.style.width = `${Math.round((pz * 0.88 + pc * 0.12) * 100)}%`; };
  await Promise.all([caricaCielo().then(() => { pc = 1; barra(); }), citta.caricaZona(centro, (f) => { pz = f; barra(); }), campagna.carica(dirSole)]);
  await caricaPersone();
  if (!LEGGERO) { schizzi = creaSchizzi(uniformiVento); scena.add(schizzi); }   // fontana: niente schizzi nei preset leggeri
  $('caricamento').style.display = 'none';
  if (!BENCH) ingresso.style.display = 'flex';
  window.__pronto = { gpu: GPU, qualita: Q };
  ciclo();
  // resto del borgo in background, una zona alla volta
  zoneTesto.style.display = 'block';
  zoneTesto.textContent = 'Il resto del borgo: alberi';
  citta.distanzaAlberi = parametri.has('alberi') ? Number(parametri.get('alberi')) : qualita.alberi;
  for (const [i, z] of altre.entries()) {
    zoneTesto.textContent = `Il resto del borgo: ${i}/${altre.length}`;
    await citta.caricaZona(z);
  }
  zoneTesto.textContent = 'Il resto del borgo: rifinitura';
  await new Promise((r) => setTimeout(r, 50));
  const oggetti = await citta.finalizza();
  zoneTesto.style.display = 'none';
  await borgoIntero(oggetti);
}

// dopo l'ultima zona (tutti i preset): segnali per i test, controllo delle trappole, controllo degli fps
async function borgoIntero(oggetti) {
  window.__tutto = { zone: citta.zoneCaricate, oggetti };
  caricaGente();        // prima dei suoni nell'elenco, ma senza attenderla: non trattiene niente
  segnaBorgoIntero();   // i suoni si scaricano solo da qui: non rallentano il caricamento della citta'
  window.__alberi = () => ({ vicini: campagna.vicini, distanza: citta.distanzaAlberi });
  // ?trappole: controllo automatico dei punti da cui il giocatore non esce (src/trappole.js), risultato in __trappole
  if (parametri.has('trappole')) {
    const { cercaTrappole } = await import('./trappole.js');
    window.__trappole = await cercaTrappole(citta.collisori, giocatore.partenza, (t) => { zoneTesto.style.display = 'block'; zoneTesto.textContent = 'Trappole: ' + t; });
    zoneTesto.style.display = 'none';
  }
  if (parametri.get('nascosta') === 'calcola' && VISTA) {   // strumenti/calcola_nascosta.mjs
    const c = window.__calcolo = { gpu: GPU, stato: 'carico il calcolo', errore: null, esito: null };
    try { const { calcolaNascosta } = await import('./calcola_nascosta.js'); c.esito = await calcolaNascosta({ citta, renderer, partenza: giocatore.partenza, occhi: ALTEZZA_OCCHI, suStato: (t) => { c.stato = t; } }); } catch (e) { c.errore = String(e.stack || e); }
  }
  controllaDa = performance.now() + 3000;
}

// preset con 'attesa' (telefono): tutto il borgo durante la schermata di caricamento, poi la preparazione della GPU;
// "Entra" compare solo alla fine. La barra: cielo 3%, zone 72% (in proporzione ai triangoli), alberi 5%, rifinitura
// 5%, GPU 15%
async function avviaTutto(info) {
  const zone = info.zone, pesi = zone.map((z) => z.triangoli || 1), tot = pesi.reduce((a, b) => a + b, 0);
  const barra = (f) => { riempimento.style.width = `${Math.round(Math.min(1, f) * 100)}%`; };
  stato.textContent = 'Caricamento del cielo...';
  await caricaCielo(); barra(0.03);
  if (VISTA) nebbiaDelCielo(grigliaCielo(datiCielo), VISTA.esponente);   // prima di ogni compilazione
  let prima = 0;
  for (const [i, z] of zone.entries()) {
    stato.textContent = `Caricamento del borgo: zona ${i + 1} di ${zone.length}...`;
    const quota = 0.72 * pesi[i] / tot, base = 0.03 + 0.72 * prima / tot;
    await citta.caricaZona(z, (f) => barra(base + quota * 0.5 * f));   // scaricamento = prima meta' della quota
    prima += pesi[i]; barra(0.03 + 0.72 * prima / tot);
  }
  stato.textContent = 'La campagna e gli alberi...';
  await campagna.carica(dirSole);
  citta.distanzaAlberi = parametri.has('alberi') ? Number(parametri.get('alberi')) : qualita.alberi;
  barra(0.8);
  stato.textContent = 'Rifinitura...';
  const oggetti = await citta.finalizza();
  barra(0.85);
  await caricaPersone();
  stato.textContent = 'Preparazione della grafica...';
  await preparaGPU((f) => barra(0.85 + 0.15 * f));
  $('caricamento').style.display = 'none';
  if (!BENCH) ingresso.style.display = 'flex';
  window.__pronto = { gpu: GPU, qualita: Q };
  ciclo();
  await borgoIntero(oggetti);
}

// prima di entrare: shader compilati nella stessa variante del disegno vero (la scena si disegna nel bersaglio del
// composer: niente tone mapping, colori lineari), texture caricate una alla volta, poi qualche fotogramma (dietro la
// schermata di caricamento) in cui un gruppo di mesh alla volta si disegna per intero anche fuori vista, ombre
// comprese: i buffer di geometria arrivano sulla GPU qui e non al primo sguardo. Alberi veri lontani (count 0):
// un'istanza per il tempo di un fotogramma
const GPU_VERTICI_PER_FOTOGRAMMA = 250000;
async function preparaGPU(avanza) {
  campagna.aggiorna(camera.position, 1);
  camera.updateMatrixWorld();
  renderer.setRenderTarget(composer.readBuffer);
  await renderer.compileAsync(scena, camera);
  renderer.setRenderTarget(null);
  avanza(0.25);
  const tex = new Set(), chiavi = ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'emissiveMap', 'alphaMap', 'aoMap'];
  scena.traverse((o) => {
    for (const m of [o.material, o.customDepthMaterial]) if (m) for (const k of chiavi) if (m[k]?.isTexture) tex.add(m[k]);
  });
  let n = 0;
  for (const t of tex) { renderer.initTexture(t); avanza(0.25 + 0.25 * ++n / tex.size); await pausa(); }
  const mesh = [];
  scena.traverse((o) => { if (o.isMesh || o.isPoints) mesh.push(o); });
  const vertici = (o) => (o.geometry.index ? o.geometry.index.count : o.geometry.attributes.position.count);
  let i = 0;
  while (i < mesh.length) {
    const gruppo = [];
    for (let v = 0; i < mesh.length && (v === 0 || v + vertici(mesh[i]) <= GPU_VERTICI_PER_FOTOGRAMMA); i++) {
      v += vertici(mesh[i]); gruppo.push(mesh[i]);
    }
    const stati = gruppo.map((o) => [o, o.frustumCulled, o.count, o.visible]);
    for (const o of gruppo) { o.frustumCulled = false; if (o.isInstancedMesh && o.count === 0) { o.count = 1; o.visible = true; } }
    composer.render(0);
    for (const [o, fc, c, v] of stati) { o.frustumCulled = fc; o.visible = v; if (o.isInstancedMesh) o.count = c; }
    avanza(0.5 + 0.5 * i / mesh.length);
    await pausa(true);
  }
  composer.render(0);
}

// --- ciclo, HUD ---------------------------------------------------------
const gl = renderer.getContext(), dbg = gl.getExtension('WEBGL_debug_renderer_info');
const GPU = dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : 'sconosciuta';
const orologio = new THREE.Timer();
let storicoFps = [], fotogrammi = 0, tHud = performance.now(), percorso = null, tBench = 0, tempiBench = [];
function ciclo(t) {
  if (window.__calcolo) return;   // ?nascosta=calcola: la scheda grafica serve al calcolo
  orologio.update(t);
  const dt = Math.max(0, Math.min(orologio.getDelta(), 0.05));   // il primo fotogramma puo' dare un intervallo negativo
  if (percorso) {
    tBench += dt; const u = Math.min(tBench / 30, 1);
    const p = percorso.getPointAt(u), q = percorso.getPointAt(Math.min(u + 0.01, 1));
    camera.position.copy(p); camera.lookAt(q.x, p.y, q.z);
    if (u >= 1) finisciBench();
  } else if (attivo || (BENCH && !fermo)) giocatore.aggiorna(dt);
  campagna.aggiorna(camera.position, dt);
  if (suoni) suoni.aggiorna(dt);
  if (persone) persone.aggiorna(dt);
  if (segui && !percorso) seguiGarzone(dt);
  if (registra) uniformiVento.uTempo.value += registra.passo;   // test: tempo a passo fisso fra i fotogrammi salvati
  else if (!ventoFermo) uniformiVento.uTempo.value += dt;
  aggiornaVento(registra ? registra.passo : dt);
  if (VISTA) citta.limitaVista(camera.position, VISTA.distanza);
  citta.orti?.aggiorna(camera.position); citta.botteghe?.aggiorna(camera.position); citta.merce?.aggiorna(camera.position);   // merce del banco vicino: pezzi interi (citta.js, MercePiazza)
  if (pixelDaApplicare !== null) applicaPixel();
  renderer.info.reset(); triOmbre = 0;
  const q = misuraGPU ? iniziaMisuraGPU() : null;
  composer.render(dt);
  if (q) finisciMisuraGPU(q);
  if (registra) {
    registra.fotogrammi.push(renderer.domElement.toDataURL('image/jpeg', registra.qualita));
    if (registra.fotogrammi.length >= registra.n) { registra.ok(registra.fotogrammi); registra = null; }
  }
  segnalazioni.dopoRender();
  const ora = performance.now();
  if (percorso) tempiBench.push(ora);
  fotogrammi++;
  if (ora - tHud > 500) {
    const r = renderer.info.render;
    controllaFps(fotogrammi * 1000 / (ora - tHud));
    controllaRisoluzione(fotogrammi * 1000 / (ora - tHud));
    storicoFps.push([ora, fotogrammi, ora - tHud]);   // media degli ultimi 5 s (HUD del preset telefono)
    while (ora - storicoFps[0][0] > 5000) storicoFps.shift();
    const media5 = storicoFps.reduce((a, x) => a + x[1], 0) * 1000 / storicoFps.reduce((a, x) => a + x[2], 0);
    const fps = (fotogrammi * 1000 / (ora - tHud)).toFixed(0), tri = (r.triangles / 1e3).toFixed(0);
    hud.textContent = Q === 'telefono'   // due righe: in orizzontale una sola finirebbe sotto i pulsanti
      ? `${fps} fps | media 5 s ${media5.toFixed(0)} fps | ${tri}k tri (ombre ${(triOmbre / 1e3).toFixed(0)}k) | ${r.calls} draw call
`
        + `${Q} ${pixelOra.toFixed(2)}` + (VISTA ? ` | nebbia ${VISTA.variante} | citta' nascosta ${!citta.nascosta ? 'SPENTA' : citta.insieme ? 'ACCESA' : 'accesa, qui si disegna tutto'}` : '')
      : `${fps} fps | ${tri}k tri | ${r.calls} draw call | ${Q}` + (qualita.pixelMin ? ` ${pixelOra.toFixed(2)}` : '');
    fotogrammi = 0; tHud = ora;
  }
  requestAnimationFrame(ciclo);
}
let fermo = false;   // nei test: camera ferma su un'inquadratura data
// test: tempo GPU del fotogramma intero (EXT_disjoint_timer_query_webgl2), mediana su n fotogrammi
const extTempo = gl.getExtension('EXT_disjoint_timer_query_webgl2');
let misuraGPU = null;
function iniziaMisuraGPU() {
  if (!extTempo) return null;
  const q = gl.createQuery(); gl.beginQuery(extTempo.TIME_ELAPSED_EXT, q); return q;
}
function finisciMisuraGPU(q) {
  gl.endQuery(extTempo.TIME_ELAPSED_EXT); const m = misuraGPU; m.attese.push(q);
  const disgiunto = gl.getParameter(extTempo.GPU_DISJOINT_EXT);
  m.attese = m.attese.filter((x) => {
    if (!gl.getQueryParameter(x, gl.QUERY_RESULT_AVAILABLE)) return true;
    if (!disgiunto) m.tempi.push(gl.getQueryParameter(x, gl.QUERY_RESULT) / 1e6);
    gl.deleteQuery(x); return false;
  });
  if (m.tempi.length >= m.n) {
    const t = [...m.tempi].sort((a, b) => a - b);
    misuraGPU = null; m.ok({ mediana: t[t.length >> 1], p90: t[Math.floor(t.length * 0.9)], n: t.length });
  }
}
window.__tempoGPU = (n = 120) => new Promise((ok) => {
  if (!extTempo) { ok(null); return; }
  misuraGPU = { n, attese: [], tempi: [], ok };
});
let registra = null, ventoFermo = false;   // nei test: fotogrammi a passo fisso; vento fermo (misure prima/dopo)

function finisciBench() {
  const dts = []; for (let i = 1; i < tempiBench.length; i++) dts.push(tempiBench[i] - tempiBench[i - 1]);
  dts.sort((a, b) => a - b);
  const medio = dts.reduce((a, b) => a + b, 0) / dts.length;
  window.__risultati = { fpsMedi: 1000 / medio, fps1pcBassi: 1000 / dts[Math.floor(dts.length * 0.99)], gpu: GPU, qualita: Q,
    triangoli: renderer.info.render.triangles, drawCall: renderer.info.render.calls, pixelRatio: renderer.getPixelRatio() };
  percorso = null;
}

// funzioni per i test automatici (Playwright)
window.__vista = (bx, by, bz, yaw, pitch = 0, fissa = false, fov = 70) => {   // fissa: camera ferma a mezz'aria
  fermo = fissa; camera.fov = fov; camera.updateProjectionMatrix();
  giocatore.pos.copy(daBlender(bx, by, bz)); giocatore.vel.set(0, 0, 0); camera.position.copy(giocatore.pos);
  camera.rotation.set(THREE.MathUtils.degToRad(pitch), THREE.MathUtils.degToRad(yaw), 0, 'YXZ');
};
window.__camera = (nome) => {                          // stessa inquadratura di una camera di Blender
  const c = citta.info.camere[nome];
  percorso = null; fermo = true;
  camera.fov = c.fov; camera.updateProjectionMatrix();
  camera.position.fromArray(c.p); camera.lookAt(new THREE.Vector3().fromArray(c.m));
};
window.__bench = () => {
  fermo = false; tempiBench = []; tBench = 0; camera.fov = 70; camera.updateProjectionMatrix();
  percorso = new THREE.CatmullRomCurve3([[127, 15.6], [104, 14.4], [80, 9.9], [55, 5.2], [32, 0.6], [16, 0.2], [7, -8],
    [-8, -7], [-11, 6], [-10, 22], [-10, 35], [5, 38], [12, -20], [10, -45], [11, -62]]
    .map(([x, y]) => daBlender(x, y, ALTEZZA_OCCHI)));
};
window.__materiali = () => {                          // diagnosi: materiali degli oggetti della citta'
  const r = {};
  scena.traverse((o) => { if (o.isMesh && o.material && !o.isInstancedMesh) {
    const k = o.material.name; r[k] = r[k] || { mesh: 0, tri: 0, mappa: !!o.material.map, trasparente: o.material.transparent };
    r[k].mesh++; r[k].tri += (o.geometry.index ? o.geometry.index.count : o.geometry.attributes.position.count) / 3; } });
  return r;
};
// prove: impronta delle geometrie di collisione (FNV-1a dei byte di posizioni e indici) e loro memoria
window.__collisioni = () => {
  const fnv = (a, h = 0x811c9dc5) => { const u8 = new Uint8Array(a.buffer, a.byteOffset, a.byteLength);
    for (let i = 0; i < u8.length; i++) { h ^= u8[i]; h = Math.imul(h, 0x01000193) >>> 0; } return h; };
  return citta.collisori.map((g) => ({ vertici: g.attributes.position.count, triangoli: g.index.count / 3,
    posizioni: fnv(g.attributes.position.array).toString(16), indici: fnv(g.index.array).toString(16),
    extraKB: g.userData.parti ? +((g.userData.parti.inizi.byteLength + g.userData.parti.materiali.byteLength) / 1024).toFixed(1) : 0 }));
};
window.__aree = () => areeCalpestabili(citta.collisori);
window.__superficie = (bx, by, bz) => citta.superficieSotto(daBlender(bx, by, bz));   // prove: piedi in coordinate Blender   // prove: materiali calpestabili e superficie dei passi
window.__sonda = (x, y) => {                           // diagnosi: cosa c'e' sotto un punto dello schermo (-1..1)
  const r = new THREE.Raycaster(); r.setFromCamera(new THREE.Vector2(x, y), camera);
  const h = r.intersectObjects(scena.children, true).find((i) => i.object.isMesh && !i.object.isInstancedMesh);
  if (!h) return null;
  const g = h.object.geometry, f = h.face, ao = g.attributes.ao, col = g.attributes.color, m = h.object.material;
  return { mesh: h.object.name, mat: m.name, dist: h.distance, colore: m.color.getHexString(), mappa: m.map ? (m.map.image?.currentSrc || m.map.image?.src || '?').split('/').pop() : null,
    ao: ao ? [f.a, f.b, f.c].map((i) => ao.getX(i).toFixed(2)) : null,
    tinta: col ? [col.getX(f.a), col.getY(f.a), col.getZ(f.a)].map((v) => v.toFixed(2)) : null,
    normale: f.normal.toArray().map((v) => v.toFixed(2)), lato: h.face.normal.dot(r.ray.direction) > 0 ? 'retro' : 'fronte' };
};
if (BENCH) window.__quotaSuolo = quotaSuolo;   // test: quota del suolo in un punto (percorsi della folla)
if (BENCH) window.__scena = scena;   // test: accesso diretto alla scena
if (BENCH) { window.__cameraPos = () => giocatore.pos.clone(); window.__gira = (yaw) => camera.rotation.set(0, THREE.MathUtils.degToRad(yaw), 0, 'YXZ'); }   // test: chi visita
if (BENCH) window.__coperto = (a, b) => {   // test: fra due punti (coordinate Blender) c'e' un muro, un banco o altro?
  const p = daBlender(...a), v = daBlender(...b).sub(p), d = v.length() - 0.15, r = new THREE.Ray(p, v.normalize()); return citta.collisori.some((g) => !g.userData.persona && g.boundsTree?.raycastFirst(r, THREE.DoubleSide, 0, d));
};
if (BENCH) window.__spazio = spazioLibero;
if (BENCH) window.__riflessi = (bx, by, bz, max = 8, L = 256) => {   // strumento: panorama di cio' che si vede da un punto, per i riflessi dell'armatura (riflessi_porta.webp); con ?persone=0
  const n = 256, rt = new THREE.WebGLRenderTarget(n, n, { type: THREE.FloatType }), cam = new THREE.PerspectiveCamera(90, 1, 0.05, 600), o = daBlender(bx, by, bz), facce = [], H = L / 2, out = new Uint8ClampedArray(L * H * 4), d = new THREE.Vector3();
  for (const [v, su] of [[[1, 0, 0], [0, 1, 0]], [[-1, 0, 0], [0, 1, 0]], [[0, 0, 1], [0, 1, 0]], [[0, 0, -1], [0, 1, 0]], [[0, 1, 0], [0, 0, 1]], [[0, -1, 0], [0, 0, 1]]]) {
    cam.up.set(...su); cam.position.copy(o); cam.lookAt(o.x + v[0], o.y + v[1], o.z + v[2]); cam.updateMatrixWorld(true);
    renderer.setRenderTarget(rt); renderer.render(scena, cam); const p = new Float32Array(n * n * 4); renderer.readRenderTargetPixels(rt, 0, 0, n, n, p); facce.push({ p, inv: cam.matrixWorldInverse.clone() });
  }
  renderer.setRenderTarget(null); const q = 2;   // q x q campioni per pixel; riga 0 = in basso (come la legge three)
  for (let y = 0; y < H; y++) for (let x = 0; x < L; x++) { const c = [0, 0, 0];
    for (let k = 0; k < q * q; k++) { const lo = ((x + (k % q + 0.5) / q) / L - 0.5) * 2 * Math.PI, la = ((y + ((k / q | 0) + 0.5) / q) / H - 0.5) * Math.PI;
      for (const f of facce) { d.set(Math.cos(la) * Math.cos(lo), Math.sin(la), Math.cos(la) * Math.sin(lo)).transformDirection(f.inv); if (d.z >= 0) continue; const u = -d.x / d.z, v = -d.y / d.z; if (Math.abs(u) > 1 || Math.abs(v) > 1) continue;
        const i = (Math.min(n - 1, (v + 1) / 2 * n | 0) * n + Math.min(n - 1, (u + 1) / 2 * n | 0)) * 4; for (let t = 0; t < 3; t++) c[t] += Math.min(max, f.p[i + t]) / (q * q); break; } }
    for (let t = 0; t < 3; t++) out[(y * L + x) * 4 + t] = Math.sqrt(c[t] / max) * 255; out[(y * L + x) * 4 + 3] = 255; }
  rt.dispose(); return Array.from(out); };
// test: n fotogrammi JPEG (data URL) a passo fisso di 'passo' secondi del vento
window.__registra = (n, passo = 1 / 15, qualita = 0.88) => new Promise((ok) => { registra = { n, passo, qualita, fotogrammi: [], ok }; });
// test: forza del vento (0 = fermo), tempo fermo, stato delle riduzioni
window.__vento = (o = {}) => {
  if (o.forza !== undefined) { VENTO.forza = o.forza; uniformiVento.uVento.value = o.forza; }
  if (o.fermo !== undefined) ventoFermo = o.fermo;
  if (o.lento !== undefined) { fpsForzati = o.lento; if (o.lento !== null) fpsBassi = o.lento; }   // null = di nuovo automatico
  return { forza: uniformiVento.uVento.value, foglie: uniformiVento.uFoglie.value, tempo: uniformiVento.uTempo.value,
    acqua: uniformiAcqua.uAcqua.value, schizzi: schizzi ? schizzi.userData.quante : 0,
    riduciMovimento: riduciMovimento.matches, lento: fpsBassi };
};
// test: tempo del vento impostato a mano (con __vento({ fermo: true }) resta fermo li': fotogrammi per le GIF)
window.__tempoVento = (t) => { uniformiVento.uTempo.value = t; };
// citta' nascosta, prove: accende e spegne; __confrontaNascosta disegna lo stesso istante con e senza e conta i pixel diversi
window.__nascosta = (si) => { citta.nascostaFerma = !si; };
window.__confrontaNascosta = () => {
  const c = renderer.domElement, n = c.width * c.height * 4, foto = [];
  for (const spenta of [true, false]) {
    citta.nascostaFerma = spenta; citta.limitaVista(camera.position, VISTA.distanza); composer.render(0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); const p = new Uint8Array(n); gl.readPixels(0, 0, c.width, c.height, gl.RGBA, gl.UNSIGNED_BYTE, p); renderer.resetState(); foto.push(p);
  }
  let diversi = 0, x0 = 1e9, y0 = 1e9, x1 = 0, y1 = 0; const [a, b] = foto;
  for (let i = 0; i < n; i += 4) if (Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2]) > 6) { diversi++; const x = (i / 4) % c.width, y = Math.floor(i / 4 / c.width); x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
  return { diversi, acceso: !!citta.insieme, area: diversi ? [x0, c.height - 1 - y1, x1, c.height - 1 - y0] : null, disegnati: citta.riquadri.filter((r) => r.m.visible).length };
};
window.__distanzaAlberi = (d) => { citta.distanzaAlberi = d; campagna.tempo = 1; };   // 0.001 = tutti cartelli
window.__statistiche = () => ({ drawCall: renderer.info.render.calls, triangoli: renderer.info.render.triangles, triOmbre,
  nascosta: !!citta.insieme, riquadriVisibili: VISTA ? citta.riquadri.filter((x) => x.m.visible).length : null, vista: VISTA,
  pixel: renderer.getPixelRatio(), bersaglio: [renderer.domElement.width, renderer.domElement.height] });
window.__pixel = (p) => impostaPixel(p);
window.__nebbia = (da, a) => {                          // test (preset telefono): nebbia lineare da 'da' ad 'a' m
  if (!scena.fog.isFog) return null;
  if (da !== undefined) { scena.fog.near = da; scena.fog.far = a; }
  return [scena.fog.near, scena.fog.far];
};                // test: risoluzione imposta a mano (poi torna automatica)
window.__luce = (o) => {                                 // per tarare la luce dai test
  if (o.sole !== undefined) sole.intensity = o.sole;
  if (o.cielo !== undefined) scena.environmentIntensity = o.cielo;
  if (o.rimbalzo !== undefined) rimbalzo.intensity = o.rimbalzo;
  if (o.esposizione !== undefined) renderer.toneMappingExposure = o.esposizione;
  if (o.ao !== undefined) uniformiAO.forza.value = o.ao;
  if (o.mostraAO !== undefined) uniformiAO.mostra.value = o.mostraAO;
  if (o.minima !== undefined) uniformiAO.minima.value = o.minima;
  for (const k of ['uCaldo', 'uContrasto', 'uSaturazione', 'uVignetta', 'uNeri']) if (o[k] !== undefined) gradazione.uniforms[k].value = o[k];
};

// l'errore va anche nella scritta in basso a destra: dopo la piazza la schermata di caricamento e' gia' nascosta
avvia().catch((e) => {
  const testo = `Errore di caricamento: ${e.message} (ricarica la pagina)`;
  stato.textContent = testo; zoneTesto.textContent = testo; zoneTesto.style.display = 'block';
  console.error(e);
});
