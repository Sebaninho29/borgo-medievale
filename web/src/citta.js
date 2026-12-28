// Caricamento della citta' a zone: occlusione ambientale dai colori dei vertici, texture condivise fra le zone,
// alberi come impostori (piani incrociati instanziati).
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { MeshBVH } from 'three-mesh-bvh';
import { GenerateMeshBVHWorker } from 'three-mesh-bvh/worker';
import { ACQUA_FOSSATO as PELO_FOSSATO } from './giocatore.js';   // quota del pelo dell'acqua (passi)
import { uniformiAcqua, FONTANA_GLSL, GETTO_VERTEX, GETTO_FRAGMENT, VASCA_FRAGMENT, FOSSATO_FRAGMENT } from './fontana.js';

THREE.Cache.enabled = true;   // la stessa immagine scaricata e decodificata una volta sola

// forza dell'occlusione cotta: sulla luce indiretta tutta, su quella diretta solo un poco (come in Cycles)
// minima: luce di base sui materiali in ombra (frazione del colore), al posto della luce rimbalzata che manca
export const uniformiAO = { forza: { value: 1.0 }, sulDiretta: { value: 0.3 }, mostra: { value: 0 }, minima: { value: 0.1 } };

// intonaco vissuto, in coordinate di mondo come in Cycles (genera_quartiere.py, intonaco_vecchio): tono a grandi
// macchie, sporco alla base con il bordo irregolare, colature sotto i davanzali (dav: esporta_borgo.py,
// colature_davanzali, canale G dell'AO), poche crepe, tutte diverse (crepa), piu' scuro sotto la gronda (canale A)
// tono per pezzo, come la variazione per isola di Blender: tinta ruotata di t.y giri attorno al grigio (la rotazione
// della tinta di HSV, senza passare per HSV: con la conversione HSV la GPU dava pelli e fiori viola) e valore per t.x
export const TONO_GLSL = `
vec3 tonoPezzo(vec3 c, vec2 t) {
  if (abs(t.x - 1.0) < 0.002 && abs(t.y) < 0.002) return c;
  float a = t.y * 6.2831853, ca = cos(a), sa = sin(a);
  vec3 k = vec3(0.57735027);
  c = c * ca + cross(k, c) * sa + k * dot(k, c) * (1.0 - ca);
  return max(c, 0.0) * t.x;
}
`;
const GRONDA = 20;   // esporta_borgo.py, GRONDA_MAX
export const INTONACO_GLSL = `
#define GRONDA ${GRONDA.toFixed(1)}
varying vec3 vPosMondo;
varying vec3 vNormaleMuro;
float h3(vec3 p) { p = fract(p * 0.3183099 + 0.1); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float vn(vec3 x) {
  vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(h3(i), h3(i + vec3(1, 0, 0)), f.x), mix(h3(i + vec3(0, 1, 0)), h3(i + vec3(1, 1, 0)), f.x), f.y),
             mix(mix(h3(i + vec3(0, 0, 1)), h3(i + vec3(1, 0, 1)), f.x), mix(h3(i + vec3(0, 1, 1)), h3(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}
float fbm(vec3 p) { float a = 0.5, s = 0.0; for (int i = 0; i < 4; i++) { s += a * vn(p); p *= 2.03; a *= 0.5; } return s / 0.9375; }
vec3 sporcoBase(vec3 c, vec3 P, vec3 sporco, float forza) {
  if (P.y > 1.5) return c;   // lim non supera 1,5: piu' su non c'e' sporco (e il rumore non si calcola)
  float lim = 0.8 + 0.7 * fbm(P * 1.3 + 3.1);
  return mix(c, sporco, clamp(1.0 - (P.y / lim - 0.25) / 0.75, 0.0, 1.0) * forza);
}
float fbm2(vec3 p) { return (vn(p) + 0.5 * vn(p * 2.03)) / 1.5; }
// toni larghi (metri) e morbidi, piu' scuro verso terra e sotto la gronda; a = 1 - distanza dalla gronda / GRONDA
vec3 toniLarghi(vec3 c, vec3 P, float a, float forza) {
  float n = fbm2(P * 0.16 + 2.7), m = vn(P * 0.12 + 9.1);
  c *= 1.0 + forza * (smoothstep(0.25, 0.75, n) - 0.55);
  c *= mix(vec3(0.985, 0.995, 1.02), vec3(1.02, 1.0, 0.97), smoothstep(0.3, 0.7, m));
  float bordo = 0.8 * n;   // il confine dell'ombra non e' una riga dritta
  c *= mix(0.8, 1.0, smoothstep(0.1, 3.6, P.y + bordo));
  return c * mix(0.72, 1.0, smoothstep(0.0, 1.6, (1.0 - a) * GRONDA - 0.05 + bordo * 0.5));
}
// crepa: al massimo una per riquadro di 4,2 m, solo in circa uno su quattro; posto, lunghezza, pendenza, andamento e ramo
// vengono dal riquadro. q = metri lungo la parete e in altezza, px = metri per pixel, verso = normale della parete (due
// facciate di fronte non hanno la stessa crepa)
float crepa(vec2 q, float px, vec2 verso) {
  vec2 g = floor(q / 4.2); vec3 s = vec3(g, 1.7 + dot(floor(verso * 3.0 + 0.5), vec2(1.37, 2.91)));
  if (h3(s + 0.31) > 0.24) return 0.0;
  vec2 d = q - (g + 0.5) * 4.2 - (vec2(h3(s + 1.13), h3(s + 2.27)) - 0.5) * 1.6;
  float a = (h3(s + 3.41) - 0.5) * 2.2, L = mix(0.3, 1.15, h3(s + 4.59)), ca = cos(a), sa = sin(a);
  float t = d.x * sa + d.y * ca, l = d.x * ca - d.y * sa, z = h3(s + 5.77) * 90.0;
  if (abs(t) > L || abs(l) > 0.8) return 0.0;
  float linea = (vn(vec3(t * 1.7, z, 0.5)) - 0.5) * 0.5 + (vn(vec3(t * 6.0, z, 3.5)) - 0.5) * 0.14 + (vn(vec3(t * 21.0, z, 7.5)) - 0.5) * 0.035;
  float w = 0.0065 * sqrt(1.0 - abs(t) / L) + 0.0012, k = max(w, px);
  float r = (1.0 - smoothstep(k * 0.5, k * 1.5, abs(l - linea))) * w / k;
  float t0 = (h3(s + 6.83) - 0.6) * L, u = t - t0;   // ramo: si stacca di lato e finisce presto
  if (u > 0.0 && u < 0.45 * L) {
    float lr = linea + (h3(s + 7.91) > 0.5 ? 1.0 : -1.0) * u * (0.5 + 0.5 * vn(vec3(u * 9.0, z, 11.5)));
    float wr = w * 0.7 * (1.0 - u / (0.45 * L)); k = max(wr, px);
    r = max(r, (1.0 - smoothstep(k * 0.5, k * 1.5, abs(l - lr))) * wr / k);
  }
  return r * mix(0.55, 0.9, h3(s + 8.37));
}
vec3 intonacoVissuto(vec3 c, vec3 P, float dav, float a, float cr) {
  c = sporcoBase(c, P, vec3(0.16, 0.135, 0.1), 0.6);
  if (dav > 0.0) {   // strisce verticali, piu' corte e piu' lunghe a caso
    float st = fbm(vec3(P.x * 7.0, P.y * 0.5, P.z * 7.0));
    c = mix(c, vec3(0.2, 0.17, 0.125), clamp(dav * 1.35 - (1.0 - smoothstep(0.35, 0.6, st)) * 0.75, 0.0, 1.0) * 0.72);
  }
  c = toniLarghi(c, P, a, 0.17);
  return c * mix(vec3(1.0), vec3(0.3, 0.26, 0.22), cr);   // da lontano sbiadisce invece di sfarfallare
}
`;

// muri di sassi irregolari senza ripetizioni: ogni zona di qualche metro legge la texture da un punto diverso; il
// confine fra due zone e' una fascia stretta (meno di un sasso) che segue il chiaro e lo scuro dei sassi. Solo li' si
// legge la texture due volte. Colore e normale usano gli stessi punti
export const SASSI_GLSL = `
vec2 gSassoA, gSassoB, gDx, gDy; float gSasso;
vec2 puntoSasso(float i) { return fract(vec2(i * 0.7548777 + 0.13, i * 0.5698403 + 0.37)); }
vec4 sassiColore(sampler2D t, vec2 uv, vec3 P) {
  float l = vn(P * 0.3 + 4.3) * 7.0, i = floor(l), f = l - i;
  gSassoA = puntoSasso(i); gSassoB = puntoSasso(i + 1.0); gDx = dFdx(uv); gDy = dFdy(uv);
  gSasso = smoothstep(0.3, 0.7, f);
  vec4 a = textureGrad(t, uv + gSassoA, gDx, gDy);
  if (gSasso > 0.0) {
    vec4 b = textureGrad(t, uv + gSassoB, gDx, gDy);
    gSasso = smoothstep(0.35, 0.65, gSasso + 0.6 * (dot(b.rgb - a.rgb, vec3(0.5)) ));
    if (f < 0.3) gSasso = 0.0; else if (f > 0.7) gSasso = 1.0;
    a = mix(a, b, gSasso);
  }
  return a;
}
vec4 sassiNormale(sampler2D t, vec2 uv) {
  vec4 r = textureGrad(t, uv + (gSasso < 1.0 ? gSassoA : gSassoB), gDx, gDy);
  if (gSasso > 0.0 && gSasso < 1.0) r = mix(r, textureGrad(t, uv + gSassoB, gDx, gDy), gSasso);
  return r;
}
`;

