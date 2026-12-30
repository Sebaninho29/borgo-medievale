// Persone Rocketbox (Copyright (c) 2020 Microsoft, licenza MIT: public/persone/rocketbox/LICENSE.md) rivestite da gente
// comune del Trecento (dicembre 2026), solo con ?modelli=otto|quattro|coppia|<nome>: in piazza, vicino alla fontana. Senza il
// parametro il modulo e i modelli non si scaricano. I .glb stanno in public/persone/rocketbox: ogni build li copia
// nel sito da sola (crediti in persone/CREDITI.md).
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { MeshBVH } from 'three-mesh-bvh';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';

// ============================== PARAMETRI ==============================
// altezza in metri (berretto e velo compresi); nella coppia, nell'ordine scritto qui, da sinistra per chi guarda
const MODELLI = [
  { nome: 'd1', altezza: 1.70 },   // donna con il velo, braccia lungo i fianchi
  { nome: 'u1', altezza: 1.80 },   // uomo con la barba, braccia lungo i fianchi
  { nome: 'u3', altezza: 1.72, largo: 1.03 },    // uomo anziano con il mantello
  { nome: 'd4', altezza: 1.64, largo: 0.97 },    // donna giovane con cuffia e grembiule
  { nome: 'u4', altezza: 1.75 },                 // garzone con la cuffia di lino e il cappuccio sulla schiena
  { nome: 'u5', altezza: 1.74, largo: 1.03 },    // mercante robusto con la veste lunga e il berretto
  { nome: 'd5', altezza: 1.61, largo: 1.03 },    // ortolana con il fazzoletto di lino
  { nome: 'd6', altezza: 1.66, largo: 0.96 },    // ragazza con il fazzoletto annodato dietro la nuca
];
const GRUPPI = { otto: ['d1', 'u1', 'u3', 'd4', 'u4', 'u5', 'd5', 'd6'], quattro: ['d1', 'u1', 'u3', 'd4'], coppia: ['d1', 'u1'] };
// ?modelli=quattro e otto: posto e punto guardato (coordinate Blender, metri), fase e velocita' del movimento. Le velocita'
// diverse e le clip di durata diversa non li fanno mai tornare in sincronia
const POSTI = {
  u1: { a: [-4.45, 1.95], guarda: [-4.95, 0.75], fase: 0.10, velocita: 1.00 },    // parlano vicino alla fontana
  d1: { a: [-4.95, 0.75], guarda: [-4.45, 1.95], fase: 0.55, velocita: 0.93 },
  d4: { a: [-8.82, 2.89], guarda: [-9.60, 3.45], fase: 0.30, velocita: 0.97 },    // davanti al banco delle stoffe
  u3: { a: [-5.30, -2.90], guarda: [-4.10, 1.20], fase: 0.80, velocita: 0.88 },   // osserva la piazza
  u4: { a: [-4.27, -6.69], guarda: [-2.60, -1.50], fase: 0.45, velocita: 0.91 },  // aspetta vicino al barile del pane
  u5: { a: [-4.88, 8.59], guarda: [-3.20, 4.20], fase: 0.20, velocita: 0.85 },    // dietro il banco dei formaggi
  d5: { a: [-11.78, -0.57], guarda: [-7.20, -0.70], fase: 0.65, velocita: 0.90, pedana: 0.26 }, // dietro il banco delle verdure, sulla pedana: la merce arriva a 1,25 m
  d6: { a: [3.85, 1.25], guarda: [10.20, 0.60], fase: 0.35, velocita: 0.95 },     // al bordo della fontana, verso la frutta
};
const INGOMBRO = 0.30;                       // raggio in metri del cilindro che ferma il visitatore
const CENTRO = [4.9, 0.3], SGUARDO = [1.0, -0.35], PASSO = 1.05;   // coordinate Blender (x, y), metri
const VERSO_ALTRO = 14;                      // nella coppia ognuno e' girato un po' verso l'altro (gradi)
const BATTITO = [1.8, 6.5], DOPPIO = 0.14;   // secondi fra un battito e l'altro; quante volte ne segue subito un secondo
const FISSA = [0.5, 3.2];                    // secondi in cui gli occhi restano fermi su un punto
const OCCHI = [7, 3];                        // ampiezza dei movimenti degli occhi (gradi: di lato, in altezza)
const PALPEBRE = { d1: 0.28, u1: 0.28, u3: 0.26, d4: 0.27, u4: 0.25, u5: 0.27, d5: 0.40, d6: 0.26 };   // quanto sono abbassate a riposo (0 = spalancate, 1 = chiuse)
// chi parla: testa e occhi cercano il viso dell'altro, con brevi sguardi altrove
const COPPIA = { u1: 'd1', d1: 'u1' };
const INSIEME = [5, 10], ALTROVE = [0.9, 2.0];   // secondi sul viso dell'altro e altrove
const VIVO = 0.15;                           // quanta parte del movimento registrato della testa resta mentre si guardano
const COLLO = 0.35;                          // parte della rotazione fatta dal collo, il resto la fa la testa
const CIELO_NEUTRO = 0.7;                    // 0 = luce del cielo com'e', 1 = del tutto grigia (solo sulle persone)
// =======================================================================

