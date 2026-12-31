// Persone Rocketbox (Copyright (c) 2020 Microsoft, licenza MIT: public/persone/rocketbox/LICENSE.md) rivestite da gente
// comune del Trecento (dicembre 2026), in piazza. Nel borgo normale (preset da PC) si caricano tutte e nove dopo la
// citta', una alla volta, e ognuna compare solo quando chi visita non la sta guardando (vedi 'graduale'); con
// ?modelli=sette|coppia|<nome> si caricano prima di entrare (prove); con ?persone=0 e nel preset telefono mai. I .glb stanno in public/persone/rocketbox: ogni build li copia
// nel sito da sola (crediti in persone/CREDITI.md).
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { MeshBVH } from 'three-mesh-bvh';
import { Compressore } from './texture_persone.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { clone as copiaScheletro } from 'three/examples/jsm/utils/SkeletonUtils.js';
import { Cammino, Passi, Sguardo, ANZIANO, chiPassa } from './cammina.js';

// ============================== PARAMETRI ==============================
// altezza in metri (berretto e velo compresi); nella coppia, nell'ordine scritto qui, da sinistra per chi guarda
const MODELLI = [
  { nome: 'u1', altezza: 1.80 },   // uomo con la barba, braccia lungo i fianchi
  { nome: 'u3', altezza: 1.72, largo: 1.03 },    // uomo anziano con il mantello
  { nome: 'd4', altezza: 1.64, largo: 0.97 },    // donna giovane con cuffia e grembiule
  { nome: 'u4', altezza: 1.75 },                 // garzone con la cuffia di lino e il cappuccio sulla schiena
  { nome: 'u5', altezza: 1.74, largo: 1.03 },    // mercante robusto con la veste lunga e il berretto
  { nome: 'd5', altezza: 1.61, largo: 1.03 },    // ortolana con il fazzoletto di lino
  { nome: 'd6', altezza: 1.66, largo: 0.96 },    // ragazza con il fazzoletto annodato dietro la nuca
  { nome: 'g1', altezza: 1.7735 },               // guardia della Porta Est in armatura (elmo compreso; la stessa scala del corpo di prima)
  { nome: 'g2', altezza: 1.72 },                 // guardia della Porta Sud: corpo e armatura di g1 (geometria e texture condivise), testa sua (g2.glb), 3% piu' bassa
];
/** Guardie: da dove viene il corpo e che cosa riflette l'acciaio (panorama del loro posto). La testa in piu' solo se diversa. */
const GUARDIE = { g1: { riflessi: 'riflessi_porta.webp' }, g2: { corpo: 'g1', riflessi: 'riflessi_sud.webp' } };
export const GRUPPI = { sette: ['u1', 'd6', 'u3', 'd4', 'u4', 'u5', 'd5', 'g1', 'g2'], coppia: ['u1', 'd6'] };
// ?modelli=sette e coppia: posto e punto guardato (coordinate Blender, metri), fase e velocita' del movimento. Le velocita'
// diverse e le clip di durata diversa non li fanno mai tornare in sincronia
export const POSTI = {
  u1: { a: [-4.45, 1.95], guarda: [-4.95, 0.75], fase: 0.10, velocita: 1.00 },    // parlano vicino alla fontana
  d6: { a: [-4.95, 0.75], guarda: [-4.45, 1.95], fase: 0.55, velocita: 0.85 },    // lei ascolta: movimento d'ascolto, piu' lento
  d4: { a: [-8.82, 2.89], guarda: [-9.60, 3.45], fase: 0.30, velocita: 0.97 },    // davanti al banco delle stoffe
  // i due verso Via Maestra (30/12/2026): 'guarda' = dove punta il corpo, di tre quarti; 'mira' = [x, y, quota] di cio' che
  // osservano con testa e occhi
  u3: { a: [11.00, 3.15], guarda: [11.55, 1.95], mira: [10.85, 1.45, 1.02], fase: 0.80, velocita: 0.88 },   // guarda la frutta del banco rosso
  u4: { a: [12.75, -3.70], guarda: [14.20, -4.25], mira: [13.75, -4.85, 0.95], fase: 0.45, velocita: 0.91 },  // controlla il carico del carretto
  u5: { a: [-4.88, 8.59], guarda: [-3.20, 4.20], fase: 0.20, velocita: 0.85 },    // dietro il banco dei formaggi
  d5: { a: [-11.78, -0.57], guarda: [-7.20, -0.70], fase: 0.65, velocita: 0.90, pedana: 0.26 }, // dietro il banco delle verdure, sulla pedana: la merce arriva a 1,25 m
  g1: { a: [106.40, 13.50], guarda: [109.0, 15.6], fase: 0.35, velocita: 0.72, lontano: 12 },   // Porta Est, sul selciato appena oltre lo spigolo sud dell'arco, a mezzo metro dal filo del muro: chi entra la vede subito (lontano: compare sfumando gia' oltre 12 m, perche' dal ponte si guarda proprio li')
  g2: { a: [11.15, -80.70], guarda: [9.05, -83.30], fase: 0.80, velocita: 0.79, lontano: 12 },   // Porta Sud, lato est, appena oltre lo spigolo dell'arco: a ovest la tettoia la nasconderebbe dalla strada
};
export const INGOMBRO = 0.30;                       // raggio in metri del cilindro che ferma il visitatore
const STRETTO = 0.20 / INGOMBRO;                     // garzone fermo con il visitatore a ridosso: quanto si stringe il cilindro
const CENTRO = [4.9, 0.3], SGUARDO = [1.0, -0.35], PASSO = 1.05;   // coordinate Blender (x, y), metri
const VERSO_ALTRO = 14;                      // nella coppia ognuno e' girato un po' verso l'altro (gradi)
const BATTITO = [1.8, 6.5], DOPPIO = 0.14;   // secondi fra un battito e l'altro; quante volte ne segue subito un secondo
const FISSA = [0.5, 3.2];                    // secondi in cui gli occhi restano fermi su un punto
const OCCHI = [7, 3];                        // ampiezza dei movimenti degli occhi (gradi: di lato, in altezza)
export const PALPEBRE = { u1: 0.28, u3: 0.26, d4: 0.27, u4: 0.25, u5: 0.27, d5: 0.40, d6: 0.26, g1: 0.27, g2: 0.30 };   // quanto sono abbassate a riposo (0 = spalancate, 1 = chiuse)
// chi parla: testa e occhi cercano il viso dell'altro, con brevi sguardi altrove
const COPPIA = { u1: 'd6', d6: 'u1' };
const INSIEME = [5, 10], ALTROVE = [0.9, 2.0];   // secondi sul viso dell'altro e altrove
const DA_LONTANO = 30, DISSOLVE = 2.5;       // oltre 30 m chi e' in vista compare lo stesso, sfumando in 2,5 s (piu' vicino aspetta)
const MARGINE_VISTA = 5;                     // raggio (m) attorno a una persona, ombra compresa: se e' tutto fuori vista sta ferma
const VICINO = 1.2;                          // non compare addosso a chi visita (m)
const VIVO = 0.15;                           // quanta parte del movimento registrato della testa resta mentre si guardano
const COLLO = 0.35;                          // parte della rotazione fatta dal collo, il resto la fa la testa
const BLU_IN_OMBRA = 1.65;                   // sopravveste della guardia: luce d'ambiente moltiplicata, solo sul blu (al sole cambia poco)
const FERRO = { riflessi: 1.0, neutro: 0.65 };      // armatura: forza dei riflessi del posto (pietra, selciato, cielo: riflessi_porta.webp) e quanto se ne toglie il colore
const BLU_AL_SOLE = [0.95, 0.84, 0.60];      // sopravveste: luce diretta del sole moltiplicata, solo sul blu (stoffa tinta, meno accesa); in ombra non cambia
const CIELO_NEUTRO = 0.7;                    // 0 = luce del cielo com'e', 1 = del tutto grigia (solo sulle persone)
// =======================================================================