// ========================= BASE DEI MURI ===========================
// Fascia irregolare di sporco e umidita' al piede delle facciate (20-60 cm) e terra o muschio fra le pietre della strada
// lungo i muri. Dove e quanto lo dice la mappa del generatore (BASE_MURI in genera_quartiere.py): R = vicinanza al muro,
// G = forza (alta nel borgo popolare e sotto le mura, minima nelle vie spazzate, davanti alle porte e nelle stanze).
// Rumore: una piccola immagine ripetibile creata al caricamento (16 celle per lato, due disegni in R e G); calcolarlo per
// ogni pixel come nell'intonaco costava diversi fps sul telefono
function rumoreBase(L = 256, C = 16) {
  const d = new Uint8Array(L * L * 4), h = (i, j, s) => { const v = Math.sin(i * 127.1 + j * 311.7 + s * 74.7) * 43758.5453; return v - Math.floor(v); };
  const vn2 = (x, y, n, s) => { const i = Math.floor(x), j = Math.floor(y); let a = x - i, b = y - j; a *= a * (3 - 2 * a); b *= b * (3 - 2 * b); const q = (u, w) => h((i + u) % n, (j + w) % n, s);
    return (q(0, 0) * (1 - a) + q(1, 0) * a) * (1 - b) + (q(0, 1) * (1 - a) + q(1, 1) * a) * b; };
  for (let y = 0; y < L; y++) for (let x = 0; x < L; x++) for (let k = 0; k < 2; k++) { const u = x / L * C, v = y / L * C;
    d[(y * L + x) * 4 + k] = 255 * (vn2(u, v, C, 1 + k) + 0.5 * vn2(u * 2, v * 2, C * 2, 5 + k)) / 1.5; }
  const t = new THREE.DataTexture(d, L, L); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter; t.generateMipmaps = true; t.needsUpdate = true; return t;
}
export const uniformiBase = { uRumoreBase: { value: rumoreBase() }, uBaseMuri: { value: null }, uBaseRett: { value: new THREE.Vector4(0, 0, 0, 0) } };
const BASE_GLSL = `
uniform sampler2D uBaseMuri; uniform sampler2D uRumoreBase; uniform vec4 uBaseRett;
vec2 rumB(vec2 p) { return texture2D(uRumoreBase, p * 0.0625).rg; }   // p in celle
vec2 baseMuri(vec2 p) { return uBaseRett.z > 0.0 ? texture2D(uBaseMuri, (vec2(p.x, -p.y) - uBaseRett.xy) * uBaseRett.zw).rg : vec2(0.0); }
// facciate: si legge la forza 30 cm fuori dal muro, cosi' la faccia interna delle stanze resta pulita
vec3 baseParete(vec3 c, vec3 P, vec3 N) {
  if (P.y > 0.85 || P.y < -0.5) return c;
  float f = baseMuri(P.xz + normalize(N.xz + 1e-4) * 0.3).g;
  if (f < 0.02) return c;
  vec2 q = vec2(dot(P.xz, normalize(vec2(N.z, -N.x) + 1e-4)), P.y);   // metri lungo la parete e in altezza
  float larga = rumB(vec2(q.x * 0.9, N.x * 1.7 + 0.5)).r, fine = rumB(q * vec2(9.0, 5.0)).r;
  float lim = (0.16 + 0.5 * smoothstep(0.25, 0.75, larga)) * (0.72 + 0.38 * f) + (fine - 0.5) * 0.24;   // altezza della fascia: 20-60 cm
  float h = P.y / max(lim, 0.06), k = 1.0 - smoothstep(0.35, 1.05, h), forza = 0.42 + 0.58 * f;
  float orlo = smoothstep(0.7, 0.95, h) * (1.0 - smoothstep(0.95, 1.2, h));   // segno dell'umidita' risalita e asciugata
  c *= mix(vec3(1.0), vec3(0.42, 0.35, 0.265), k * forza * (0.72 + 0.4 * fine));
  c *= 1.0 - 0.16 * orlo * forza;
  float verde = smoothstep(0.5, 0.72, rumB(q * vec2(1.6, 2.0) + 7.3).g + (fine - 0.5) * 0.5) * (1.0 - smoothstep(0.1, 0.75, h)) * smoothstep(0.3, 0.95, f);
  return mix(c, dot(c, vec3(0.3, 0.6, 0.1)) * vec3(1.0, 1.12, 0.38), verde * 0.75);
}
// strada: t = colore della pietra letto dalla texture (le fughe sono scure); vicino al muro la terra riempie le fughe e
// sale sulle pietre piu' basse, allontanandosi resta solo nelle fughe
vec3 baseStrada(vec3 c, vec3 t, vec3 P, float pietre) {
  vec2 b = baseMuri(P.xz); if (b.x * b.y < 0.01) return c;
  float larga = rumB(P.xz * 1.1).r, fine = rumB(P.zx * 11.0).g, forza = 0.35 + 0.65 * b.y;
  float vic = smoothstep(0.0, 1.0, (b.x - (1.0 - (0.35 + 0.5 * b.y)) + (larga - 0.5) * 0.75) * 1.7 + 0.12) * smoothstep(0.02, 0.2, b.x) * forza;
  float lu = dot(t, vec3(0.3, 0.6, 0.1)), riempi = mix(vic * 0.75, 1.0 - smoothstep(0.02, 0.09, lu - 0.3 * vic + (fine - 0.5) * 0.08), pietre) * smoothstep(0.0, 0.18, vic);
  float verde = smoothstep(0.44, 0.62, rumB(P.xz * 1.7 + 8.7).g + (fine - 0.5) * 0.25) * smoothstep(0.35, 0.8, b.y);
  verde = max(verde, smoothstep(0.0, 0.03, t.g - t.r));   // il muschio gia' disegnato fra le pietre resta
  vec3 terra = mix(vec3(0.165, 0.112, 0.064), vec3(0.105, 0.112, 0.026), verde * 0.9) * (0.62 + 0.6 * fine) * (0.75 + 1.2 * min(lu, 0.35));
  c *= 1.0 - 0.2 * vic;   // pietre un po' piu' sporche
  return mix(c, terra, riempi * mix(0.6, 0.9, pietre));
}
`;

// ============================== VENTO ==============================
// Un'unica brezza leggera per tutto il borgo: il riferimento sono i festoni della piazza. VENTO.forza scala TUTTE le
// ampiezze insieme (tele, festoni, insegna, foglie): 1 = brezza leggera, 0 = aria ferma.
// Regola: piu' un oggetto e' grande e pesante, meno si muove e piu' lento oscilla; nessuno si muove piu' dei festoni
// (dondolio fino a ~15 cm al centro delle corde, periodo ~7 s, bandierine che fremono di 6 cm).
// Tutto nel vertex shader: l'esportatore mette nell'attributo ao g = liberta' (0 sul bordo fissato ad asta, trave o
// corda, 1 sul bordo libero), b = tipo / 8 (1 stendardi, 2 banderuole, 3 teli delle bancarelle, 4 tende delle botteghe,
// 5 festoni, 6 insegna rigida), a = dondolio dei festoni (quanto la corda scende sotto la retta fra i capi).
// Stesso calcolo nel materiale delle ombre.
export const VENTO = {
  forza: 1.0,
  azimut: 20,          // verso in cui soffia (gradi, 0 = verso est, 90 = verso nord, come SOLE_AZIMUT in main.js)
  // riduzioni (main.js): "riduci movimento" del sistema; fps bassi (preset basso)
  ridotto: 0.25, bassoLento: 0.4, fpsLento: 40, fpsRipresa: 55,
  // tele: A piega (m), B spinta sottovento al bordo libero (m), L dondolio laterale del fondo (m),
  // w velocita' dell'onda (rad/s), k numero d'onda (1/m: piccolo = onde lunghe, stoffa pesante), o ritmo del dondolio
  stendardi:  { A: 0.04, B: 0.08, L: 0.07, w: 1.0, k: 1.4, o: 0.45 },   // 3-3,6 m, stoffa pesante (prima 0.12/0.35/0.16)
  banderuole: { A: 0.02, B: 0.04, L: 0.03, w: 1.6, k: 3.0, o: 0.8 },    // piccole, in cima alle aste
  teli:       { A: 0.012, B: 0.012, w: 1.8, k: 5.0 },                   // bancarelle: solo l'orlo della balza
  tende:      { A: 0.01, B: 0.012, w: 1.5, k: 5.0 },                    // botteghe: tela piu' grande e pesante
  festoni:    { th0: 0.04, th1: 0.1, w: 0.9, fremito: 0.06, spinta: 0.05 },   // riferimento: invariati
  // insegna rigida a pendolo attorno al braccio (radianti): inclinazione media sottovento + dondolio, in ritardo
  insegna:    { inclina: 0.03, dondola: 0.025, w: 2.1, ritardo: 0.8 },   // al massimo ~3 gradi: 6 cm al bordo basso
  foglie:     { chioma: 0.05, tremolio: 0.012 },
};
const f = (v) => Number(v).toFixed(4);
const V = VENTO, S = V.stendardi, B = V.banderuole, T = V.teli, D = V.tende, F = V.festoni, N = V.insegna;
export const uniformiVento = { uTempo: { value: 0 }, uVentoDir: { value: new THREE.Vector2(1, 0) },
  uVento: { value: 1 }, uFoglie: { value: 1 },
  uInsPerno: { value: new THREE.Vector3(0, -1000, 0) }, uInsAsse: { value: new THREE.Vector3(0, 0, 1) } };
const VENTO_GLSL = `
uniform float uTempo; uniform vec2 uVentoDir; uniform float uVento; uniform float uFoglie;
uniform vec3 uInsPerno; uniform vec3 uInsAsse;
// raffiche: onde lunghe che attraversano il borgo nel verso del vento, con una modulazione lenta (0.05 - 1)
float rafficaT(vec3 p, float t) {
  float s = dot(p.xz, uVentoDir) * 0.045 - t * 0.35;
  float g = 0.5 + 0.3 * sin(s) + 0.2 * sin(s * 2.3 + 1.7 + t * 0.11);
  g *= 0.75 + 0.25 * sin(t * 0.071 + dot(p.xz, vec2(0.013, 0.021)));
  return clamp(g, 0.05, 1.0);
}
float raffica(vec3 p) { return rafficaT(p, uTempo); }
// rotazione di v attorno al versore a (Rodrigues)
vec3 ruota(vec3 v, vec3 a, float c, float s) { return v * c + cross(a, v) * s + a * dot(a, v) * (1.0 - c); }
// spostamento di un vertice (coordinate del mondo); nv = normale piegata dall'onda o ruotata dal pendolo
vec3 vento(vec3 p, vec3 n, vec4 d, inout vec3 nv) {
  float tipo = floor(d.b * 8.0 + 0.5), l = d.g;
  if (tipo < 0.5 || tipo > 6.5 || uVento <= 0.0) return vec3(0.0);
  vec3 dir = vec3(uVentoDir.x, 0.0, uVentoDir.y), su = vec3(0.0, 1.0, 0.0);
  if (tipo > 5.5) {   // insegna: tavola e catene ruotano rigide attorno al braccio, nessuna piega
    float t = uTempo - ${f(N.ritardo)};                       // la tavola pesante risponde in ritardo alle raffiche
    float g = rafficaT(uInsPerno, t);
    float spinta = dot(cross(uInsAsse, -su), dir);           // quanto il vento spinge sulle facce della tavola
    float th = (${f(N.inclina)} * g * spinta
              + ${f(N.dondola)} * (0.4 + 0.6 * g) * sin(t * ${f(N.w)} + 0.6 * sin(t * 0.37))) * uVento;
    float c = cos(th), s = sin(th);
    vec3 r = p - uInsPerno;
    nv = ruota(n, uInsAsse, c, s);
    return ruota(r, uInsAsse, c, s) - r;
  }
  float g = raffica(p);
  if (tipo > 4.5) {   // festoni: corde e bandierine dondolano piano attorno alla retta fra i capi (corde nord-sud)
    float th = (${f(F.th0)} + ${f(F.th1)} * g) * sin(uTempo * ${f(F.w)} + p.x * 0.15 + 0.6 * sin(uTempo * 0.37));
    float r = d.a * 1.1;   // freccia della corda: 1,1 m al centro
    vec3 s = vec3(r * sin(th), r * (1.0 - cos(th)), 0.0);
    s += vec3(1.0, 0.0, 0.0) * l * ${f(F.fremito)} * sin(uTempo * 5.0 + p.z * 2.1 + p.x) * (0.3 + 0.7 * g)
       + dir * l * ${f(F.spinta)} * g;
    return s * uVento;
  }
  float A, B, w, k;
  if (tipo < 1.5) { A = ${f(S.A)}; B = ${f(S.B)}; w = ${f(S.w)}; k = ${f(S.k)}; }        // stendardi
  else if (tipo < 2.5) { A = ${f(B.A)}; B = ${f(B.B)}; w = ${f(B.w)}; k = ${f(B.k)}; }   // banderuole
  else if (tipo < 3.5) { A = ${f(T.A)}; B = ${f(T.B)}; w = ${f(T.w)}; k = ${f(T.k)}; }   // teli: solo la balza
  else { A = ${f(D.A)}; B = ${f(D.B)}; w = ${f(D.w)}; k = ${f(D.k)}; }                   // tende: la balza
  vec3 h = vec3(n.x, 0.0, n.z), no = dot(h, h) > 1e-4 ? normalize(h) : dir;
  float ph = k * (p.y + dot(p.xz, uVentoDir) * 0.4) - uTempo * w * (0.8 + 0.5 * g) + p.x * 0.7 + p.z * 0.3;
  float a = A * l * (0.35 + 0.65 * g) * uVento;
  nv = normalize(n - su * a * k * cos(ph) * 0.6);
  vec3 s = no * a * sin(ph) + (dir + su * 0.3) * B * l * l * g * uVento;
  if (tipo < 2.5) {   // stendardi e banderuole: il fondo dondola anche di lato, nel piano della tela (non tocca il muro)
    float o = tipo < 1.5 ? ${f(S.o)} : ${f(B.o)};
    s += cross(su, no) * (tipo < 1.5 ? ${f(S.L)} : ${f(B.L)}) * l * l * (0.3 + 0.7 * g) * uVento
       * sin(uTempo * o + p.x * 0.21 + p.z * 0.17 + 1.3 * sin(uTempo * 0.43 + p.x));
  }
  return s;
}
`;
// materiali con il vento nel vertex shader (+ tinta_unita: festoni e pirografia dell'insegna); juta = corde dei festoni;
// ferro = catene e bandelle dell'insegna (in compressione insegna_ferro, identico, viene unito al ferro del borgo:
// si muovono solo i vertici marcati come insegna, il resto del ferro esce subito dalla funzione)
const VENTO_MAT = /^(stendardo|tenda|telo_|juta|insegna|ferro|festone)/;   // festoni: con la normale non sono piu' tinta unita