/** In ombra la luce del cielo tingeva di blu acceso anche la lana grigia: sulle persone la luce ambiente e' in parte neutra. */
function cieloNeutro(m) {
  const prima = m.onBeforeCompile, chiave = m.customProgramCacheKey?.bind(m);
  m.onBeforeCompile = (s, r) => {
    prima?.call(m, s, r);
    s.fragmentShader = s.fragmentShader.replace('#include <aomap_fragment>', `#include <aomap_fragment>
      { vec3 alb = max(material.diffuseColor, vec3(0.002)), luce = reflectedLight.indirectDiffuse / alb;
        reflectedLight.indirectDiffuse = mix(luce, vec3(dot(luce, vec3(0.2126, 0.7152, 0.0722))), ${CIELO_NEUTRO.toFixed(2)}) * alb;
        // capelli del tutto opachi (ruvidezza 1): niente riflesso grigio in controluce
        float opaco = 1.0 - 0.9 * smoothstep(0.985, 1.0, roughnessFactor); reflectedLight.directSpecular *= opaco; reflectedLight.indirectSpecular *= opaco; }`);
  };
  m.customProgramCacheKey = () => `${chiave?.() ?? ''}|cieloNeutro`;
  m.needsUpdate = true;
}

const tra = ([a, b]) => a + Math.random() * (b - a);

