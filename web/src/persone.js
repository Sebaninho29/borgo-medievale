// Anteprima delle persone nel borgo (prova, solo con ?persone=1): la coppia MPFB in piazza (versione "U", con le pose
// della fase 1). Con ?posa=ferma|chiacchiera|conserte|fianchi|giunte|viva cambiano posa tutte e due (senza: ferma); chi
// non ha la posa chiesta (la popolana non ha conserte, il popolano non ha viva) resta fermo.
// Modulo caricato a parte (import dinamico in main.js): senza il parametro non viene nemmeno scaricato.
// I modelli sono in public/persone/ (da strumenti/persone/mpfb_esporta.py): 512 px nel preset telefono, 1024 altrove.
// Niente collisioni col giocatore (piano delle persone, tappa 1).
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

// ============================== PARAMETRI ==============================
// posizione in coordinate Blender (x, y), sguardo = direzione in cui guarda (Blender x, y), versione =
// lettera dei file .glb in public/persone/, fase = punto di partenza
// della posa Idle (frazione della durata: i due non respirano all'unisono)
const PERSONE = [
  // lui: accanto alla Bancarella_01 (nord-est della piazza), all'angolo davanti a destra (lato est, al sole: l'altro
  // angolo e' nell'ombra del telo), oltre i sacchi a terra
  { file: 'popolano', versione: 'U', pos: [8.93, 3.57], sguardo: [-0.55, -1.0], fase: 0.0 },
  // lei: vicino alla fontana (vasca entro 3,33 m dal centro), lato est, rivolta verso chi arriva dalla Via Maestra;
  // versione S (seno 1,00 come Q): gamurra trecentesca, corpetto di lana tesa fino alla vita (un'unica forma piena,
  // niente incavo fra i seni) con allacciatura incrociata davanti, scollo tondo; fazzoletto stretto sulle spalle con
  // le punte infilate nello scollo; come N: borsellino davanti sul fianco, cordino corto e chiuso, cintura stretta alla vita
  // versione T = K e S con le pose (Idle, Chiacchiera, Conserte, Fianchi); versione U = pose col contatto (mani
  // appoggiate entro 1 cm) e Giunte; la popolana al posto di Conserte ha Giunte; versione V = U con la prova Viva
  // (ferma col peso su una gamba, mpfb_posa_viva.py)
  { file: 'popolana', versione: 'V', pos: [3.62, 1.55], sguardo: [1.0, -0.35], fase: 0.45 },
];
// ?posa=... -> nome della clip nel .glb (da strumenti/persone/mpfb_esporta.py)
const CLIP_POSA = { ferma: 'Idle', chiacchiera: 'Chiacchiera', conserte: 'Conserte', fianchi: 'Fianchi', giunte: 'Giunte', viva: 'Viva' };
const CARTE = /eyebrow|eyelashes|low-poly|short02|braid01|beard/;   // capelli, ciglia, occhi: trasparenza a taglio
// =======================================================================

// quotaSuolo(x, y): quota (m) del suolo sotto un punto in coordinate Blender, o null
export async function caricaPersone({ scena, base, telefono, quotaSuolo }) {
  const loader = new GLTFLoader();
  const px = telefono ? 512 : 1024;
  const mixer = [];
  const posa = new URLSearchParams(location.search).get('posa') || 'ferma';
  const nomeClip = CLIP_POSA[posa] || 'Idle';
  if (!CLIP_POSA[posa]) console.warn(`persone: posa "${posa}" sconosciuta (${Object.keys(CLIP_POSA).join(', ')}): uso ferma`);
  const gruppo = new THREE.Group(); gruppo.name = 'persone';
  await Promise.all(PERSONE.map(async (p) => {
    const g = await loader.loadAsync(`${base}persone/${p.versione}_mpfb_${p.file}_tel${px}.glb`);
    g.scene.traverse((o) => {
      if (!o.isMesh) return;
      o.castShadow = true; o.receiveShadow = true;
      o.frustumCulled = false;   // mesh con scheletro: la scatola di riposo non segue la posa
      const m = o.material;
      if (CARTE.test(m.name)) { m.transparent = false; m.alphaTest = 0.5; m.side = THREE.DoubleSide; m.depthWrite = true; }
      else { m.transparent = false; m.alphaTest = 0; }
    });
    const mx = new THREE.AnimationMixer(g.scene);
    const clip = g.animations.find((c) => c.name === nomeClip) || g.animations.find((c) => c.name === 'Idle') || g.animations[0];
    if (clip) { const a = mx.clipAction(clip); a.time = p.fase * clip.duration; a.play(); }
    mx.update(0);
    mixer.push(mx);
    const box = new THREE.Box3().setFromObject(g.scene, true);   // piedi alla quota del suolo
    const suolo = quotaSuolo(p.pos[0], p.pos[1]) ?? 0;
    const persona = new THREE.Group(); persona.name = `persona:${p.file}`; persona.add(g.scene);
    persona.position.set(p.pos[0], suolo - box.min.y, -p.pos[1]);
    persona.rotation.y = Math.atan2(p.sguardo[0], -p.sguardo[1]);   // il modello guarda verso Blender -y
    gruppo.add(persona);
  }));
  scena.add(gruppo);
  return {
    gruppo,
    aggiorna(dt) { for (const m of mixer) m.update(dt); },
  };
}