// ombre delle tele: stesso spostamento nel materiale di profondita' della luce del sole
let profonditaVento = null;
function materialeProfonditaVento() {
  if (!profonditaVento) {
    profonditaVento = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking });
    profonditaVento.onBeforeCompile = (sh) => {
      Object.assign(sh.uniforms, uniformiVento);
      sh.vertexShader = sh.vertexShader
        .replace('#include <common>', '#include <common>\nattribute vec4 ao;\n' + VENTO_GLSL)
        .replace('#include <begin_vertex>', '#include <begin_vertex>\n{ vec3 nv = normal; transformed += vento((modelMatrix * vec4(position, 1.0)).xyz, normal, ao, nv); }');
    };
    profonditaVento.customProgramCacheKey = () => 'profondita_vento';
  }
  return profonditaVento;
}

function conAO(mat) {
  if (mat.userData.conAO) return;
  mat.userData.conAO = true;
  const intonaco = (mat.name || '').startsWith('intonaco');
  const pietra = /^(pietra_(muro|blocchi|mura|chiesa|campanile)|mattoni)/.test(mat.name || '');   // muri di pietra e mattoni: sporco alla base e toni larghi
  const sassi = /^pietra_(muro|blocchi|mura)/.test(mat.name || '');   // sassi irregolari: la texture cambia pezzo ogni pochi metri (SASSI_GLSL)
  const suolo = /^(selciato|lastricato|terra_web|terra_erbosa|pietra_cordoli)/.test(mat.name || ''), legno = /^(tavole|assi|legno_travi|pietra_cornici)/.test(mat.name || '');   // base dei muri (BASE_GLSL)
  const vento = VENTO_MAT.test(mat.name || '') || mat.name === 'tinta_unita';
  mat.userData.vento = vento;
  const getto = (mat.name || '').startsWith('acqua_getto'), fossato = (mat.name || '').startsWith('acqua_fossato');
  const vasca = !getto && !fossato && (mat.name || '').startsWith('acqua');   // fontana.js
  const vetro = (mat.name || '').startsWith('vetro');
  // tele sottili: visibili e in ombra da entrambi i lati (a una faccia, nella mappa delle ombre three disegna solo il
  // retro e un telo con il dritto verso il sole non faceva ombra; alcune bancarelle sono specchiate)
  if (/^(stendardo|tenda|telo_|merci_orto)/.test(mat.name || '')) { mat.side = THREE.DoubleSide; mat.shadowSide = THREE.DoubleSide; }
  const comune = !vento && !getto && !fossato && !vasca && !vetro && !intonaco && !pietra;
  mat.vertexColors = false;          // l'AO non deve tingere il colore di base
  mat.onBeforeCompile = (sh) => {
    if (vento) {
      Object.assign(sh.uniforms, uniformiVento);
      sh.vertexShader = sh.vertexShader
        .replace('#include <common>', '#include <common>\n' + VENTO_GLSL)
        .replace('#include <beginnormal_vertex>', '#include <beginnormal_vertex>\nvec3 spostVento = vento((modelMatrix * vec4(position, 1.0)).xyz, objectNormal, ao, objectNormal);')
        .replace('#include <begin_vertex>', '#include <begin_vertex>\ntransformed += spostVento;');
    }
    if (fossato) {   // increspature che scorrono col vento e cielo riflesso, piu' forte di sbieco (come i vetri)
      Object.assign(sh.uniforms, uniformiAcqua, { uTempo: uniformiVento.uTempo, uVentoDir: uniformiVento.uVentoDir,
        uCieloFronte: { value: ACQUA_FOSSATO.fronte }, uCieloSbieco: { value: ACQUA_FOSSATO.sbieco } });
      const dich = '\nvarying vec3 vPosMondo;\nuniform float uTempo;\nuniform float uAcqua;\nuniform vec2 uVentoDir;\nuniform float uCieloFronte;\nuniform float uCieloSbieco;\n';
      sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>' + dich)
        .replace('#include <project_vertex>', '#include <project_vertex>\nvPosMondo = (modelMatrix * vec4(transformed, 1.0)).xyz;');
      sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>' + dich)
        .replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\n' + FOSSATO_FRAGMENT)
        .replace('#include <lights_fragment_end>', `#include <lights_fragment_end>
        #ifdef USE_ENVMAP
        { float nv = saturate(dot(normal, geometryViewDir));
          reflectedLight.indirectSpecular = radiance * vec3(${ACQUA_FOSSATO.cielo.map((c) => c.toFixed(2)).join(', ')}) * mix(uCieloFronte, uCieloSbieco, pow(1.0 - nv, ${ACQUA_FOSSATO.esponente.toFixed(1)})); }
        #endif`);
    }
    if (getto || vasca) {
      Object.assign(sh.uniforms, uniformiAcqua, { uTempo: uniformiVento.uTempo });
      const dich = '\nvarying vec3 vPosMondo;\nvarying vec3 vNormMondo;\nuniform float uTempo;\n' + FONTANA_GLSL;
      sh.vertexShader = sh.vertexShader
        .replace('#include <common>', '#include <common>' + dich)
        .replace('#include <begin_vertex>', '#include <begin_vertex>\n' + (getto ? GETTO_VERTEX : ''))
        .replace('#include <project_vertex>', '#include <project_vertex>\nvPosMondo = (modelMatrix * vec4(transformed, 1.0)).xyz;\nvNormMondo = normalize(mat3(modelMatrix) * objectNormal);');
      sh.fragmentShader = sh.fragmentShader
        .replace('#include <common>', '#include <common>' + dich)
        .replace(getto ? '#include <alphamap_fragment>' : '#include <normal_fragment_maps>',
          (getto ? '#include <alphamap_fragment>\n' + GETTO_FRAGMENT : '#include <normal_fragment_maps>\n' + VASCA_FRAGMENT));
    }
    sh.uniforms.uForzaAO = uniformiAO.forza; sh.uniforms.uAODiretta = uniformiAO.sulDiretta;
    sh.uniforms.uMostraAO = uniformiAO.mostra;   // diagnosi: mostra solo l'occlusione
    sh.uniforms.uLuceMinima = uniformiAO.minima;
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nattribute vec4 ao;\nvarying float vAO;\nvarying vec2 vTono;')
      // tono per pezzo (esporta_borgo.py, tono_per_pezzo): A = valore / 2, G = tinta + 0,5, solo dove B non porta una tela
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvAO = ao.r;\nvTono = (' + (intonaco || pietra ? 'false' : 'ao.b < 0.03 && ao.a > 0.01') + ') ? vec2(ao.a * 2.0, ao.g - 0.5) : vec2(1.0, 0.0);');
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying vec2 vTono;\n' + TONO_GLSL)
      // dopo il colore dei vertici: nella tinta unita il colore vero arriva da li' (la tinta di un bianco non cambia)
      .replace('#include <color_fragment>', '#include <color_fragment>\ndiffuseColor.rgb = tonoPezzo(diffuseColor.rgb, vTono);');
    if (vetro) {   // riflesso del cielo: leggero di fronte, piu' forte di sbieco, mai bianco (Fresnel con un tetto)
      sh.uniforms.uVetroFronte = { value: VETRO.fronte }; sh.uniforms.uVetroSbieco = { value: VETRO.sbieco };
      sh.fragmentShader = sh.fragmentShader
        .replace('#include <common>', '#include <common>\nuniform float uVetroFronte;\nuniform float uVetroSbieco;')
        .replace('#include <lights_fragment_end>', `#include <lights_fragment_end>
        #ifdef USE_ENVMAP
        { float nv = saturate(dot(geometryNormal, geometryViewDir));
          reflectedLight.indirectSpecular = radiance * mix(uVetroFronte, uVetroSbieco, pow(1.0 - nv, ${VETRO.esponente.toFixed(1)})); }
        #endif`);
    }
    if (comune) {   // un solo programma per tutti i materiali comuni: con uno per tipo i cambi costavano 2-5 fps sul telefono
      Object.assign(sh.uniforms, uniformiBase); sh.uniforms.uTipoBase = { value: legno ? 1 : !suolo ? 0 : /^terra/.test(mat.name) ? 3 : 2 };
      sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vPosMondo;\nvarying vec3 vNormaleMuro;')
        .replace('#include <project_vertex>', '#include <project_vertex>\nvPosMondo = (modelMatrix * vec4(transformed, 1.0)).xyz;\nvNormaleMuro = mat3(modelMatrix) * objectNormal;');
      sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nuniform float uTipoBase;\nvarying vec3 vPosMondo;\nvarying vec3 vNormaleMuro;\n' + BASE_GLSL)
        .replace('#include <map_fragment>', `#include <map_fragment>
        if (uTipoBase > 1.5) diffuseColor.rgb = baseStrada(diffuseColor.rgb, diffuseColor.rgb, vPosMondo, uTipoBase > 2.5 ? 0.0 : 1.0);
        else if (uTipoBase > 0.5 && abs(vNormaleMuro.y) < 0.5) diffuseColor.rgb = baseParete(diffuseColor.rgb, vPosMondo, vNormaleMuro);`);
    }
    if (intonaco || pietra) {
      Object.assign(sh.uniforms, uniformiBase);
      sh.vertexShader = sh.vertexShader
        .replace('#include <common>', '#include <common>\nvarying vec3 vPosMondo;\nvarying float vDavanzale;\nvarying float vGronda;\nvarying vec3 vNormaleMuro;')
        .replace('#include <project_vertex>', '#include <project_vertex>\nvPosMondo = (modelMatrix * vec4(transformed, 1.0)).xyz;\nvDavanzale = ao.b < 0.03 ? ao.g : 0.0;\nvGronda = ao.b < 0.03 ? ao.a : 0.0;\nvNormaleMuro = mat3(modelMatrix) * objectNormal;');
      sh.fragmentShader = sh.fragmentShader
        .replace('#include <common>', '#include <common>\nvarying float vDavanzale;\nvarying float vGronda;\n' + INTONACO_GLSL + BASE_GLSL + (sassi ? SASSI_GLSL : ''))
        .replace('#include <map_fragment>', (sassi ? THREE.ShaderChunk.map_fragment.replace('texture2D( map, vMapUv )', 'sassiColore(map, vMapUv, vPosMondo)') : '#include <map_fragment>')
          + (intonaco ? `
        { vec2 lm = normalize(vec2(vNormaleMuro.z, -vNormaleMuro.x) + 1e-5);   // metri lungo la parete
          vec2 qm = vec2(dot(vPosMondo.xz, lm), vPosMondo.y); vec3 dp = fwidth(vPosMondo);
          float cr = abs(vNormaleMuro.y) < 0.3 ? crepa(qm, 0.6 * max(dp.y, max(dp.x, dp.z)), normalize(vNormaleMuro.xz)) : 0.0;
          diffuseColor.rgb = intonacoVissuto(diffuseColor.rgb, vPosMondo, vDavanzale, vGronda, cr); }` : `
        diffuseColor.rgb = toniLarghi(sporcoBase(diffuseColor.rgb, vPosMondo, vec3(0.12, 0.105, 0.08), 0.5), vPosMondo, vGronda, ${/^pietra_mura/.test(mat.name) ? '0.42' : '0.3'});`) + '\nif (abs(vNormaleMuro.y) < 0.5) diffuseColor.rgb = baseParete(diffuseColor.rgb, vPosMondo, vNormaleMuro);');
      if (sassi) sh.fragmentShader = sh.fragmentShader.replace('#include <normal_fragment_maps>',
        THREE.ShaderChunk.normal_fragment_maps.replaceAll('texture2D( normalMap, vNormalMapUv )', 'sassiNormale(normalMap, vNormalMapUv)'));
    }
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying float vAO;\nuniform float uForzaAO;\nuniform float uAODiretta;\nuniform float uMostraAO;\nuniform float uLuceMinima;')
      .replace('#include <dithering_fragment>', '#include <dithering_fragment>\nif (uMostraAO > 0.5) gl_FragColor = vec4(vec3(vAO), 1.0);')
      .replace('#include <aomap_fragment>', `#include <aomap_fragment>
        { float a = mix(1.0, max(vAO, 0.4), uForzaAO);
          reflectedLight.indirectDiffuse *= a; reflectedLight.indirectSpecular *= a;
          reflectedLight.directDiffuse *= mix(1.0, a, uAODiretta);
          reflectedLight.indirectDiffuse += diffuseColor.rgb * uLuceMinima; }   // niente nero pieno in ombra`);
  };
  mat.customProgramCacheKey = () => (vetro ? 'conAO_vetro' : intonaco ? 'conAO_intonaco' : sassi ? (/^pietra_mura/.test(mat.name) ? 'conAO_mura' : 'conAO_sassi') : pietra ? 'conAO_pietra' : vento ? 'conAO_vento'
    : getto ? 'conAO_getto' : vasca ? 'conAO_vasca' : fossato ? 'conAO_fossato' : 'conAO');
  // strati di suolo a pochi cm l'uno dall'altro: il selciato delle strade vince sulla terra, la terra sul suolo
  // erboso. Il lastricato di passaggi e cortili (materiale 'lastricato', esporta_borgo.py) non ha spostamento: con
  // lo spostamento del selciato bucava il prato e i vialetti dei giardini che gli stanno sopra di pochi cm
  const n = mat.name || '';
  if (n.startsWith('selciato')) Object.assign(mat, { polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4 });
  else if (n.startsWith('terra_') && !n.startsWith('terra_erbosa')) Object.assign(mat, { polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
  mat.needsUpdate = true;
}

// acqua della fontana: i getti trasparenti e senza scrittura di profondita', la vasca scura e lucida e a una faccia
// (l'acqua e' solo il pelo, rivolto in su: vista da entrambi i lati, con la trasparenza, si sommavano strati a tratti)
function acqua(m) {
  const n = m.name || '';
  if (!n.startsWith('acqua')) return;
  if ('transmission' in m) m.transmission = 0;
  if (n.startsWith('acqua_fossato')) {   // acqua ferma del fossato: opaca, verde-bruna; increspature e cielo in conAO
    m.color.set(ACQUA_FOSSATO.colore); Object.assign(m, { transparent: false, opacity: 1, roughness: 0.1, metalness: 0, side: THREE.FrontSide });
    return;
  }
  if (n.startsWith('acqua_getto')) {
    m.color.set(0xdbeef5); Object.assign(m, { transparent: true, opacity: 0.35, depthWrite: false, roughness: 0.05 });
  } else {
    m.color.set(0x1f3a3c); Object.assign(m, { transparent: true, opacity: 0.9, roughness: 0.04, metalness: 0, side: THREE.FrontSide });
  }
}

// vetri: scuri, con un riflesso leggero e sfumato. Lisci (rugosita' 0.1 del Principled) riflettevano il cielo
// come uno specchio e a incidenza radente diventavano bianchi
// Il riflesso del cielo lo calcola conAO (VETRO): una parte del cielo dell'ambiente, VETRO.fronte guardando la finestra
// di fronte e fino a VETRO.sbieco di sbieco; rugosita' bassa perche' il cielo si legga, senza diventare uno specchio
export const VETRO = { fronte: 0.08, sbieco: 1.0, esponente: 3.0 };
// acqua del fossato: colore (sRGB), cielo riflesso di fronte / di sbieco; fango: moltiplicatore della terra del fossato
const ACQUA_FOSSATO = { colore: 0x2e3220, fronte: 0.04, sbieco: 0.6, esponente: 4.0, cielo: [0.78, 0.86, 0.66],
  fango: [0.45, 0.4, 0.34], fangoRuvido: 0.5 };   // cielo: tinta del riflesso (verde-bruno: l'acqua non diventa azzurra)   // raddoppiato; di sbieco al massimo il cielo intero
function vetri(m) {
  if (!(m.name || '').startsWith('vetro')) return;
  m.color.setRGB(0.012, 0.016, 0.02); Object.assign(m, { roughness: 0.1, metalness: 0, envMapIntensity: 1.0 });
}

// legni molto scuri (albedo media 0.04-0.06 contro 0.3 della pietra): senza la luce rimbalzata di Cycles in ombra
// diventano neri. Il colore del materiale moltiplica la texture: li porto verso 0.09-0.1, come legno vecchio
export const SCHIARISCI = { tavole_web: 2.4, assi_web: 1.7, vimini_web: 1.4, imposte_blu_web: 1.6,
  imposte_rosse_web: 1.6, imposte_verdi_web: 1.6 };
function schiarisci(m) {
  const k = SCHIARISCI[m.name]; if (k) m.color.multiplyScalar(k);
  if (m.name.startsWith('fango')) { m.color.setRGB(...ACQUA_FOSSATO.fango); m.roughness = ACQUA_FOSSATO.fangoRuvido; }   // terra bagnata
}

// fondo delle aperture (botteghe, rimesse): tavole scure con un filo di luce propria, leggibili anche in ombra;
// brace del forno: luce propria
const BRACE_FORNO = 1.6;
function interni(m) {
  if (m.name.startsWith('interno_buio') && m.map) {
    m.emissiveMap = m.map; m.emissive.setRGB(1, 0.9, 0.8); m.emissiveIntensity = 0.45;
  } else if (m.name.startsWith('brace_forno') && m.map) {   // le crepe dell'immagine fanno luce
    m.emissiveMap = m.map; m.emissive.setRGB(1, 0.85, 0.7); m.emissiveIntensity = BRACE_FORNO;
  }
}

// filtro anisotropico (main.js lo imposta secondo la qualita'): senza, tetti e strade visti di sbieco si
// sfocavano nel colore medio della texture (la paglia sembrava senza texture)
export const opzioniTexture = { anisotropia: 1 };

// Caricamento a pezzi (livello telefono, main.js imposta cedi = true): fra un pezzo di lavoro e l'altro (una mesh,
// una tessera, un gruppo) si lascia respirare il browser appena passati 'budget' ms, cosi' la barra avanza e la pagina
// non resta ferma per secondi; le collisioni (BVH) si costruiscono in un worker e la decodifica meshopt in altri due.
// Con cedi = false (gli altri livelli) il lavoro resta tutto di seguito come prima: stesso risultato, stesso ordine.
export const opzioniCaricamento = { cedi: false, budget: 12 };
let ultimaPausa = 0;
export function pausa(forzata = false) {
  if (!opzioniCaricamento.cedi) return null;
  if (!forzata && performance.now() - ultimaPausa < opzioniCaricamento.budget) return null;
  return new Promise((ok) => setTimeout(() => { ultimaPausa = performance.now(); ok(); }, 0));
}
let lavoratoreBVH = null, codaBVH = Promise.resolve();
function bvhNelWorker(geo) {   // un lavoro alla volta (il worker ne accetta uno solo)
  lavoratoreBVH = lavoratoreBVH || new GenerateMeshBVHWorker();
  const fatto = codaBVH.then(() => lavoratoreBVH.generate(geo));
  codaBVH = fatto.catch(() => {});
  return fatto;
}
const textureCondivise = new Map();
function condividiTexture(mat) {
  for (const k of ['map', 'normalMap', 'roughnessMap', 'metalnessMap', 'emissiveMap']) {
    const t = mat[k];
    if (!t || !t.image) continue;
    const gia = textureCondivise.get(t.image);
    if (gia && gia !== t) { mat[k] = gia; t.dispose(); }
    else { textureCondivise.set(t.image, t); t.anisotropy = opzioniTexture.anisotropia; t.needsUpdate = true; }
  }
}

// geometria in metri per le collisioni (le posizioni meshopt sono quantizzate: si applica matrixWorld)
// acqua del fossato e canne: si vedono ma non fermano il giocatore (nel fossato si cammina sul fondo, rallentati:
// giocatore.js, ACQUA_FOSSATO); restano fuori dalla tinta unita per tenere il nome del materiale
export const NON_SOLIDI = /^(acqua_fossato|canne|merci_(vicino|lontano|orto))/;   // merce: i banchi sotto restano solidi
// superfici dei passi (suoni.js): il materiale del triangolo sotto i piedi decide il suono. Ogni geometria di
// collisione ricorda dove comincia ogni pezzo unito (primo vertice) e il suo materiale: la BVH riordina i triangoli
// ma non i vertici, e posizioni e indici restano quelli di prima (pochi KB in piu' invece di un codice per vertice)
const MATERIALI_COLLISIONE = [];
const _raggioSotto = new THREE.Ray(new THREE.Vector3(), new THREE.Vector3(0, -1, 0));
// materiale -> superficie (il primo che combacia); quelli non elencati non fanno passi (null)
export const SUPERFICI = [
  [/^(selciato|lastricato|pietra_|mattoni|intonaco_|coppi|ardesia|terracotta|ferro|merci|brace_forno|argilla_)/, 'pietra'],
  [/^(assi|tavole|legno_|imposte_|insegna_legno|vimini)/, 'legno'],
  [/^(terra_web|terra_fossato|fango)/, 'terra'],
  [/^terra_erbosa/, 'terra_erbosa'],   // passi misti terra ed erba (suoni.js, PASSI.misti)
  [/^(prato|foglie|fieno|paglia|cavolo|zucca)/, 'erba'],
  [/^acqua_web/, 'acqua'],   // abbeveratoi e vasche (il fossato si riconosce dalla quota dei piedi)
];
const cacheSuperfici = new Map();
function superficieDi(nome) {
  if (!cacheSuperfici.has(nome)) cacheSuperfici.set(nome, SUPERFICI.find(([re]) => re.test(nome))?.[1] ?? null);
  return cacheSuperfici.get(nome);
}
// prove: area dei triangoli rivolti in su (normale y > 0,7) per materiale, con la superficie assegnata
export function areeCalpestabili(collisori) {
  const aree = new Map(), a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
  for (const geo of collisori) {
    const pos = geo.attributes.position.array, idx = geo.index.array, { inizi, materiali } = geo.userData.parti;
    for (let t = 0; t < idx.length; t += 3) {
      const i = idx[t], j = idx[t + 1], k = idx[t + 2];
      a.fromArray(pos, 3 * i); b.fromArray(pos, 3 * j).sub(a); c.fromArray(pos, 3 * k).sub(a); b.cross(c);
      const l = b.length(); if (l < 1e-9 || b.y / l < 0.7) continue;
      let lo = 0, hi = inizi.length - 1;
      while (lo < hi) { const m = (lo + hi + 1) >> 1; if (inizi[m] <= i) lo = m; else hi = m - 1; }
      const nome = MATERIALI_COLLISIONE[materiali[lo]];
      aree.set(nome, (aree.get(nome) || 0) + l / 2);
    }
  }
  return [...aree].sort((x, y) => y[1] - x[1]).map(([nome, m2]) => ({ nome, m2: Math.round(m2), superficie: superficieDi(nome) }));
}   // nomi dei materiali, comuni a tutte le zone
const idMateriale = (nome) => { const i = MATERIALI_COLLISIONE.indexOf(nome); return i >= 0 ? i : MATERIALI_COLLISIONE.push(nome) - 1; };
async function geometriaCollisione(radice) {
  const parti = [], mesh = [];
  radice.updateMatrixWorld(true);
  radice.traverse((o) => { if (o.isMesh && !NON_SOLIDI.test(o.material?.name || '')) mesh.push(o); });
  for (const o of mesh) {
    await pausa();
    const pos = o.geometry.attributes.position, arr = new Float32Array(pos.count * 3);
    for (let i = 0; i < pos.count; i++) { arr[3 * i] = pos.getX(i); arr[3 * i + 1] = pos.getY(i); arr[3 * i + 2] = pos.getZ(i); }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(arr, 3));
    if (o.geometry.index) g.setIndex(o.geometry.index.clone());
    g.applyMatrix4(o.matrixWorld);
    parti.push(g);
  }
  const inizi = new Uint32Array(parti.length), materiali = new Uint16Array(parti.length);
  for (let i = 0, v = 0; i < parti.length; v += parti[i].attributes.position.count, i++) {
    inizi[i] = v; materiali[i] = idMateriale(mesh[i].material?.name || '');
  }
  await pausa();
  const geo = mergeGeometries(parti, false);
  geo.userData.parti = { inizi, materiali };
  await pausa();
  geo.boundsTree = opzioniCaricamento.cedi ? await bvhNelWorker(geo) : new MeshBVH(geo);
  geo.computeBoundingBox();
  return geo;
}

// Nel file ogni zona e' divisa in riquadri di 25 m, cosi' la quantizzazione delle posizioni resta precisa.
// Qui i riquadri si riuniscono (posizioni gia' decodificate in metri, in float) per materiale e per quadrante della
// citta': quando arriva una zona per materiale e quadrante della zona; quando le zone sono tutte caricate
// (finalizza) per materiale e quadrante dell'intera citta'. Pochi oggetti grandi = poche draw call; i quadranti
// permettono alla camera e alle ombre di scartare la parte di citta' che non vedono.
const CENTRO_CITTA = { x: 11, z: 0 };                 // (Blender x = 11, y = 0)
const quadrante = (x, z) => (x < CENTRO_CITTA.x ? 0 : 1) + (z < CENTRO_CITTA.z ? 0 : 2);
// Livello telefono (riquadro > 0): al posto dei 4 quadranti, riquadri di 'riquadro' m su una griglia fissa con
// l'origine nella fontana (Blender x, y = 0, 0), la stessa dei riquadri da 25 m dell'esportatore (LATO_RIQUADRO in
// esporta_borgo.py): con un lato multiplo di 25 ogni riquadro dell'esportatore cade in uno solo dei nostri. La griglia
// non ha confini ne' un centro della citta': zone nuove (citta' piu' grande) aggiungono solo riquadri. Chiave
// "r<colonna>_<riga>" in coordinate Blender (colonna verso est, riga verso nord); la campagna resta 'c'.
const chiaveRiquadro = (x, z, lato) => `r${Math.floor(x / lato)}_${Math.floor(-z / lato)}`;
// suolo e minuterie non proiettano ombre utili: meno lavoro per la mappa delle ombre
// (stendardi, tende e teli fanno ombra: si muove con loro, vedi materialeProfonditaVento)
const SENZA_OMBRA = ['selciato', 'lastricato', 'terra', 'prato', 'vetro', 'interno_buio', 'acqua', 'fiori_', 'mela', 'arancia',
  'limone', 'cavolo', 'pane', 'formaggio', 'zucca', 'uva'];
const fasombra = (mat) => !SENZA_OMBRA.some((p) => (mat.name || '').startsWith(p));

function aFloat(attr, m3, normale) {
  const n = attr.count, k = attr.itemSize, out = new Float32Array(n * k), v = new THREE.Vector3();
  for (let i = 0; i < n; i++) {
    if (m3) {
      v.set(attr.getX(i), attr.getY(i), attr.getZ(i)).applyMatrix3(m3);
      if (normale) v.normalize();
      out[k * i] = v.x; out[k * i + 1] = v.y; out[k * i + 2] = v.z;
    } else for (let j = 0; j < k; j++) out[k * i + j] = attr.getComponent(i, j);
  }
  return new THREE.BufferAttribute(out, k);
}

// unisce geometrie gia' in float e in coordinate del mondo; un attributo che manca in una parte (per esempio le UV
// delle corde nate da curve) viene riempito invece di essere scartato per tutte
function unisci(geos) {
  const forme = new Map();
  for (const g of geos) for (const [a, at] of Object.entries(g.attributes)) if (!forme.has(a)) forme.set(a, at.itemSize);
  for (const g of geos) {
    for (const [a, k] of forme) {
      if (g.attributes[a]) continue;
      const arr = new Float32Array(g.attributes.position.count * k); if (a === 'ao') arr.fill(1);
      g.setAttribute(a, new THREE.BufferAttribute(arr, k));
    }
    if (!g.index) g.setIndex([...Array(g.attributes.position.count).keys()]);
  }
  return mergeGeometries(geos, false);
}

// i materiali a tinta unita (fiori, frutta, foglie, festoni, ferro...) diventano uno solo: il colore passa nei
// vertici. Restano a parte vetro (lucido), brace (emette luce) e acqua (trasparente).
let tintaUnita = null;
function materialeTintaUnita() {
  if (!tintaUnita) {
    tintaUnita = new THREE.MeshStandardMaterial({ name: 'tinta_unita', roughness: 0.7, metalness: 0 });
    conAO(tintaUnita); tintaUnita.vertexColors = true;   // conAO li spegne: qui il colore viene proprio dai vertici
  }
  return tintaUnita;
}
const aTintaUnita = (m) => !m.map && !m.normalMap && !m.transparent && !m.emissiveMap && m.emissive.getHex() === 0 &&
  !(m.name || '').startsWith('vetro') && !NON_SOLIDI.test(m.name || '') && m.color;

// Ombre "a tessere": le mesh della citta' sono riunite per materiale e quadrante (poche draw call), ma cosi' ogni cascata
// delle ombre del sole (src/ombre.js) disegnava quasi tutto il borgo anche quando copre 30 m. I materiali fermi e opachi
// fanno ombra con copie della sola geometria riunite per TESSERA_OMBRE m (tutti i materiali insieme, una mesh per
// tessera e lato): ogni cascata disegna solo le tessere che tocca. Il gruppo citta.ombre e' visibile solo mentre si
// disegnano le mappe delle ombre (main.js). Le tele col vento restano mesh normali (si piegano anche nell'ombra).
const TESSERA_OMBRE = 25;
const ombraTessere = (mat) => fasombra(mat) && !mat.transparent && !mat.alphaTest;
// il vento c'e' solo dove l'attributo ao porta un tipo di tela (canale B = tipo / 8, 1-6): il resto della tinta unita
// (frutta, fiori, ferri...) e' fermo e va nelle tessere
function ventosa(g) {
  const ao = g.attributes.ao; if (!ao || ao.itemSize < 4) return false;
  for (let i = 0; i < ao.count; i++) { const t = ao.getZ(i); if (t > 0.06 && t < 0.9) return true; }
  return false;
}
const matOmbra = {};   // lato -> materiale (solo per side/shadowSide: la profondita' la scrive MeshDepthMaterial)
function materialeOmbra(mat) {
  const k = mat.side + '|' + mat.shadowSide;
  return matOmbra[k] || (matOmbra[k] = new THREE.MeshBasicMaterial({ side: mat.side, shadowSide: mat.shadowSide }));
}

function nuovaMesh(geo, mat, nome, tessere = false) {
  const mesh = new THREE.Mesh(geo, mat);
  mesh.castShadow = fasombra(mat) && !tessere; mesh.receiveShadow = true; mesh.name = nome;
  mesh.userData.tessere = tessere;   // l'ombra la fanno le copie in citta.ombre
  if (mat.userData.vento) mesh.customDepthMaterial = materialeProfonditaVento();
  return mesh;
}

// Merce del mercato (materiali merci_vicino, merci_lontano, merci_pezzi): una mesh sola, quindi una draw call, per tutti
// i banchi della piazza. L'indice si ricompone quando cambia il banco vicino: i banchi entro MERCE_VICINO m usano i pezzi
// interi, gli altri la versione semplice; tornando indietro si aspetta MERCE_ISTERESI m in piu' (niente sfarfallio).
const MERCE_VICINO = 3.1, MERCE_ISTERESI = 0.5, MERCE_PIAZZA = 22, MERCE_OMBRA_MIN = 0.036;
const tipoMerce = (nome) => (/^merci_(vicino|lontano|pezzi|orto_lontano|orto|botteghe_vicino|botteghe)/.exec(nome || '') || [])[1];
// Orti: stesso sistema, un'altra mesh (foglie a due facce). Le piante si scelgono a gruppi (celle di ORTO_CELLA m) entro
// ORTO_VICINO m; oltre ORTO_VISTA m dagli orti (dietro le case, piante alte 30 cm) non si disegna niente.
// Botteghe di Via Maestra: insegne e fondi ('pezzi') si disegnano entro BOTTEGHE_LONTANE m, la merce solo entro
// BOTTEGA_VISTA m (oltre, guardando lungo la via, l'interno degli archi e' nascosto dal muro). L'ombra la fanno solo i
// triangoli lunghi almeno BOTTEGA_OMBRA_MIN m: bracci, figure e pezzi grandi.
const BOTTEGA_VISTA = 14, BOTTEGHE_LONTANE = 110, BOTTEGA_OMBRA_MIN = 0.2;
const ORTO_CELLA = 2, ORTO_VICINO = 3.8, ORTO_VISTA = 45;
class MercePiazza {
  // centri = banchi (o piante) come [x, y, z]; gruppo = per ogni centro il numero del suo gruppo (cambiano insieme)
  constructor(geos, mat, centri, { nome = 'mercato', raggio = MERCE_VICINO, gruppo = centri.map((_, k) => k), vista = 0, ombraDa = null, ombraMin = MERCE_OMBRA_MIN } = {}) {
    const banchi = []; this.raggio = raggio; this.vista = vista;
    centri.forEach((c, k) => (banchi[gruppo[k]] = banchi[gruppo[k]] || []).push(c));   // centro del gruppo: media
    banchi.forEach((l, k) => { banchi[k] = [0, 1, 2].map((i) => l.reduce((s, c) => s + c[i], 0) / l.length); });
    const g = unisci(geos.map((x) => x.g)), ind = g.index.array, pos = g.attributes.position.array;
    this.banchi = banchi.map(([x, , z]) => ({ x, z, vicino: false }));
    const liste = { pezzi: [], vicino: banchi.map(() => []), lontano: banchi.map(() => []) };
    let i = 0;
    for (const { g: src, tipo } of geos) {
      for (const fine = i + src.index.count; i < fine; i += 3) {
        const a = ind[i], b = ind[i + 1], c = ind[i + 2];
        if (tipo === 'pezzi') { liste.pezzi.push(a, b, c); continue; }
        const x = pos[3 * a], z = pos[3 * a + 2]; let k = 0, m = Infinity;
        for (let j = 0; j < centri.length; j++) { const q = centri[j], dx = q[0] - x, dz = q[2] - z, d = dx * dx + dz * dz; if (d < m) { m = d; k = gruppo[j]; } }
        liste[tipo][k].push(a, b, c);
      }
    }
    this.liste = { pezzi: Uint32Array.from(liste.pezzi), vicino: liste.vicino.map((l) => Uint32Array.from(l)), lontano: liste.lontano.map((l) => Uint32Array.from(l)) };
    const tetto = this.liste.pezzi.length + banchi.reduce((s, _, k) => s + Math.max(liste.vicino[k].length, liste.lontano[k].length), 0);
    g.setIndex(new THREE.BufferAttribute(new Uint32Array(tetto), 1)); g.index.setUsage(THREE.DynamicDrawUsage);
    g.computeBoundingSphere(); g.computeBoundingBox();
    this.mesh = nuovaMesh(g, mat, `citta:${nome}:merci_pezzi`); this.mesh.userData.quadrante = 'c'; this.mesh.castShadow = false; this.componi();
    // ombre: sempre la versione semplice (copia di soli punti e indici, disegnata solo nelle mappe delle ombre)
    // senza i triangoli minuscoli (acini, castagne): stanno in ceste e casse che l'ombra la fanno gia'
    const lato = (a, b) => Math.hypot(pos[3 * a] - pos[3 * b], pos[3 * a + 1] - pos[3 * b + 1], pos[3 * a + 2] - pos[3 * b + 2]), ombre = [];
    for (const l of ombraDa ? [liste.pezzi, ...liste[ombraDa]] : liste.lontano) for (let j = 0; j < l.length; j += 3) {
      if (Math.max(lato(l[j], l[j + 1]), lato(l[j + 1], l[j + 2]), lato(l[j + 2], l[j])) > ombraMin) ombre.push(l[j], l[j + 1], l[j + 2]);
    }
    const go = new THREE.BufferGeometry(); go.setAttribute('position', g.attributes.position); go.setIndex(ombre); go.boundingSphere = g.boundingSphere;
    this.ombra = new THREE.Mesh(go, materialeOmbra(mat)); this.ombra.name = 'ombra:' + nome; this.ombra.castShadow = true; this.ombra.raycast = () => {};
  }
  componi() {
    const ind = this.mesh.geometry.index; let n = 0;
    const metti = (l) => { ind.array.set(l, n); n += l.length; };
    metti(this.liste.pezzi);
    this.banchi.forEach((b, k) => metti(b.vicino ? this.liste.vicino[k] : this.liste.lontano[k]));
    ind.needsUpdate = true; this.mesh.geometry.setDrawRange(0, n);
  }
  aggiorna(p) {
    let cambia = false, minima = Infinity;
    for (const b of this.banchi) {
      const d = Math.hypot(p.x - b.x, p.z - b.z); minima = Math.min(minima, d);
      const v = d < this.raggio + (b.vicino ? MERCE_ISTERESI : 0);
      if (v !== b.vicino) { b.vicino = v; cambia = true; }
    }
    if (this.vista) this.mesh.visible = this.ombra.visible = minima < this.vista;
    if (cambia) this.componi();
    return cambia;
  }
}

async function unisciZona(radice, nomeZona, ombre, riquadro = 0) {
  radice.updateMatrixWorld(true);
  const gruppi = new Map(), mNor = new THREE.Matrix3(), c = new THREE.Vector3(), mesh = [], merce = [];
  radice.traverse((o) => { if (o.isMesh) mesh.push(o); });
  for (const o of mesh) {
    await pausa();
    const src = o.geometry, g = new THREE.BufferGeometry();
    mNor.getNormalMatrix(o.matrixWorld);
    g.setAttribute('position', aFloat(src.attributes.position)); g.applyMatrix4(o.matrixWorld);   // prima, da sola
    for (const a of Object.keys(src.attributes)) {
      if (a === 'position' || a === 'tangent') continue;
      g.setAttribute(a, a === 'normal' ? aFloat(src.attributes.normal, mNor, true) : aFloat(src.attributes[a]));
    }
    if (src.index) g.setIndex(new THREE.BufferAttribute(Uint32Array.from(src.index.array), 1));
    src.dispose();
    g.computeBoundingBox(); g.boundingBox.getCenter(c);
    const q = o.name.includes('campagna') ? 'c' : riquadro > 0 ? chiaveRiquadro(c.x, c.z, riquadro) : quadrante(c.x, c.z);
    let mat = o.material;
    const tipo = tipoMerce(mat.name);
    if (tipo && (tipo !== 'pezzi' || Math.hypot(c.x, c.z) < MERCE_PIAZZA)) {   // merce della piazza: vedi MercePiazza
      if (!g.index) g.setIndex([...Array(g.attributes.position.count).keys()]);
      merce.push({ g, tipo, mat }); continue;
    }
    if (aTintaUnita(mat)) {
      const n = g.attributes.position.count, col = new Float32Array(n * 3);
      for (let i = 0; i < n; i++) { col[3 * i] = mat.color.r; col[3 * i + 1] = mat.color.g; col[3 * i + 2] = mat.color.b; }
      g.setAttribute('color', new THREE.BufferAttribute(col, 3));
      mat = materialeTintaUnita();
    }
    const tessere = ombraTessere(mat) && !(mat.userData.vento && ventosa(g));
    const k = mat.uuid + '|' + q + (tessere ? '|t' : '');
    (gruppi.get(k) || gruppi.set(k, { mat, q, tessere, geos: [] }).get(k)).geos.push(g);
    if (tessere) {   // copia per le ombre a tessere (solo posizioni e indici)
      const mo = materialeOmbra(mat);
      const kt = `${Math.floor(c.x / TESSERA_OMBRE)}_${Math.floor(c.z / TESSERA_OMBRE)}|${mo.uuid}`;
      const go = new THREE.BufferGeometry();
      go.setAttribute('position', g.attributes.position);
      go.setIndex(g.index || [...Array(g.attributes.position.count).keys()]);
      (ombre.get(kt) || ombre.set(kt, { mo, geos: [] }).get(kt)).geos.push(go);
    }
  }
  const gruppo = new THREE.Group(); gruppo.name = nomeZona; gruppo.userData.merce = merce;
  for (const { mat, q, tessere, geos } of gruppi.values()) {
    await pausa();
    const m = nuovaMesh(unisci(geos), mat, `${nomeZona}:${q}:${mat.name}`, tessere);
    m.userData.quadrante = q; gruppo.add(m);
    geos.forEach((g) => g.dispose());
  }
  return gruppo;
}

// un file che manca (404) da' un errore chiaro, non "Unexpected token <" dalla pagina d'errore del server
export async function leggiJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`file non trovato (${r.status}): ${url}`);
  return r.json();
}