/** Battito irregolare (forme del viso) e piccoli scatti degli occhi (ossa), con tempi suoi per ogni persona. */
function sguardoVivo(radice, palpebre = 0) {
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
  let altro = null, ferma = tra(INSIEME), via = false, scarto = [0, 0], testa = [0, 0], mira = null;   // scarto: dove vanno gli occhi rispetto al viso dell'altro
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
    for (const [o, q] of [[ossa.Neck, COLLO], [ossa.Head, 1 - COLLO]]) {
      const y = (yf + dy * (q === COLLO ? COLLO : 1)) * RAD;
      qc.setFromAxisAngle(asse.set(Math.cos(y), 0, -Math.sin(y)), -dp * q * RAD).multiply(q1.setFromAxisAngle(SU, dy * q * RAD));
      o.parent.getWorldQuaternion(qp); o.quaternion.premultiply(qp).premultiply(qc).premultiply(qp.invert()); o.updateWorldMatrix(false, true);
    }
    const [ya, pa] = [yd + scarto[0], pd + scarto[1]];                    // agli occhi resta la differenza
    vd.set(Math.sin(ya * RAD) * Math.cos(pa * RAD), Math.sin(pa * RAD), Math.cos(ya * RAD) * Math.cos(pa * RAD)).applyQuaternion(ossa.Head.getWorldQuaternion(qm).invert());
    mira = [entro(Math.atan2(vd.dot(fianco), vd.dot(avanti)) / RAD, 22), entro(-Math.asin(vd.dot(alto)) / RAD, 14)];
    return mira;
  }
  return {
    centro, guarda, conAltro(x) { altro = x; }, get altro() { return altro; }, get mira() { return mira; }, get via() { return via; },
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
function ostacolo(x, y, z, alta) {
  const g = new THREE.CylinderGeometry(INGOMBRO, INGOMBRO, alta, 12).translate(x, y + alta / 2, z);
  g.boundsTree = new MeshBVH(g); g.computeBoundingBox(); return g;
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

export async function caricaPersone({ scena, base, quotaSuolo, aggiungiCollisore }) {
  const loader = new GLTFLoader(); loader.setMeshoptDecoder(MeshoptDecoder);
  const scelto = new URLSearchParams(location.search).get('modelli'), mixer = [], sguardi = [], ostacoli = [];
  const tutti = scelto === 'quattro' || scelto === 'otto', elenco = MODELLI.filter((m) => (GRUPPI[scelto] ?? [scelto]).includes(m.nome));
  const gruppo = new THREE.Group(), pedane = []; gruppo.name = 'persone';
  const l = Math.hypot(...SGUARDO), lato = [SGUARDO[1] / l, -SGUARDO[0] / l];   // verso la destra di chi li guarda = sinistra loro
  await Promise.all(elenco.map(async (p, i) => {
    const g = await loader.loadAsync(`${base}persone/rocketbox/${p.nome}.glb`);
    g.scene.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(g.scene, true), scala = p.altezza / (box.max.y - box.min.y);
    g.scene.traverse((o) => {
      if (!o.isMesh) return;
      o.castShadow = o.receiveShadow = true; o.frustumCulled = false;
      if (o.material.transparent) { o.material.transparent = false; o.material.alphaTest = 0.5; o.material.depthWrite = true; }   // capelli, ciglia
    });
    const materiali = new Set(); g.scene.traverse((o) => o.isMesh && materiali.add(o.material)); materiali.forEach(cieloNeutro);
    sguardi[i] = sguardoVivo(g.scene, PALPEBRE[p.nome]);
    const mx = new THREE.AnimationMixer(g.scene), clip = g.animations[0];
    if (clip) { const a = mx.clipAction(clip); const f = tutti ? POSTI[p.nome] : null; a.time = (f?.fase ?? i * 0.37 % 1) * clip.duration; a.timeScale = f?.velocita ?? 1; a.play(); }   // non tutti all'unisono
    mixer.push(mx);
    const d = (i - (elenco.length - 1) / 2) * PASSO, posto = tutti ? POSTI[p.nome] : null;
    const [x, y] = posto?.a ?? [CENTRO[0] - lato[0] * d, CENTRO[1] - lato[1] * d];
    const persona = new THREE.Group(); persona.name = `persona:${p.nome}`; persona.add(g.scene); persona.scale.set(scala * (p.largo ?? 1), scala, scala * (p.largo ?? 1));
    const suolo = quotaSuolo(x, y) ?? 0;
    const su = posto?.pedana ?? 0;
    if (su) {
      const m = new THREE.Mesh(pedana(su), new THREE.MeshStandardMaterial({ color: 0x5f4a36, roughness: 0.9 })); m.name = 'pedana';
      m.position.set(x, suolo, -y); m.castShadow = m.receiveShadow = true; scena.add(m); pedane.push(m); m.updateMatrixWorld(true);
      const c = new THREE.BoxGeometry(0.66, su, 0.90).translate(x, suolo + su / 2, -y); c.boundsTree = new MeshBVH(c); c.computeBoundingBox(); ostacoli.push(c);
    }
    persona.position.set(x, suolo + su - box.min.y * scala, -y);
    persona.rotation.y = Math.atan2(SGUARDO[0], -SGUARDO[1]) + (elenco.length > 1 ? (i ? -1 : 1) * VERSO_ALTRO * Math.PI / 180 : 0);
    if (posto) persona.rotation.y = Math.atan2(posto.guarda[0] - x, -(posto.guarda[1] - y));
    gruppo.add(persona); if (tutti) ostacoli.push(ostacolo(x, suolo, -y, p.altezza + su));
  }));
  for (const g of ostacoli) aggiungiCollisore?.(g, 'lana');   // dopo: la quota del suolo si legge senza di loro
  scena.add(gruppo);
  elenco.forEach((p, i) => { const j = elenco.findIndex((q) => q.nome === COPPIA[p.nome]); if (j >= 0) sguardi[i].conAltro(sguardi[j]); });
  let fermo = false;
  window.__personaGruppo = gruppo;   // prove
  window.__personaTempo = (t) => { fermo = t !== null; if (fermo) { for (const m of mixer) m.setTime(t); for (const s of sguardi) if (s.altro) s.applica(0, ...s.guarda(9)); } };
  window.__personaOcchi = (chiuso, x, y) => { for (const s of sguardi) s.applica(chiuso, x ?? s.mira?.[0] ?? 0, y ?? s.mira?.[1] ?? 0); };   // con il tempo fermo
  window.__personaSguardi = sguardi;
  const vestiPedane = () => {   // prende il legno grezzo dei banchi appena la citta' e' caricata
    let l = null; scena.traverse((o) => { if (!l && o.isMesh) l = [].concat(o.material).find((m) => m.name === 'legno_grezzo_web') ?? null; });
    if (l) { for (const m of pedane) m.material = l; pedane.length = 0; }
  };
  return { gruppo, aggiorna(dt) { if (pedane.length) vestiPedane(); if (fermo) return; for (const m of mixer) m.update(dt); for (const s of sguardi) s.aggiorna(dt); } };
}