/** In ombra la luce del cielo tingeva di blu acceso anche la lana grigia: sulle persone la luce ambiente e' in parte neutra. */
function cieloNeutro(m, panno = 1) {   // panno: quanta luce d'ambiente in piu' sul panno blu (guardia), che in ombra sarebbe quasi nero
  const prima = m.onBeforeCompile, chiave = m.customProgramCacheKey?.bind(m), entra = m.userData.entra = { value: 1 };   // 0 = invisibile, 1 = intera
  const ferro = m.name === 'ferro'; m.onBeforeCompile = (s, r) => {
    prima?.call(m, s, r); s.uniforms.uEntra = entra;
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nuniform float uEntra;')
      .replace('#include <clipping_planes_fragment>', `#include <clipping_planes_fragment>
      if (uEntra < 1.0 && fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))) >= uEntra) discard;`);
    // vesti: il rilievo si legge con le UV della texture unica, la direzione viene dalle UV originali (uv1); la ruvidezza e'
    // in un'immagine di un solo canale (alleggerisci_persone.mjs, texture_persone.js)
    s.fragmentShader = s.fragmentShader.replace('#include <normal_fragment_maps>', THREE.ShaderChunk.normal_fragment_maps.replace('vec3 mapN = texture2D( normalMap, vNormalMapUv )', 'vec3 mapN = texture2D( normalMap, vMapUv )'))
      .replace('#include <roughnessmap_fragment>', THREE.ShaderChunk.roughnessmap_fragment.replace('texelRoughness.g', 'texelRoughness.r'));
    if (ferro || panno !== 1) {   // guardia: le ombre leggono 5 punti ruotati a caso per pixel: sul metallo e sul cuoio lisci la grana si vede come un retino. Qui 16 punti fissi
      const pezzo = THREE.ShaderChunk.shadowmap_pars_fragment, da = pezzo.indexOf('float phi = interleavedGradientNoise'), a = pezzo.indexOf(') * 0.2;', da);
      if (da < 0 || a < 0) throw new Error('ferro: shadowmap_pars_fragment di three cambiato');
      s.fragmentShader = s.fragmentShader.replace('#include <shadowmap_pars_fragment>', () => `${pezzo.slice(0, da)}shadow = 0.0;
				for ( int k = 0; k < 16; k ++ ) shadow += texture( shadowMap, vec3( shadowCoord.xy + vogelDiskSample( k, 16, 0.0 ) * radius, shadowCoord.z ) );
				shadow *= 0.0625;${pezzo.slice(a + 8)}`);
    }
    if (ferro) s.fragmentShader = s.fragmentShader.replace('#include <color_fragment>', 'diffuseColor.rgb *= mix(0.45, 1.0, smoothstep(0.0, 0.5, vColor.r)) * (1.0 + 0.30 * vColor.g);')
      .replace('#include <metalnessmap_fragment>', '#include <metalnessmap_fragment>\nroughnessFactor = clamp(roughnessFactor + 0.22 * (1.0 - smoothstep(0.0, 0.5, vColor.r)) - 0.14 * vColor.g, 0.2, 1.0);');
    s.fragmentShader = s.fragmentShader.replace('#include <aomap_fragment>', `#include <aomap_fragment>
      { vec3 alb = max(material.diffuseColor, vec3(0.002)), luce = reflectedLight.indirectDiffuse / alb;
        reflectedLight.indirectDiffuse = mix(luce, vec3(dot(luce, vec3(0.2126, 0.7152, 0.0722))), ${CIELO_NEUTRO.toFixed(2)}) * alb;
${panno === 1 ? '' : `        float blu = smoothstep(1.8, 3.0, alb.b / (alb.r + 0.001)); reflectedLight.indirectDiffuse *= mix(1.0, ${panno.toFixed(2)}, blu); reflectedLight.directDiffuse *= mix(vec3(1.0), vec3(${BLU_AL_SOLE.join(', ')}), blu);
`}${ferro ? `        { vec3 rif = reflectedLight.indirectSpecular; float luce1 = vColor.r;   // colori dei vertici: r = luce che arriva (incavi scuri), g = bordo consumato
          reflectedLight.indirectSpecular = mix(rif, vec3(dot(rif, vec3(0.2126, 0.7152, 0.0722))) * vec3(1.02, 1.0, 0.96), ${FERRO.neutro.toFixed(2)}) * smoothstep(0.0, 0.55, luce1);
          reflectedLight.indirectDiffuse *= luce1; }
` : ''}
        // capelli del tutto opachi (ruvidezza 1): niente riflesso grigio in controluce
        float opaco = 1.0 - 0.9 * smoothstep(0.985, 1.0, roughnessFactor); reflectedLight.directSpecular *= opaco; reflectedLight.indirectSpecular *= opaco; }`);
  };
  if (ferro) m.vertexColors = true;
  m.customProgramCacheKey = () => `${chiave?.() ?? ''}|cieloNeutro${panno}${ferro}`;
  m.needsUpdate = true;
}