export class Citta {
  // riquadro: lato in m dei riquadri della citta' (0 = i 4 quadranti), vedi chiaveRiquadro
  constructor(scena, base, texRidotte, riquadro = 0) { this.texRidotte = texRidotte;
    this.riquadro = riquadro; this.riquadri = [];
    this.ombre = new THREE.Group(); this.ombre.name = 'ombre_tessere'; this.ombre.visible = false; scena.add(this.ombre);
    this.scena = scena; this.base = base; this.collisori = []; this.zoneCaricate = 0; this.gruppiZone = [];
    this.materiali = new Map(); this.alberi = new Map(); this.matChioma = {}; this.distanzaAlberi = 0; this.alberiVicini = 0;
    const gestore = new THREE.LoadingManager();
    if (texRidotte) gestore.setURLModifier((u) => u.replace('/tex/', '/tex512/'));
    this.loader = new GLTFLoader(gestore); this.loader.setMeshoptDecoder(MeshoptDecoder);
    if (opzioniCaricamento.cedi) MeshoptDecoder.useWorkers(2);   // decodifica fuori dal thread della pagina
  }

  async dati() {
    this.info = await leggiJSON(this.base + 'citta.json');
    const ins = this.info.insegne?.[0];   // insegna della locanda: perno e asse del pendolo (esporta_borgo.py)
    if (ins) { uniformiVento.uInsPerno.value.fromArray(ins.perno); uniformiVento.uInsAsse.value.fromArray(ins.asse).normalize(); }
    return this.info;
  }

