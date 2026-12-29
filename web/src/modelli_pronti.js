// Persone Rocketbox (Copyright (c) 2020 Microsoft, licenza MIT: public/persone/rocketbox/LICENSE.md) rivestite da gente
// comune del Trecento (dicembre 2026), solo con ?modelli=coppia|<nome>: in piazza, vicino alla fontana. Senza il
// parametro il modulo e i modelli non si scaricano. I .glb stanno in public/persone/rocketbox: ogni build li copia
// nel sito da sola (crediti in persone/CREDITI.md).
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';

// ============================== PARAMETRI ==============================
// altezza in metri (berretto e velo compresi); nella coppia, nell'ordine scritto qui, da sinistra per chi guarda
const MODELLI = [
  { nome: 'd1', altezza: 1.70, coppia: true },   // donna con il velo, braccia lungo i fianchi
  { nome: 'u1', altezza: 1.80, coppia: true },   // uomo con la barba, braccia lungo i fianchi
];
const CENTRO = [4.9, 0.3], SGUARDO = [1.0, -0.35], PASSO = 1.05;   // coordinate Blender (x, y), metri
const VERSO_ALTRO = 14;                      // nella coppia ognuno e' girato un po' verso l'altro (gradi)
const BATTITO = [1.8, 6.5], DOPPIO = 0.14;   // secondi fra un battito e l'altro; quante volte ne segue subito un secondo
const FISSA = [0.5, 3.2];                    // secondi in cui gli occhi restano fermi su un punto
const OCCHI = [7, 3];                        // ampiezza dei movimenti degli occhi (gradi: di lato, in altezza)
const CIELO_NEUTRO = 0.7;                    // 0 = luce del cielo com'e', 1 = del tutto grigia (solo sulle persone)
// =======================================================================

/** In ombra la luce del cielo tingeva di blu acceso anche la lana grigia: sulle persone la luce ambiente e' in parte neutra. */
function cieloNeutro(m) {
  const prima = m.onBeforeCompile, chiave = m.customProgramCacheKey?.bind(m);
  m.onBeforeCompile = (s, r) => {
    prima?.call(m, s, r);
    s.fragmentShader = s.fragmentShader.replace('#include <aomap_fragment>', `#include <aomap_fragment>
      { vec3 alb = max(material.diffuseColor, vec3(0.002)), luce = reflectedLight.indirectDiffuse / alb;
        reflectedLight.indirectDiffuse = mix(luce, vec3(dot(luce, vec3(0.2126, 0.7152, 0.0722))), ${CIELO_NEUTRO.toFixed(2)}) * alb; }`);
  };
  m.customProgramCacheKey = () => `${chiave?.() ?? ''}|cieloNeutro`;
  m.needsUpdate = true;
}

const tra = ([a, b]) => a + Math.random() * (b - a);

/** Battito irregolare (forme del viso) e piccoli scatti degli occhi (ossa), con tempi suoi per ogni persona. */
function sguardoVivo(radice) {
  const forme = [], occhi = [];
  radice.traverse((o) => {
    for (const [n, i] of Object.entries(o.morphTargetDictionary ?? {})) if (/EyeBlink(Left|Right)$/.test(n)) forme.push([o.morphTargetInfluences, i]);
    if (o.isBone && /[LR]Eye$/.test(o.name)) {   // assi "su" e "di lato" della persona, visti dalla testa
      const q = o.parent.getWorldQuaternion(new THREE.Quaternion()).invert();
      occhi.push({ o, fermo: o.quaternion.clone(), su: new THREE.Vector3(0, 1, 0).applyQuaternion(q), lato: new THREE.Vector3(1, 0, 0).applyQuaternion(q) });
    }
  });
  let attesa = tra(BATTITO), t = -1, scatto = tra(FISSA), da = [0, 0], a = [0, 0], s = 1;
  const q1 = new THREE.Quaternion(), q2 = new THREE.Quaternion(), RAD = Math.PI / 180;
  const applica = (chiuso, x, y) => {
    for (const [v, i] of forme) v[i] = chiuso;
    for (const { o, fermo, su, lato } of occhi) o.quaternion.copy(q1.setFromAxisAngle(su, x * RAD)).multiply(q2.setFromAxisAngle(lato, y * RAD)).multiply(fermo);
  };
  return {
    forme: forme.length, occhi: occhi.length, applica,
    aggiorna(dt) {
      if (t < 0 && (attesa -= dt) <= 0) t = 0;
      let chiuso = 0;
      if (t >= 0) {   // giu' in 80 ms, chiusi 40, su in 160
        t += dt; chiuso = t < 0.08 ? t / 0.08 : t < 0.12 ? 1 : Math.max(0, 1 - (t - 0.12) / 0.16); chiuso *= chiuso * (3 - 2 * chiuso);
        if (t > 0.28) { t = -1; attesa = Math.random() < DOPPIO ? 0.12 : tra(BATTITO); }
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

export async function caricaPersone({ scena, base, quotaSuolo }) {
  const loader = new GLTFLoader(); loader.setMeshoptDecoder(MeshoptDecoder);
  const scelto = new URLSearchParams(location.search).get('modelli'), mixer = [], sguardi = [];
  const elenco = scelto === 'coppia' ? MODELLI.filter((m) => m.coppia) : MODELLI.filter((m) => m.nome === scelto);
  const gruppo = new THREE.Group(); gruppo.name = 'persone';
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
    sguardi[i] = sguardoVivo(g.scene);
    const mx = new THREE.AnimationMixer(g.scene), clip = g.animations[0];
    if (clip) { const a = mx.clipAction(clip); a.time = (i * 0.37 % 1) * clip.duration; a.play(); }   // non tutti all'unisono
    mixer.push(mx);
    const d = (i - (elenco.length - 1) / 2) * PASSO, x = CENTRO[0] - lato[0] * d, y = CENTRO[1] - lato[1] * d;
    const persona = new THREE.Group(); persona.name = `persona:${p.nome}`; persona.add(g.scene); persona.scale.setScalar(scala);
    persona.position.set(x, (quotaSuolo(x, y) ?? 0) - box.min.y * scala, -y);
    persona.rotation.y = Math.atan2(SGUARDO[0], -SGUARDO[1]) + (elenco.length > 1 ? (i ? -1 : 1) * VERSO_ALTRO * Math.PI / 180 : 0);
    gruppo.add(persona);
  }));
  scena.add(gruppo);
  let fermo = false;
  window.__personaGruppo = gruppo;   // prove
  window.__personaTempo = (t) => { fermo = t !== null; if (fermo) for (const m of mixer) m.setTime(t); };
  window.__personaOcchi = (chiuso, x = 0, y = 0) => { for (const s of sguardi) s.applica(chiuso, x, y); };   // con il tempo fermo
  window.__personaSguardi = sguardi;
  return { gruppo, aggiorna(dt) { if (fermo) return; for (const m of mixer) m.update(dt); for (const s of sguardi) s.aggiorna(dt); } };
}