/** Le mesh di una persona hanno le stesse ossa ma tre scheletri: uno solo basta (stesso risultato, un terzo dei conti e degli invii alla GPU). */
export function scheletroUnico(radice) {
  const mesh = []; radice.traverse((o) => o.isSkinnedMesh && mesh.push(o)); if (mesh.length < 2) return 0;
  const [a, ...altre] = mesh.sort((p, q) => q.geometry.attributes.position.count - p.geometry.attributes.position.count), A = a.skeleton, Q = new THREE.Matrix4(), M = new THREE.Matrix4(); let n = 0;
  for (const b of altre) {   // le inverse differiscono solo per la scala con cui e' compressa la geometria: quella passa in bindMatrix
    const B = b.skeleton; if (B.bones.length !== A.bones.length || B.bones.some((o, i) => o !== A.bones[i])) continue;
    Q.copy(A.boneInverses[0]).invert().multiply(B.boneInverses[0]); if (B.boneInverses.some((m, i) => { const e = M.multiplyMatrices(A.boneInverses[i], Q).elements; return m.elements.some((v, k) => Math.abs(v - e[k]) > 2e-5); })) continue;
    b.bind(A, Q.multiply(b.bindMatrix)); n++;
  }
  return n;
}
/** Ossa della stoffa: le calcola gonna.js/mantello.js e servono solo al disegno; i passaggi intermedi della posa le saltano. */
export function ossaDiStoffa(radice) { const no = () => {}; radice.traverse((o) => { if (o.isBone && /^(gonna|mant)_/.test(o.name)) o.updateWorldMatrix = no; }); }

const tra = ([a, b]) => a + Math.random() * (b - a);

/** Battito irregolare (forme del viso) e piccoli scatti degli occhi (ossa), con tempi suoi per ogni persona. */
export function sguardoVivo(radice, palpebre = 0) {
  const forme = [], occhi = [];
  radice.traverse((o) => {
    for (const [n, i] of Object.entries(o.morphTargetDictionary ?? {})) if (/EyeBlink(Left|Right)$/.test(n)) forme.push([o.morphTargetInfluences, i]);
    if (o.isBone && /[LR]Eye$/.test(o.name)) {   // assi "su" e "di lato" della persona, visti dalla testa
      const q = o.parent.getWorldQuaternion(new THREE.Quaternion()).invert();
      occhi.push({ o, fermo: o.quaternion.clone(), su: new THREE.Vector3(0, 1, 0).applyQuaternion(q), lato: new THREE.Vector3(1, 0, 0).applyQuaternion(q) });
    }
  });
  const ossa = {}; radice.traverse((o) => { if (o.isBone && /_(Neck|Head)$/.test(o.name)) ossa[o.name.split('_')[1]] = o; });
  const qt = ossa.Head.getWorldQuaternion(new THREE.Quaternion()).invert();
  const avanti = new THREE.Vector3(0, 0, 1).applyQuaternion(qt), alto = new THREE.Vector3(0, 1, 0).applyQuaternion(qt), fianco = new THREE.Vector3(1, 0, 0).applyQuaternion(qt);
  let collo = COLLO, altro = null, ferma = tra(INSIEME), via = false, scarto = [0, 0], testa = [0, 0], mira = null;   // scarto: dove vanno gli occhi rispetto al viso dell'altro
  let attesa = tra(BATTITO), t = -1, scatto = tra(FISSA), da = [0, 0], a = [0, 0], s = 1;
  const q1 = new THREE.Quaternion(), q2 = new THREE.Quaternion(), RAD = Math.PI / 180;
  const applica = (chiuso, x, y) => {
    for (const [v, i] of forme) v[i] = palpebre + (1 - palpebre) * chiuso;
    for (const { o, fermo, su, lato } of occhi) o.quaternion.copy(q1.setFromAxisAngle(su, x * RAD)).multiply(q2.setFromAxisAngle(lato, y * RAD)).multiply(fermo);
  };
  const vo = new THREE.Vector3(), vd = new THREE.Vector3(), vf = new THREE.Vector3(), qp = new THREE.Quaternion(), qm = new THREE.Quaternion(), qc = new THREE.Quaternion(), SU = new THREE.Vector3(0, 1, 0), asse = new THREE.Vector3();
  const centro = (v) => { v.set(0, 0, 0); for (const { o } of occhi) v.add(asse.setFromMatrixPosition(o.matrixWorld)); return v.divideScalar(occhi.length); };
  const angoli = (v) => [Math.atan2(v.x, v.z) / RAD, Math.asin(Math.max(-1, Math.min(1, v.y / v.length()))) / RAD];
  const giro = (g) => ((g + 540) % 360) - 180, entro = (x, m) => Math.max(-m, Math.min(m, x));
  /** Gira collo e testa (dopo il movimento registrato) verso il viso dell'altro; restituisce la rotazione degli occhi. */
  function guarda(dt) {
    radice.updateWorldMatrix(true, true);
    const [yd, pd] = angoli(altro.centro(vd).sub(centro(vo)));
    const [yf, pf] = angoli(vf.copy(avanti).applyQuaternion(ossa.Head.getWorldQuaternion(qm)));
    const k = 1 - Math.exp(-dt / 0.16);                                   // la testa segue gli occhi con un attimo di ritardo
    testa = testa.map((v, i) => v + (scarto[i] * 0.55 - v) * k);
    const dy = entro(giro(yd + testa[0] - yf) * (1 - VIVO), 50), dp = entro((pd + testa[1] - pf) * (1 - VIVO), 25);
    for (const [o, q] of [[ossa.Neck, collo], [ossa.Head, 1 - collo]]) {
      const y = (yf + dy * (o === ossa.Neck ? collo : 1)) * RAD;
      qc.setFromAxisAngle(asse.set(Math.cos(y), 0, -Math.sin(y)), -dp * q * RAD).multiply(q1.setFromAxisAngle(SU, dy * q * RAD));
      o.parent.getWorldQuaternion(qp); o.quaternion.premultiply(qp).premultiply(qc).premultiply(qp.invert()); o.updateWorldMatrix(false, true);
    }
    const [ya, pa] = [yd + scarto[0], pd + scarto[1]];                    // agli occhi resta la differenza
    vd.set(Math.sin(ya * RAD) * Math.cos(pa * RAD), Math.sin(pa * RAD), Math.cos(ya * RAD) * Math.cos(pa * RAD)).applyQuaternion(ossa.Head.getWorldQuaternion(qm).invert());
    mira = [entro(Math.atan2(vd.dot(fianco), vd.dot(avanti)) / RAD, 22), entro(-Math.asin(vd.dot(alto)) / RAD, 14)];
    return mira;
  }
  return {
    centro, guarda, conAltro(x, c = COLLO) { altro = x; collo = c; }, get altro() { return altro; }, get mira() { return mira; }, get via() { return via; },
    forme: forme.length, occhi: occhi.length, applica,
    aggiorna(dt) {
      if (t < 0 && (attesa -= dt) <= 0) t = 0;
      let chiuso = 0;
      if (t >= 0) {   // giu' in 80 ms, chiusi 40, su in 160
        t += dt; chiuso = t < 0.08 ? t / 0.08 : t < 0.12 ? 1 : Math.max(0, 1 - (t - 0.12) / 0.16); chiuso *= chiuso * (3 - 2 * chiuso);
        if (t > 0.28) { t = -1; attesa = Math.random() < DOPPIO ? 0.12 : tra(BATTITO); }
      }
      if (altro) {
        if ((ferma -= dt) <= 0) {
          via = !via; ferma = tra(via ? ALTROVE : INSIEME);
          scarto = via ? [(Math.random() < 0.5 ? -1 : 1) * tra([14, 30]), tra([-12, 5])] : [0, 0];
          if (t < 0 && Math.random() < 0.5) t = 0;
        }
        if ((scatto -= dt) <= 0) { scatto = tra(FISSA); a = [(Math.random() - 0.5) * 3, (Math.random() - 0.5) * 3]; }   // da un occhio all'altro, alla bocca
        const m = guarda(dt); applica(chiuso, m[0] + a[0], m[1] + a[1]); return;
      }
      if ((scatto -= dt) <= 0) {
        da = a; s = 0; scatto = tra(FISSA);
        a = Math.random() < 0.4 ? [0, 0] : [(Math.random() + Math.random() - 1) * OCCHI[0], (Math.random() + Math.random() - 1) * OCCHI[1]];
        if (t < 0 && Math.hypot(a[0] - da[0], a[1] - da[1]) > 6 && Math.random() < 0.4) t = 0;   // negli spostamenti ampi spesso si batte
      }
      s = Math.min(1, s + dt / 0.05);
      applica(chiuso, da[0] + (a[0] - da[0]) * s, da[1] + (a[1] - da[1]) * s);
    },
  };
}