  async caricaZona(z, suProgresso) {
    const gltf = await new Promise((ok, ko) => this.loader.load(this.base + z.file, ok,
      (e) => { if (e.total && suProgresso) suProgresso(e.loaded / e.total); }, ko));
    await pausa();
    gltf.scene.traverse((o) => {
      if (!o.isMesh) return;
      const g = o.geometry;
      if (g.attributes.color) { g.setAttribute('ao', g.attributes.color); g.deleteAttribute('color'); }
      else g.setAttribute('ao', new THREE.BufferAttribute(new Float32Array(g.attributes.position.count * 4).fill(1), 4));
      // ogni file crea le sue copie dei materiali: una sola istanza per nome, cosi' le zone si possono riunire
      const unico = this.materiali.get(o.material.name);
      if (unico) { if (unico !== o.material) { o.material.dispose(); o.material = unico; } return; }   // gia' preparato
      this.materiali.set(o.material.name, o.material);
      condividiTexture(o.material); acqua(o.material); vetri(o.material); schiarisci(o.material); interni(o.material); conAO(o.material);
    });
    const tessere = new Map();
    const zona = await unisciZona(gltf.scene, z.nome, tessere, this.riquadro);
    for (const [k, { mo, geos }] of tessere) {
      await pausa();
      const m = new THREE.Mesh(geos.length > 1 ? mergeGeometries(geos, false) : geos[0], mo);
      m.castShadow = true; m.receiveShadow = false; m.name = `ombra:${z.nome}:${k.split('|')[0]}`; m.raycast = () => {};
      m.geometry.computeBoundingSphere(); this.ombre.add(m);
    }
    this.scena.add(zona); this.gruppiZone.push(zona);
    this.collisori.push(await geometriaCollisione(zona));
    this.zoneCaricate++;
    return zona;
  }

  // a zone tutte caricate: una mesh per materiale e quadrante per l'intera citta'
  async finalizza() {
    const gruppi = new Map();
    for (const zona of this.gruppiZone) for (const m of zona.children) {
      const t = m.userData.tessere, k = m.material.uuid + '|' + m.userData.quadrante + (t ? '|t' : '');
      (gruppi.get(k) || gruppi.set(k, { mat: m.material, q: m.userData.quadrante, t, meshes: [] }).get(k)).meshes.push(m);
    }
    const citta = new THREE.Group(); citta.name = 'citta';
    for (const { mat, q, t, meshes } of gruppi.values()) {
      await pausa();
      const geo = meshes.length === 1 ? meshes[0].geometry : unisci(meshes.map((m) => m.geometry));
      const m = nuovaMesh(geo, mat, `citta:${q}:${mat.name}`, t); m.userData.quadrante = q; citta.add(m);
      if (meshes.length > 1) meshes.forEach((m) => m.geometry.dispose());
    }
    const tutta = this.gruppiZone.flatMap((z) => z.userData.merce || []), merce = tutta.filter((m) => !/^(orto|botteghe)/.test(m.tipo));
    const botteghe = tutta.filter((m) => m.tipo.startsWith('botteghe')).map((m) => ({ ...m, tipo: m.tipo === 'botteghe' ? 'pezzi' : 'vicino' }));
    const piante = tutta.filter((m) => m.tipo.startsWith('orto')).map((m) => ({ ...m, tipo: m.tipo === 'orto' ? 'vicino' : 'lontano' }));
    if (piante.length && this.info.orti?.length) {
      const celle = new Map(), gruppo = this.info.orti.map(([x, z]) => { const k = Math.floor(x / ORTO_CELLA) + '|' + Math.floor(z / ORTO_CELLA); if (!celle.has(k)) celle.set(k, celle.size); return celle.get(k); });
      this.orti = new MercePiazza(piante, piante[0].mat, this.info.orti.map(([x, z]) => [x, 0, z]), { nome: 'orti', raggio: ORTO_VICINO, gruppo, vista: ORTO_VISTA });
      citta.add(this.orti.mesh); this.ombre.add(this.orti.ombra); piante.forEach(({ g }) => g.dispose());
    }
    if (botteghe.length && this.info.botteghe?.length) {
      this.botteghe = new MercePiazza(botteghe, botteghe[0].mat, this.info.botteghe, { nome: 'botteghe', raggio: BOTTEGA_VISTA, vista: BOTTEGHE_LONTANE, ombraDa: 'vicino', ombraMin: BOTTEGA_OMBRA_MIN });
      citta.add(this.botteghe.mesh); this.ombre.add(this.botteghe.ombra); botteghe.forEach(({ g }) => g.dispose());
    }
    if (merce.length && this.info.banchi?.length) {
      this.merce = new MercePiazza(merce, merce[0].mat, this.info.banchi); citta.add(this.merce.mesh); this.ombre.add(this.merce.ombra);
      merce.forEach(({ g }) => g.dispose());
    }
    for (const zona of this.gruppiZone) this.scena.remove(zona);
    this.gruppiZone = [citta]; this.scena.add(citta);
    // riquadri (livello telefono): scatola di ogni mesh per limitaVista (le posizioni sono gia' nel mondo)
    this.riquadri = this.riquadro > 0 ? citta.children.filter((m) => m.userData.quadrante !== 'c').map((m) => {
      if (!m.geometry.boundingBox) m.geometry.computeBoundingBox();
      return { m, box: m.geometry.boundingBox };
    }) : [];
    return citta.children.length;
  }