/** Cilindro (in metri, coordinate three) che non lascia attraversare una persona. */
export function ostacolo(x, y, z, alta) {
  const g = new THREE.CylinderGeometry(INGOMBRO, INGOMBRO, alta, 12).translate(x, y + alta / 2, z);
  g.boundsTree = new MeshBVH(g); g.computeBoundingBox(); g.userData.persona = true; return g;
}

/** Pedana di assi (larga verso Y, profonda verso X) per chi vende dietro un banco alto; UV in metri. Mesh nell'origine, da posare. */
function pedana(alta, larga = 0.90, fonda = 0.66) {
  const pezzi = [], asse = (lx, ly, lz, x, y, z, k) => {
    const g = new THREE.BoxGeometry(lx, ly, lz), p = g.attributes.position, n = g.attributes.normal, uv = g.attributes.uv;
    for (let i = 0; i < p.count; i++) {   // vena lungo Z (v)
      const [a, b, c] = [p.getX(i), p.getY(i), p.getZ(i)], [nx, , nz] = [Math.abs(n.getX(i)), 0, Math.abs(n.getZ(i))];
      if (lx > lz) uv.setXY(i, (nz > 0.5 ? b : c) + k * 0.37, a + k * 0.61); else uv.setXY(i, (nx > 0.5 ? b : a) + k * 0.37, (nz > 0.5 ? b : c) + k * 0.61);
    }
    pezzi.push(g.translate(x, y, z));
  };
  const N = 5, w = fonda / N;
  for (let i = 0; i < N; i++) asse(w - 0.008, 0.032, larga - (i % 2) * 0.018, (i + 0.5) * w - fonda / 2, alta - 0.016 - (i % 3) * 0.002, (i % 3 - 1) * 0.006, i);
  for (const z of [-1, 0, 1]) asse(fonda - 0.05, 0.07, 0.06, 0, alta - 0.069, z * (larga / 2 - 0.10), 6 + z);
  for (const z of [-1, 1]) for (const x of [-1, 1]) asse(0.065, alta - 0.05, 0.065, x * (fonda / 2 - 0.07), (alta - 0.05) / 2, z * (larga / 2 - 0.165), 10 + x + z * 3);
  const g = mergeGeometries(pezzi), n = g.attributes.position.count, ao = new Float32Array(n * 4);   // ombra di contatto e tono neutro, come i legni della citta'
  for (let i = 0; i < n; i++) ao.set([g.attributes.position.getY(i) > alta - 0.03 ? 0.85 : 0.5, 0.502, 0, 0], i * 4);
  g.setAttribute('ao', new THREE.BufferAttribute(ao, 4)); return g;
}