  // nasconde i riquadri la cui scatola sta tutta oltre 'distanza' m dal punto di vista (distanza vera, in 3D): con
  // la nebbia che arriva al pieno proprio a 'distanza', spariscono quando sono gia' del colore della nebbia
  // superficie sotto i piedi (punto three): { superficie, materiale } del primo triangolo rivolto in su entro 0,6 m
  // sotto i piedi; 'acqua' con i piedi sotto il pelo del fossato; null se non c'e' niente (in volo, fuori dal borgo)
  superficieSotto(piedi) {
    if (piedi.y < PELO_FOSSATO.quota - 0.02) return { superficie: 'acqua', materiale: 'acqua_fossato' };
    _raggioSotto.origin.set(piedi.x, piedi.y + 0.25, piedi.z);
    let primo = null, geoPrimo = null;
    for (const geo of this.collisori) {
      const b = geo.boundingBox;
      if (piedi.x < b.min.x || piedi.x > b.max.x || piedi.z < b.min.z || piedi.z > b.max.z) continue;
      const hit = geo.boundsTree.raycastFirst(_raggioSotto, THREE.DoubleSide, 0, 0.85);
      if (hit && (!primo || hit.distance < primo.distance)) { primo = hit; geoPrimo = geo; }
    }
    if (!primo || primo.face.normal.y < 0.5) return null;
    const { inizi, materiali } = geoPrimo.userData.parti, v = primo.face.a;
    let lo = 0, hi = inizi.length - 1;   // ultimo pezzo che comincia prima del vertice
    while (lo < hi) { const m = (lo + hi + 1) >> 1; if (inizi[m] <= v) lo = m; else hi = m - 1; }
    const materiale = geoPrimo.userData.materialeDi?.(primo) ?? MATERIALI_COLLISIONE[materiali[lo]];
    return { superficie: superficieDi(materiale), materiale };
  }

  limitaVista(pos, distanza) {
    let visibili = 0;
    if (this.merce) this.merce.mesh.visible = Math.hypot(pos.x, pos.z) <= distanza + MERCE_PIAZZA;
    for (const { m, box } of this.riquadri) { m.visible = box.distanceToPoint(pos) <= distanza; visibili += m.visible; }
    return visibili;
  }

  // geometria gia' pronta (con boundsTree) da aggiungere agli ostacoli e al suolo: la campagna
  aggiungiCollisore(geo, materiale) {
    geo.userData.parti = { inizi: new Uint32Array([0]), materiali: new Uint16Array([idMateriale(materiale)]) }; this.collisori.push(geo);
  }