// graduale (borgo normale): { prepara(oggetto), visibile(punti three, raggio), distanza(punto three), respiro() } da main.js.
// Una persona alla volta si scarica, si prepara (shader e texture sulla GPU, a pezzi) e aspetta fuori scena; entra
// quando nessuno dei suoi punti (corpo e ombra) e' in vista. La coppia entra insieme
/** Lancia della guardia: asta di frassino e punta a foglia di ferro. In piedi nell'origine, alta LANCIA.lunga; metri. */
const LANCIA = { lunga: 2.25, raggio: 0.0165 };
const IN_MANO = { x: -0.262, y: -0.262, raggio: 0.0145 * 0.975 };   // dove sta l'asta rispetto alla persona (m nel modello), dalla posa approvata (posa_b.json)
function lancia(raggio = LANCIA.raggio) {
  const V2 = (r, y) => new THREE.Vector2(r, y), R = raggio, L = LANCIA.lunga, P = L - 0.30, asta = new THREE.LatheGeometry([V2(0.0001, 0.045), V2(R * 0.95, 0.045), V2(R, 0.7), V2(R * 0.97, 1.4), V2(R * 0.88, P)], 14), p = asta.attributes.position, uv = asta.attributes.uv;
  for (let i = 0; i < p.count; i++) { const y = p.getY(i), a = uv.getX(i); p.setX(i, p.getX(i) + Math.sin(y * 2.3) * 0.003); p.setZ(i, p.getZ(i) + Math.sin(y * 1.7 + 1) * 0.0025); uv.setXY(i, a * 0.10 + 0.31, y); }
  asta.computeVertexNormals(); const ao = new Float32Array(p.count * 4); for (let i = 0; i < p.count; i++) ao.set([0.92, 0.502, 0, 0], i * 4); asta.setAttribute('ao', new THREE.BufferAttribute(ao, 4));
  const ghiera = new THREE.LatheGeometry([V2(0.0001, 0), V2(0.006, 0.004), V2(R * 1.12, 0.05), V2(R * 1.12, 0.085), V2(R * 0.9, 0.087)], 14), gorbia = new THREE.LatheGeometry([V2(R * 0.9, P - 0.101), V2(R * 1.08, P - 0.10), V2(R * 1.02, P - 0.02), V2(0.0085, P + 0.045), V2(0.006, P + 0.06)], 14);
  const N = 14, pos = [], idx = [];   // lama: sezione a losanga che si allarga e si chiude in punta
  for (let i = 0; i <= N; i++) { const t = i / N, w = 0.0065 + 0.0245 * Math.sin(Math.PI * Math.min(1, t * 0.86 + 0.14) ** 0.72) * (t < 1 ? 1 : 0), k = t < 1 ? w : 0.0005, s = 0.0055 * (1 - t) + 0.0005, y = P + 0.04 + t * 0.26; for (const [x, z] of [[s, 0], [0, k], [-s, 0], [0, -k]]) pos.push(x, y, z); }
  for (let i = 0; i < N; i++) for (let j = 0; j < 4; j++) { const a = i * 4 + j, b = i * 4 + (j + 1) % 4; idx.push(a, a + 4, b, b, a + 4, b + 4); }
  let lama = new THREE.BufferGeometry(); lama.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); lama.setIndex(idx); lama = lama.toNonIndexed(); lama.computeVertexNormals(); lama.setAttribute('uv', new THREE.Float32BufferAttribute(new Float32Array(lama.attributes.position.count * 2), 2));
  const ferro = mergeGeometries([ghiera, gorbia].map((g) => g.toNonIndexed()).concat(lama)), q = ferro.attributes.position, u = ferro.attributes.uv; for (let i = 0; i < q.count; i++) u.setXY(i, 0.2 + Math.atan2(q.getZ(i), q.getX(i)) * 0.02 + q.getX(i) * 1.4, 0.3 + q.getY(i) * 0.25);
  ferro.setAttribute('color', new THREE.BufferAttribute(new Float32Array(q.count * 4).map((_, i) => (i & 3) === 1 ? 0.25 : 1), 4));   // come le piastre: tutta in luce, un po' lucida
  return { asta, ferro };
}

/** Ingombro esatto nella posa di riposo, a pezzi per non fermare i fotogrammi. */
async function ingombro(radice, respiro) {
  const box = new THREE.Box3(), v = new THREE.Vector3(), mesh = []; radice.traverse((o) => o.isMesh && mesh.push(o));
  let n = 0;
  for (const o of mesh) for (let i = 0; i < o.geometry.attributes.position.count; i++) {
    if (respiro && ++n % 1500 === 0) await respiro();
    box.expandByPoint(o.getVertexPosition(i, v).applyMatrix4(o.matrixWorld));
  }
  return box;
}

/** Cio' che il ferro riflette al posto della guardia (uno per porta), ripreso una volta sola dal borgo (window.__riflessi in main.js): panorama 256x128, radice del valore / RIF_MAX. */
const RIF_MAX = 8;
async function riflessiPorta(base, file) {
  const im = await createImageBitmap(await (await fetch(`${base}persone/rocketbox/${file}`)).blob(), { colorSpaceConversion: 'none' }), c = new OffscreenCanvas(im.width, im.height).getContext('2d', { willReadFrequently: true }); c.drawImage(im, 0, 0);
  const p = c.getImageData(0, 0, im.width, im.height).data, d = new Uint16Array(p.length), mezzo = THREE.DataUtils.toHalfFloat; for (let i = 0; i < p.length; i++) d[i] = mezzo((i & 3) === 3 ? 1 : (p[i] / 255) ** 2 * RIF_MAX);
  const t = new THREE.DataTexture(d, im.width, im.height, THREE.RGBAFormat, THREE.HalfFloatType); t.mapping = THREE.EquirectangularReflectionMapping; t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true; return t;
}

export async function caricaPersone({ scena, base, renderer, camera, quotaSuolo, aggiungiCollisore, graduale, vista, spazio = () => 9, visitatore = () => null }) {
  const loader = new GLTFLoader(); loader.setMeshoptDecoder(MeshoptDecoder);
  const compressore = Compressore.crea(renderer); if (compressore) loader.register((parser) => compressore.componente(parser));
  if (graduale) {
    MeshoptDecoder.useWorkers(1);   // decodifica fuori dal thread della pagina
    loader.register((parser) => {   // le immagini di una persona una alla volta: tutte insieme fermano i fotogrammi per 30-40 ms
      const tl = parser.textureLoader, carica1 = tl.load.bind(tl); let coda = Promise.resolve();
      tl.load = (url, ok, avanza, ko) => { coda = coda.then(graduale.respiro).then(() => new Promise((fatto) => carica1(url, (t) => { ok(t); fatto(); }, avanza, (e) => { ko?.(e); fatto(); }))); };
      return { name: 'immagini_in_fila' };
    });
  }
  const scelto = graduale ? 'sette' : new URLSearchParams(location.search).get('modelli'), mixer = [], sguardi = [];
  const tutti = scelto in GRUPPI, elenco = MODELLI.filter((m) => (GRUPPI[scelto] ?? [scelto]).includes(m.nome));
  const gruppo = new THREE.Group(), pedane = [], persone = []; gruppo.name = 'persone';
  const l = Math.hypot(...SGUARDO), lato = [SGUARDO[1] / l, -SGUARDO[0] / l];   // verso la destra di chi li guarda = sinistra loro
  const attesa = [];   // graduale: gruppi pronti che aspettano di non essere visti
  // prova del 30/12/2026: il garzone cammina fra il carretto e il banco del pane (cammina.js); ?garzone=fermo = al carretto come prima
  // dal 31/12/2026 anche l'anziano, fra il banco della frutta e la fontana; ?anziano=fermo = resta al banco (stesso modello)
  const chiede = new URLSearchParams(location.search), CAMMINA = { u4: tutti && chiede.get('garzone') !== 'fermo', u3: tutti }, NOME = { u3: 'u3_cammina' };   // l'anziano ha un modello solo, fermo o in cammino
  const FOLLA = tutti ? Math.min(60, Number(chiede.get('folla')) || 0) : 0, fonti = {}; let folla = null;   // ?folla=N: folla.js
  let garzone = null, anziano = null; const sospesi = [];
  // corpo delle guardie: g1.glb si scarica una volta; la seconda ne usa una copia con scheletro e materiali suoi, ma le stesse geometrie e texture
  let corpoGuardia = null; const copiaCorpo = async () => {
    const { scene, animations } = await (corpoGuardia ??= loader.loadAsync(`${base}persone/rocketbox/g1.glb`)), copia = copiaScheletro(scene), miei = new Map();
    copia.traverse((o) => { if (o.isMesh) o.material = miei.get(o.material) ?? miei.set(o.material, o.material.clone()).get(o.material); });
    return { scene: copia, animations };
  };
  /** Testa di un'altra persona sullo stesso scheletro (ossa abbinate per nome). */
  const cambiaTesta = async (g, nome) => {
    const t = await loader.loadAsync(`${base}persone/rocketbox/${nome}.glb`), ossa = {}; let vecchia, nuova; g.scene.traverse((o) => { if (o.isBone) ossa[o.name] = o; if (o.isMesh && /_head$/.test(o.material.name)) vecchia = o; }); t.scene.traverse((o) => { if (o.isSkinnedMesh) nuova = o; });
    const bm = nuova.bindMatrix.clone(), sk = new THREE.Skeleton(nuova.skeleton.bones.map((b) => { if (!ossa[b.name]) throw new Error(`testa ${nome}: manca l'osso ${b.name}`); return ossa[b.name]; }), nuova.skeleton.boneInverses.map((m) => m.clone()));
    nuova.position.copy(vecchia.position); nuova.quaternion.copy(vecchia.quaternion); nuova.scale.copy(vecchia.scale); vecchia.parent.add(nuova); vecchia.removeFromParent(); nuova.bind(sk, bm);
  };
  const inCammino = () => [garzone, anziano].filter((g) => g && attivi.includes(g.i));
  const costruisci = async (p, i) => {
    const va = CAMMINA[p.nome] ?? false;
    const pezzi = [], miei = [];   // cio' che va in scena e gli ostacoli di questa persona
    const guardia = GUARDIE[p.nome], g = guardia ? await copiaCorpo() : await loader.loadAsync(`${base}persone/rocketbox/${NOME[p.nome] ?? p.nome + (va ? '_cammina' : '')}.glb`), dati = va ? await (await fetch(`${base}persone/rocketbox/${p.nome}_cammina.json`)).json() : null;
    if (guardia?.corpo) await cambiaTesta(g, p.nome);
    g.scene.updateMatrixWorld(true);
    const box = await ingombro(g.scene, graduale?.respiro), scala = p.altezza / (box.max.y - box.min.y);
    g.scene.traverse((o) => {
      if (!o.isMesh) return;
      o.castShadow = o.receiveShadow = true;
      if (o.isSkinnedMesh) o.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 0.9, 0), 1.2);   // tutta la persona in ogni posa: calcolarla costa 20 ms
      if (o.material.metalness === 0 || o.material.name === 'ferro') o.material.metalnessMap = null;
      if (o.material.transparent) { o.material.transparent = false; o.material.alphaTest = 0.5; o.material.depthWrite = true; }   // capelli, ciglia
    });
    const materiali = new Set(); g.scene.traverse((o) => o.isMesh && materiali.add(o.material));
    for (const m of materiali) if (m.name === 'ferro') { m.envMap = await riflessiPorta(base, guardia.riflessi); m.envMapIntensity = FERRO.riflessi; }
    materiali.forEach((m) => cieloNeutro(m, guardia && m.name === 'vesti' ? BLU_IN_OMBRA : 1));
    scheletroUnico(g.scene); if (FOLLA) fonti[p.nome] = { scena: copiaScheletro(g.scene), dati, clip: g.animations, scala, altezza: p.altezza, alto: -box.min.y * scala, scala3: new THREE.Vector3(scala * (p.largo ?? 1), scala, scala * (p.largo ?? 1)) };   // prova di folla: da qui le copie
    if (va) ossaDiStoffa(g.scene);
    sguardi[i] = sguardoVivo(g.scene, PALPEBRE[p.nome]);
    const mx = new THREE.AnimationMixer(g.scene), clip = g.animations.find((c) => !dati && NOME[p.nome] && !/passo|parti|ferma|gira/.test(c.name)) ?? g.animations[0];
    if (clip && !va) { const a = mx.clipAction(clip); const f = tutti ? POSTI[p.nome] : null; a.time = (f?.fase ?? i * 0.37 % 1) * clip.duration; a.timeScale = f?.velocita ?? 1; a.play(); }   // non tutti all'unisono
    mixer[i] = mx;
    const d = (i - (elenco.length - 1) / 2) * PASSO, posto = tutti ? POSTI[p.nome] : null;
    const [x, y] = posto?.a ?? [CENTRO[0] - lato[0] * d, CENTRO[1] - lato[1] * d];
    const persona = new THREE.Group(); persona.name = `persona:${p.nome}`; persone[i] = persona; persona.updateMatrixWorld = function (f) { if (this.visible && !this.saltata) THREE.Group.prototype.updateMatrixWorld.call(this, f); }; persona.add(g.scene); persona.scale.set(scala * (p.largo ?? 1), scala, scala * (p.largo ?? 1));
    const qs = quotaSuolo(x, y), suolo = qs ?? 0;
    const su = posto?.pedana ?? 0;
    if (su) {
      const m = new THREE.Mesh(pedana(su), new THREE.MeshStandardMaterial({ color: 0x5f4a36, roughness: 0.9 })); m.name = 'pedana';
      m.position.set(x, suolo, -y); m.castShadow = m.receiveShadow = true; pezzi.push([scena, m]); pedane.push(m); m.updateMatrixWorld(true);
      const c = new THREE.BoxGeometry(0.66, su, 0.90).translate(x, suolo + su / 2, -y); c.boundsTree = new MeshBVH(c); c.computeBoundingBox(); miei.push(c);
    }
    if (guardia) {   // la lancia in mano: verticale, base a terra, segue la persona
      let mf = null; g.scene.traverse((o) => { if (o.isMesh && o.material.name === 'ferro') mf = o.material; });
      const pz = lancia(IN_MANO.raggio * p.altezza / MODELLI.find((m) => m.nome === 'g1').altezza), tutta = new THREE.Group(); tutta.name = 'lancia'; const legno = new THREE.Mesh(pz.asta, new THREE.MeshStandardMaterial({ color: 0x7a6248, roughness: 0.85 })), punta = new THREE.Mesh(pz.ferro, mf);
      for (const m of [legno, punta]) { m.castShadow = m.receiveShadow = true; m.name = 'lancia'; tutta.add(m); } legno.userData.tinta = 0xcdb08c; pedane.push(legno);
      tutta.position.set(IN_MANO.x, box.min.y, -IN_MANO.y); tutta.scale.setScalar(1 / scala); persona.add(tutta); if (p.nome === 'g1') window.__lancia = { tutta };
    }
    persona.position.set(x, suolo + su - box.min.y * scala, -y);
    persona.rotation.y = Math.atan2(SGUARDO[0], -SGUARDO[1]) + (elenco.length > 1 ? (i ? -1 : 1) * VERSO_ALTRO * Math.PI / 180 : 0);
    if (posto) persona.rotation.y = Math.atan2(posto.guarda[0] - x, -(posto.guarda[1] - y));
    pezzi.push([gruppo, persona]); const cil = tutti ? ostacolo(x, suolo, -y, p.altezza + su) : null; if (cil) miei.push(cil);
    if (va) {
      const cammino = new Cammino(dati, scala, 0, p.nome === 'u3' ? ANZIANO : undefined), passi = new Passi({ radice: g.scene, persona, mixer: mx, clip: g.animations, dati, cammino, base: suolo, quota: (a, b) => quotaSuolo(a, b, cil) }), occhiate = new Sguardo(cammino);
      if (p.nome === 'u3' && chiede.get('anziano') === 'fermo') cammino.resta = Infinity;
      persona.updateMatrixWorld(true); passi.posa(0, true); sguardi[i].centro(occhiate.testa); occhiate.y = -0.5; sguardi[i].conAltro({ centro: (v) => occhiate.centro(v) }, 0);
      const chi = { i, cammino, passi, occhiate, persona, suolo, cil, fermo: cil.attributes.position.array.slice(), da: [x, y], piede: new THREE.Vector3(x, suolo, -y), fuori: 1, testa: new THREE.Vector3() }; if (p.nome === 'u4') garzone = chi; else anziano = chi;
    } else if (posto?.mira) { const m = new THREE.Vector3(posto.mira[0], suolo + posto.mira[2], -posto.mira[1]); sguardi[i].conAltro({ centro: (v) => v.copy(m) }, 0); }   // collo fermo: girandolo, la veste buca il mantello sulla spalla
    const piede = va ? (p.nome === 'u4' ? garzone : anziano).piede : new THREE.Vector3(x, suolo + su, -y);
    if (guardia && !graduale) sospesi.push({ x, y, persona, cil, piede, suolo });
    return { i, pezzi, miei, piede, alta: p.altezza, materiali };
  };
  const inScena = (u) => {   // gli ostacoli per ultimi: la quota del suolo si legge senza di loro
    for (const [dove, o] of u.pezzi) dove.add(o);
    for (const g of u.miei) aggiungiCollisore?.(g, 'lana');
    gruppo.updateMatrixWorld(true); attivi.push(u.i);
    if (u.sfuma) { u.pezzi.forEach(([, o]) => o.traverse?.((q) => { if (q.userData.tinta) (u.asta = q).visible = false; })); for (const m of u.materiali) m.userData.entra.value = 0; sfumano.push(u); }
  };
  const siGuardano = (i) => { const j = elenco.findIndex((q) => q.nome === COPPIA[elenco[i].nome]); if (j >= 0 && sguardi[j]) { sguardi[i].conAltro(sguardi[j]); sguardi[j].conAltro(sguardi[i]); } return j; };
  // con ?modelli= (prove) le persone arrivano prima delle zone lontane: alle porte sotto i piedi c'e' ancora il prato, a quota 0.
  // Le guardie salgono sul selciato appena c'e'; si guarda una volta al secondo per due minuti
  let guardaSuolo = 0; const appoggia = (dt) => {
    const prima = Math.floor(guardaSuolo); guardaSuolo += dt; if (Math.floor(guardaSuolo) === prima) return; if (guardaSuolo > 120) { sospesi.length = 0; return; }
    for (const q of sospesi) {
      const su = (quotaSuolo(q.x, q.y, q.cil) ?? q.suolo) - q.suolo; if (Math.abs(su) < 0.001) continue; q.suolo += su;
      q.persona.position.y += su; q.piede.y += su; if (q.cil) { q.cil.translate(0, su, 0); q.cil.boundsTree.refit(); q.cil.computeBoundingBox(); }
    }
  };
  const attivi = [];   // indici delle persone in scena
  scena.add(gruppo);
  const carica = async () => {
    if (!graduale) { const u = await Promise.all(elenco.map(costruisci)); u.forEach(inScena); u.forEach((x) => siGuardano(x.i)); return; }
    const pronte = {}, daQui = (p) => Math.hypot(POSTI[p.nome].a[0] - camera.position.x, POSTI[p.nome].a[1] + camera.position.z), prima = elenco.filter((p) => GUARDIE[p.nome]).sort((a, b) => daQui(a) - daQui(b))[0];
    const turno = (p) => p === prima ? 0 : GUARDIE[p.nome] ? 2 : 1;
    for (const [i, p] of [...elenco.entries()].sort(([, a], [, b]) => turno(a) - turno(b))) {   // per prima la guardia della porta da cui si entra, l'altra per ultima
      const u = pronte[i] = await costruisci(p, i);
      for (const [, o] of u.pezzi) await graduale.prepara(o);
      const j = siGuardano(i);
      if (COPPIA[p.nome] === undefined) attesa.push([u]); else if (pronte[j]) attesa.push([pronte[j], u]);
    }
  };
  const punti = [0, 1, 2, 3, 4, 5].map(() => new THREE.Vector3());
  const siVede = (u) => {   // corpo (piedi, vita, testa) e punta dell'ombra
    [0.1, 0.55, 0.95].forEach((q, k) => punti[k].copy(u.piede).setY(u.piede.y + u.alta * q));
    [0.4, 0.7, 1].forEach((q, k) => graduale.ombra(u.piede, u.alta * q, punti[3 + k]));
    const d = graduale.distanza(u.piede), vista = graduale.visibile(punti, 0.6);
    u.sfuma = vista && d > (POSTI[elenco[u.i].nome]?.lontano ?? DA_LONTANO);
    return d < VICINO || (vista && !u.sfuma);
  };
  let guardaTra = 0; const sfumano = [];
  const faEntrare = (dt) => {   // al massimo un gruppo ogni 0,15 s
    for (const u of [...sfumano]) {
      let e = 1; for (const m of u.materiali) e = m.userData.entra.value = Math.min(1, m.userData.entra.value + dt / DISSOLVE);
      if (u.asta && e > 0.5) u.asta.visible = true;   // l'asta della lancia non sfuma: compare a meta'
      if (e >= 1) sfumano.splice(sfumano.indexOf(u), 1);
    }
    if (!attesa.length || (guardaTra -= dt) > 0) return; guardaTra = 0.15;
    const k = attesa.findIndex((us) => !us.some(siVede)); if (k >= 0) attesa.splice(k, 1)[0].forEach(inScena);
  };
  const finito = carica().then(async () => {
    if (!FOLLA) return; const t = performance.now(), { creaFolla } = await import('./folla.js');
    folla = await creaFolla({ N: FOLLA, fonti, gruppo, camera, quotaSuolo, aggiungiCollisore, visitatore, respiro: graduale?.respiro, altri: inCammino, vista, spazio }); folla.ms = performance.now() - t; window.__folla = folla;
  }); if (!graduale) { await finito; compressore?.chiudi(); } else finito.then(() => { compressore?.chiudi(); window.__personePronte = true; }, (e) => console.warn('Persone non caricate', e));
  // chi non e' inquadrato (corpo e ombra, con margine) non si muove: il tempo si accumula e lo recupera appena torna in vista
  const piramide = new THREE.Frustum(), vp = new THREE.Matrix4(), palla = new THREE.Sphere(new THREE.Vector3(), MARGINE_VISTA), fermi = [];
  const inquadrato = (i) => { palla.center.copy(persone[i].position); palla.center.y += 0.9; return piramide.intersectsSphere(palla); };
  let fermo = false;
  /** Chi garzone e anziano devono far passare: il piu' vicino fra il visitatore e gli altri che camminano (entro 5 m). */
  const davantiA = (G, dt = 0) => { const v = visitatore(); return chiPassa(G, v ? [v.x, -v.z, v.y] : null, inCammino().concat(folla?.gente.filter((q) => q.cammino) ?? []), dt, spazio); };
  /** Chi cammina va avanti sempre, anche fuori vista (li' solo la posizione, senza posa): non si congela e non salta. */
  const cammina = (G, dt) => {
    const c = G.cammino, v = visitatore(), ox = c.x, oy = c.y; c.aggiorna(dt, davantiA(G, dt));
    // se resta fermo con il visitatore a ridosso si "stringe" (30 -> 20 cm): cosi' non lo chiude mai fra un banco e se'; torna largo quando e' lontano
    const lontano = v ? Math.hypot(v.x - c.x, -v.z - c.y) : 99, prima = G.largo ??= 1; G.addosso = lontano < 1.1 && c.velocita < 0.05 ? (G.addosso ?? 0) + dt : 0;
    if (G.addosso > 3) G.stretto = true; else if (lontano > 0.8) G.stretto = false; G.largo = G.stretto ? Math.max(STRETTO, prima - dt * 0.5) : Math.min(1, prima + dt * 0.5);
    if (c.x !== ox || c.y !== oy || G.largo !== prima) {   // il cilindro che ferma chi visita si sposta con lui
      const p = G.cil.attributes.position.array; for (let k = 0; k < p.length; k += 3) { p[k] = c.x + (G.fermo[k] - G.da[0]) * G.largo; p[k + 2] = -c.y + (G.fermo[k + 2] + G.da[1]) * G.largo; }
      G.cil.boundsTree.refit(); G.cil.computeBoundingBox(); G.piede.set(c.x, G.suolo, -c.y); G.persona.position.x = c.x; G.persona.position.z = -c.y;
    }
  };
  const posaCammino = (G, dt) => {
    const v = davantiA(G); G.passi.posa(Math.min(dt, 0.1), dt > 0.3); sguardi[G.i].centro(G.testa); G.occhiate.aggiorna(dt, G.testa, v, G.suolo);
  };
  window.__garzone = () => garzone; window.__anziano = () => anziano;   // prove
  window.__personaGruppo = gruppo;   // prove
  window.__personaTempo = (t) => { fermo = t !== null; if (fermo) { for (const m of mixer) m.setTime(t); for (const s of sguardi) if (s.altro) s.applica(0, ...s.guarda(9)); } };
  window.__personaOcchi = (chiuso, x, y) => { for (const s of sguardi) s.applica(chiuso, x ?? s.mira?.[0] ?? 0, y ?? s.mira?.[1] ?? 0); };   // con il tempo fermo
  window.__personaSguardi = sguardi;
  const vestiPedane = () => {   // prende il legno grezzo dei banchi appena la citta' e' caricata
    let l = null; scena.traverse((o) => { if (!l && o.isMesh) l = [].concat(o.material).find((m) => m.name === 'legno_grezzo_web') ?? null; });
    if (l) { for (const m of pedane) { m.material = l; if (m.userData.tinta) { const c = m.material = l.clone(); c.onBeforeCompile = l.onBeforeCompile; c.customProgramCacheKey = l.customProgramCacheKey; c.color.multiply(new THREE.Color(m.userData.tinta)); } } pedane.length = 0; }
  };
  return { gruppo, garzone: () => inCammino().find((g) => g === garzone) ?? null, anziano: () => inCammino().find((g) => g === anziano) ?? null, aggiorna(dt) { if (sospesi.length) appoggia(dt); if (pedane.length) vestiPedane(); if (graduale) faEntrare(dt); if (fermo) return;
    camera.updateMatrixWorld(); piramide.setFromProjectionMatrix(vp.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse));
    const vivi = attivi.filter((i) => { fermi[i] = (fermi[i] ?? 0) + dt; let v = inquadrato(i); if (v && folla?.risparmio) v = !folla.nascosto(persone[i], i, dt); persone[i].visible = v; if (!folla?.risparmio) return v; persone[i].saltata = v && fermi[i] < folla.pausa(persone[i].position.distanceTo(camera.position)); return v && !persone[i].saltata; });   // fuori inquadratura non si disegna nemmeno nelle ombre
    const vanno = inCammino(); for (const g of vanno) cammina(g, dt);
    for (const i of vivi) { const g = vanno.find((q) => q.i === i); if (g) posaCammino(g, fermi[i]); else mixer[i].update(fermi[i]); } for (const i of vivi) { sguardi[i].aggiorna(fermi[i]); fermi[i] = 0; } folla?.aggiorna(dt, piramide); } };
}