  async impostori() {
    const caricatore = new THREE.TextureLoader();
    const perVariante = new Map();
    for (const a of this.info.alberi) (perVariante.get(a.v) || perVariante.set(a.v, []).get(a.v)).push(a);
    const q = new THREE.Quaternion(), s = new THREE.Vector3(), p = new THREE.Vector3();
    const su = new THREE.Vector3(0, 1, 0);
    for (const [v, lista] of perVariante) {
      const imp = this.info.impostori[v];
      const tex = await caricatore.loadAsync(this.base + imp.file);
      tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
      // quattro piani incrociati (ogni 45 gradi) attorno al tronco, base a terra; normali "a sfera" dal centro
      // della chioma, piegate verso l'alto: un lato in luce e uno in ombra, la chioma ha volume anche da vicino
      // (i piani girano attorno alla pianta, che sta a cx dall'origine dell'istanza: alcuni cespugli sono spostati)
      const piano = new THREE.PlaneGeometry(imp.lato, imp.lato, 4, 4).translate(0, imp.base + imp.lato / 2, 0);
      const geo = mergeGeometries([0, 1, 2, 3].map((k) => piano.clone().rotateY(k * Math.PI / 4))).translate(imp.cx, 0, 0);
      const centro = new THREE.Vector3(imp.cx, imp.base + imp.lato * 0.55, 0), d = new THREE.Vector3();
      const pos = geo.attributes.position, n = geo.attributes.normal;
      for (let i = 0; i < n.count; i++) {
        d.fromBufferAttribute(pos, i).sub(centro).normalize().multiplyScalar(0.8).add(su).normalize();
        n.setXYZ(i, d.x, d.y, d.z);
      }
      // chioma gia' infittita e ravvivata dall'esportatore; al sole pieno (normali verso l'alto) diventava color
      // crema: albedo piu' bassa e normali piu' a sfera, cosi' resta verde con un lato in luce e uno in ombra
      const mat = new THREE.MeshStandardMaterial({ map: tex, color: 0xbdbdbd, alphaTest: 0.45, side: THREE.DoubleSide, roughness: 0.95 });
      mat.onBeforeCompile = (sh) => { ventoChioma(sh, imp.base, imp.lato); fogliaPiatta(sh); };
      const mesh = new THREE.InstancedMesh(geo, mat, lista.length);
      mesh.customDepthMaterial = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, map: tex, alphaTest: 0.45 });
      mesh.customDepthMaterial.onBeforeCompile = (sh) => ventoChioma(sh, imp.base, imp.lato);
      const matrici = lista.map((a) => {
        q.setFromAxisAngle(su, a.r); s.set(a.s[0], a.s[1], a.s[0]); p.fromArray(a.p);
        return new THREE.Matrix4().compose(p, q, s);
      });
      matrici.forEach((mm, i) => mesh.setMatrixAt(i, mm));
      mesh.castShadow = true; mesh.receiveShadow = false;
      mesh.name = `impostori:${v}`;
      this.scena.add(mesh);
      this.alberi.set(v, { lista, matrici, imp: mesh, veri: [], vicino: new Uint8Array(lista.length) });
    }
  }

  // alberi veri (esporta_alberi.py + npm run alberi) entro `distanza` metri dal giocatore: tronco e rami in 3D, chioma
  // di ciuffi con l'occlusione nei colori dei vertici; i cespugli con la mesh vera. Oltre restano gli impostori.
  // Da chiamare dopo impostori(); aggiornaAlberi() sposta poi ogni istanza fra le due versioni
  async alberiVeri(distanza) {
    if (!(distanza > 0)) return;
    const info = await leggiJSON(this.base + 'alberi/alberi.json');
    const caricatore = new THREE.TextureLoader(this.loader.manager);   // stesso gestore: tex512 nel preset basso
    const texture = new Map();
    const tex = (nome) => {
      if (!texture.has(nome)) texture.set(nome, caricatore.loadAsync(this.base + 'alberi/tex/' + nome).then((t) => {
        t.colorSpace = THREE.SRGBColorSpace; t.flipY = false; t.anisotropy = opzioniTexture.anisotropia; return t;
      }));
      return texture.get(nome);
    };
    for (const [v, d] of Object.entries(info.varianti)) {
      const alb = this.alberi.get(v);
      if (!alb) continue;
      const gltf = await this.loader.loadAsync(this.base + d.file);
      const meshes = [];
      gltf.scene.updateMatrixWorld(true);
      gltf.scene.traverse((o) => { if (o.isMesh) meshes.push(o); });
      for (const pt of d.parti) {
        const nome = THREE.PropertyBinding.sanitizeNodeName(pt.mesh);
        const o = meshes.find((mm) => mm.name === nome) || meshes.find((mm) => mm.name.startsWith(nome));
        if (!o) { console.warn('alberi: manca la parte', pt.mesh); continue; }
        // meshopt: posizioni quantizzate con la scala nel nodo -> attributi in float e trasformazione applicata
        const geo = inFloat(o.geometry).applyMatrix4(o.matrixWorld);
        const map = await tex(pt.tex);
        const foglie = pt.tipo === 'foglie';
        let mat;
        if (foglie) {
          // carte dei ciuffi: come gli impostori (stessa normale sui due lati, niente speculare), piu' l'occlusione
          const sp = v.replace(/_\d+$/, ''), C = CHIOMA[sp] || CHIOMA.island_tree_02;
          chiomaComeImpostore(geo, C, this.info.impostori[v]);
          mat = new THREE.MeshStandardMaterial({ map, color: new THREE.Color().setRGB(...C.tinta, THREE.LinearSRGBColorSpace),
            vertexColors: true, alphaTest: 0.45, side: THREE.DoubleSide, roughness: 0.95 });
          mat.onBeforeCompile = (sh) => { ventoChioma(sh, d.base, d.altezza); fogliaPiatta(sh); };
          this.matChioma[sp] = mat;
        } else {
          // corteccia: la stessa tinta del generatore (TINTA_CORTECCIA, letta dal materiale da esporta_alberi.py: l'olivo
          // e' grigio-bruno come negli impostori, che sono renderizzati dalla scena)
          const colore = pt.tipo === 'cespuglio' ? new THREE.Color(TINTA_CESPUGLI)
            : new THREE.Color().setRGB(...(pt.tinta || [1, 1, 1]), THREE.LinearSRGBColorSpace);
          mat = new THREE.MeshStandardMaterial({ map, color: colore,
            roughness: 0.92, side: pt.tipo === 'cespuglio' ? THREE.DoubleSide : THREE.FrontSide });
          mat.onBeforeCompile = (sh) => ventoChioma(sh, d.base, d.altezza);
        }
        const im = new THREE.InstancedMesh(geo, mat, alb.lista.length);
        im.count = 0; im.visible = false;
        im.customDepthMaterial = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking,
          ...(foglie ? { map, alphaTest: 0.45 } : {}) });
        im.customDepthMaterial.onBeforeCompile = (sh) => ventoChioma(sh, d.base, d.altezza);
        im.castShadow = true; im.receiveShadow = !foglie;
        im.name = `alberi:${v}:${pt.tipo}`;
        this.scena.add(im); alb.veri.push(im);
      }
      gltf.scene.traverse((o) => { if (o.isMesh) o.geometry.dispose(); });
    }
    this.distanzaAlberi = distanza;
    this.tAlberi = 1;   // primo aggiornamento subito
  }

  // ogni 0,1 s: entro la distanza l'albero vero, oltre l'impostore (3 m di isteresi: niente sfarfallio sul confine)
  aggiornaAlberi(pos, dt) {
    if (!this.distanzaAlberi) return;
    this.tAlberi += dt;
    if (this.tAlberi < 0.1) return;
    this.tAlberi = 0;
    const D = this.distanzaAlberi, D2 = D * D, Dfuori2 = (D + 3) * (D + 3);
    let vicini = 0;
    for (const alb of this.alberi.values()) {
      if (!alb.veri.length) continue;
      let cambiato = false;
      for (let i = 0; i < alb.lista.length; i++) {
        const a = alb.lista[i].p, dx = a[0] - pos.x, dz = a[2] - pos.z, d2 = dx * dx + dz * dz;
        const ora = alb.vicino[i] ? d2 < Dfuori2 : d2 < D2;
        if (ora !== (alb.vicino[i] === 1)) { alb.vicino[i] = ora ? 1 : 0; cambiato = true; }
      }
      let nv = 0, nl = 0;
      if (cambiato) {
        for (let i = 0; i < alb.lista.length; i++) {
          if (alb.vicino[i]) { for (const mm of alb.veri) mm.setMatrixAt(nv, alb.matrici[i]); nv++; }
          else alb.imp.setMatrixAt(nl++, alb.matrici[i]);
        }
        alb.imp.count = nl;
        for (const mm of alb.veri) { mm.count = nv; mm.visible = nv > 0; }   // a zero istanze three preparerebbe comunque lo shader
        for (const mm of [alb.imp, ...alb.veri]) { mm.instanceMatrix.needsUpdate = true; mm.computeBoundingSphere(); }
      }
      vicini += alb.veri[0].count;
    }
    this.alberiVicini = vicini;
  }
}

// chiome vere, tarate sugli impostori che le sostituiscono oltre la distanza del preset: l'albero non deve cambiare
// colore avvicinandosi. L'impostore e' un render con il sole (luce gia' nell'immagine), l'atlante dei ciuffi e' il solo
// colore delle foglie: la tinta (lineare, moltiplica la texture) e' misurata, stessa vista con l'uno e con l'altro,
// colore medio dei pixel della chioma uguale (anteprime/alberi/taratura_*). su: quanto le normali "a sfera" si piegano
// verso l'alto (1 = come gli impostori; meno = lato in ombra piu' scuro, piu' volume). ao: occlusione dei vertici
// riportata in [ao, 1]
const CHIOMA = {
  // misurate il 2026-11-03 (strumenti/scatta_chiome.js + misura_chiome.mjs, 4 viste al sole e in controluce): colore
  // medio entro il 5% per canale, luminanza del lato in luce e in ombra uguale -> su resta 1 come negli impostori
  island_tree_02: { tinta: [0.563, 0.736, 1.375], su: 1.0, ao: 0.55 },
  jacaranda_tree: { tinta: [0.53, 0.762, 0.81], su: 1.0, ao: 0.55 },
};
const TINTA_CESPUGLI = 0xd8d8d8;

// foglie al vento, appena percettibili: la chioma ondeggia di pochi centimetri (nulla alla base, al massimo in cima)
// nel verso del vento, con un tremolio fine; fase diversa per ogni albero. Uguale nell'ombra, negli impostori e negli
// alberi veri (stessa formula: il passaggio dall'uno all'altro non si vede). base e lato in unita' del modello
export function ventoChioma(sh, base, lato) {
  Object.assign(sh.uniforms, uniformiVento);
  sh.uniforms.uBase = { value: base }; sh.uniforms.uLato = { value: lato };
  sh.vertexShader = sh.vertexShader
    .replace('#include <common>', '#include <common>\nuniform float uBase; uniform float uLato;\n' + VENTO_GLSL)
    .replace('#include <begin_vertex>', `#include <begin_vertex>
      if (uFoglie > 0.0) {
        vec3 b = (modelMatrix * instanceMatrix[3]).xyz;
        float h = clamp((position.y - uBase) / uLato, 0.0, 1.0), w = h * h * uVento * uFoglie;
        vec3 dl = normalize(transpose(mat3(instanceMatrix)) * vec3(uVentoDir.x, 0.0, uVentoDir.y));
        transformed += dl * w * ${f(VENTO.foglie.chioma)} * (0.45 * raffica(b) + 0.55 * sin(uTempo * 1.6 + b.x * 0.37 + b.z * 0.23));
        transformed.xz += w * ${f(VENTO.foglie.tremolio)} * vec2(sin(uTempo * 3.3 + position.x * 2.9 + position.y * 2.1 + b.z),
                                           cos(uTempo * 2.9 + position.y * 2.6 + b.x));
      }`);
}

// stessa normale davanti e dietro: con DoubleSide three la capovolge sul retro e mezza chioma finiva in ombra.
// Niente riflesso speculare: su un piano al sole o in controluce copriva le foglie con un velo color crema
export function fogliaPiatta(sh) {
  sh.fragmentShader = sh.fragmentShader.replace('#include <normal_fragment_begin>',
    THREE.ShaderChunk.normal_fragment_begin.replace('normal *= faceDirection;', ''))
    .replace('#include <aomap_fragment>', '#include <aomap_fragment>\nreflectedLight.directSpecular = vec3(0.0); reflectedLight.indirectSpecular = vec3(0.0);');
}

// normali come negli impostori: "a sfera" dallo stesso centro (cx, base + 0.55 lato), piegate verso l'alto, cosi' luce
// e ombra cadono sulla chioma vera come sull'impostore; occlusione dei vertici addolcita
function chiomaComeImpostore(geo, C, imp) {
  const c = new THREE.Vector3(imp.cx, imp.base + imp.lato * 0.55, 0);
  const pos = geo.attributes.position, n = geo.attributes.normal, d = new THREE.Vector3();
  for (let i = 0; i < pos.count; i++) {
    d.fromBufferAttribute(pos, i).sub(c).normalize().multiplyScalar(0.8);
    d.y += C.su; d.normalize();
    n.setXYZ(i, d.x, d.y, d.z);
  }
  const col = geo.attributes.color;
  if (col) for (let i = 0; i < col.count; i++) {
    const a = C.ao + (1 - C.ao) * col.getX(i);
    col.setXYZ(i, a, a, a);
  }
}

// attributi quantizzati (meshopt: interi normalizzati, a volte interleaved) -> Float32, per poter applicare la matrice
export function inFloat(g) {
  const geo = new THREE.BufferGeometry();
  for (const [k, a] of Object.entries(g.attributes)) {
    const n = a.count, s = a.itemSize, arr = new Float32Array(n * s), get = [a.getX, a.getY, a.getZ, a.getW];
    for (let i = 0; i < n; i++) for (let j = 0; j < s; j++) arr[i * s + j] = get[j].call(a, i);
    geo.setAttribute(k, new THREE.BufferAttribute(arr, s));
  }
  if (g.index) geo.setIndex(Array.from(g.index.array));
  return geo;
}
