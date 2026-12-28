// Giocatore in prima persona: capsula contro le BVH delle zone (esempio "characterMovement" di three-mesh-bvh),
// tastiera + mouse (Pointer Lock) oppure comandi touch (levetta a sinistra, sguardo trascinando a destra).
import * as THREE from 'three';
import { PointerLockControls } from 'three/examples/jsm/controls/PointerLockControls.js';

const VELOCITA = 3.2, CORSA = 6.5, GRAVITA = -20, RAGGIO = 0.32;
// salita del gradino: a terra e fermato, il giocatore sale su una pedata alta al piu' GRADINO (le scale delle mura hanno
// alzate di 0,296 m) se subito davanti al piede (a RAGGIO + DAVANTI) c'e' una superficie orizzontale a quella quota
const GRADINO = 0.30, DAVANTI = 0.05;
// acqua del fossato (genera_quartiere.py, FOSSATO_ACQUA): con i piedi sotto il pelo si cammina piu' piano, fino a
// 'lento' della velocita' quando l'acqua arriva a 'pieno' m (il fondo e' 50 cm sotto il pelo)
export const ACQUA_FOSSATO = { quota: -0.9, lento: 0.5, pieno: 0.4 };

export class Giocatore {
  constructor(camera, elemento, altezza, partenza) {
    this.camera = camera; this.altezza = altezza; this.partenza = partenza.clone();
    this.pos = partenza.clone(); this.vel = new THREE.Vector3(); this.aTerra = false;
    this.segmento = new THREE.Line3(new THREE.Vector3(), new THREE.Vector3(0, -(altezza - RAGGIO), 0));
    this.tasti = {}; this.levetta = new THREE.Vector2(); this.collisori = [];
    this.controlli = new PointerLockControls(camera, elemento);
    addEventListener('keydown', (e) => { this.tasti[e.code] = true; });
    addEventListener('keyup', (e) => { this.tasti[e.code] = false; });
    addEventListener('blur', () => { this.tasti = {}; });   // Alt+Tab con W premuto: il keyup non arriva mai
    this._v = new THREE.Vector3(); this._v2 = new THREE.Vector3(); this._mossa = new THREE.Vector3();
  }

  // comandi touch: meta' sinistra = levetta, meta' destra = sguardo
  attivaTouch(elementoLevetta, pomello) {
    const tocchi = new Map(), eul = new THREE.Euler(0, 0, 0, 'YXZ');
    const giu = (e) => {
      for (const t of e.changedTouches) {
        const sinistra = t.clientX < innerWidth / 2;
        tocchi.set(t.identifier, { x0: t.clientX, y0: t.clientY, x: t.clientX, y: t.clientY, sinistra });
        if (sinistra) { elementoLevetta.style.left = `${t.clientX - 60}px`; elementoLevetta.style.top = `${t.clientY - 60}px`; elementoLevetta.style.display = 'block'; }
      }
      e.preventDefault();
    };
    const muovi = (e) => {
      for (const t of e.changedTouches) {
        const s = tocchi.get(t.identifier); if (!s) continue;
        if (s.sinistra) {
          const dx = t.clientX - s.x0, dy = t.clientY - s.y0, d = Math.min(60, Math.hypot(dx, dy)), a = Math.atan2(dy, dx);
          this.levetta.set(Math.cos(a) * d / 60, -Math.sin(a) * d / 60);
          pomello.style.transform = `translate(${Math.cos(a) * d}px, ${Math.sin(a) * d}px)`;
        } else {
          eul.setFromQuaternion(this.camera.quaternion);
          eul.y -= (t.clientX - s.x) * 0.005; eul.x = THREE.MathUtils.clamp(eul.x - (t.clientY - s.y) * 0.005, -1.4, 1.4);
          this.camera.quaternion.setFromEuler(eul);
        }
        s.x = t.clientX; s.y = t.clientY;
      }
      e.preventDefault();
    };
    const su = (e) => {
      for (const t of e.changedTouches) {
        const s = tocchi.get(t.identifier);
        if (s && s.sinistra) { this.levetta.set(0, 0); pomello.style.transform = ''; elementoLevetta.style.display = 'none'; }
        tocchi.delete(t.identifier);
      }
    };
    const c = this.controlli.domElement;
    c.addEventListener('touchstart', giu, { passive: false }); c.addEventListener('touchmove', muovi, { passive: false });
    c.addEventListener('touchend', su); c.addEventListener('touchcancel', su);
  }

  aggiorna(dt) { for (let i = 0; i < 4; i++) this._passo(dt / 4); this.camera.position.copy(this.pos); }

  _passo(dt) {
    const { _v, _v2 } = this, t = this.tasti;
    let avanti = (t.KeyW || t.ArrowUp ? 1 : 0) - (t.KeyS || t.ArrowDown ? 1 : 0) + this.levetta.y;
    let lato = (t.KeyD || t.ArrowRight ? 1 : 0) - (t.KeyA || t.ArrowLeft ? 1 : 0) + this.levetta.x;
    const intensita = Math.min(1, Math.hypot(avanti, lato));
    const mossa = this._mossa.set(0, 0, 0);
    if (intensita > 0.05) {
      let v = (t.ShiftLeft || t.ShiftRight || this.levetta.length() > 0.95) ? CORSA : VELOCITA;
      const immerso = THREE.MathUtils.clamp((ACQUA_FOSSATO.quota - (this.pos.y - this.altezza)) / ACQUA_FOSSATO.pieno, 0, 1);
      v *= 1 - (1 - ACQUA_FOSSATO.lento) * immerso;
      this.camera.getWorldDirection(_v); _v.y = 0; _v.normalize();
      _v2.crossVectors(_v, this.camera.up).normalize();
      mossa.copy(_v.multiplyScalar(avanti).addScaledVector(_v2, lato).normalize().multiplyScalar(v * intensita));
    }
    passoCapsula(this, mossa, dt, this.collisori);
    if (this.pos.y < -10) { this.pos.copy(this.partenza); this.vel.set(0, 0, 0); }
  }
}

// Un passo di fisica della capsula (gravita', spostamento orizzontale 'mossa' in m/s, spinta fuori dai triangoli,
// salita del gradino). stato = { pos (occhi), vel, aTerra, segmento }: lo usano il giocatore e il controllo delle
// trappole (trappole.js).
const _v = new THREE.Vector3(), _v2 = new THREE.Vector3(), _box = new THREE.Box3(), _seg = new THREE.Line3();
const _p0 = new THREE.Vector3(), _prova = { pos: new THREE.Vector3(), segmento: null }, _ray = new THREE.Ray();

// spinta che porta la capsula di 'stato' fuori dai triangoli dei collisori (restituita in _v, non applicata)
function spinta(stato, collisori) {
  _seg.copy(stato.segmento); _seg.start.add(stato.pos); _seg.end.add(stato.pos);
  _box.makeEmpty(); _box.expandByPoint(_seg.start); _box.expandByPoint(_seg.end);
  _box.min.addScalar(-RAGGIO); _box.max.addScalar(RAGGIO);
  for (const geo of collisori) {
    if (!geo.boundingBox.intersectsBox(_box)) continue;
    geo.boundsTree.shapecast({
      intersectsBounds: (b) => b.intersectsBox(_box),
      intersectsTriangle: (tri) => {
        const d = tri.closestPointToSegment(_seg, _v, _v2);
        if (d < RAGGIO) {
          const dir = _v2.sub(_v).normalize();
          _seg.start.addScaledVector(dir, RAGGIO - d); _seg.end.addScaledVector(dir, RAGGIO - d);
        }
      },
    });
  }
  return _v.subVectors(_seg.start, stato.pos);
}

export function passoCapsula(stato, mossa, dt, collisori) {
  const eraATerra = stato.aTerra; _p0.copy(stato.pos);
  stato.vel.y += stato.aTerra ? 0 : dt * GRAVITA;
  stato.pos.addScaledVector(stato.vel, dt);
  stato.pos.addScaledVector(mossa, dt);
  const delta = spinta(stato, collisori);
  stato.aTerra = delta.y > Math.abs(dt * stato.vel.y * 0.25);
  const off = Math.max(0, delta.length() - 1e-5); delta.normalize().multiplyScalar(off);
  stato.pos.add(delta);
  if (!stato.aTerra) { delta.normalize(); stato.vel.addScaledVector(delta, -delta.dot(stato.vel)); }
  else stato.vel.set(0, 0, 0);
  // salita del gradino: solo se il passo e' andato avanti meno di meta' del voluto e se sotto i piedi c'e' davvero un
  // appoggio (abbassata di 3 cm, la capsula viene rispinta in su): premuta contro una parete, aTerra puo' risultare
  // vero anche sospesa, e si salirebbe a scalini su qualsiasi cosa
  const mx = mossa.x * dt, mz = mossa.z * dt, voluto = Math.hypot(mx, mz);
  if (!eraATerra || voluto < 1e-6) return;
  if (((stato.pos.x - _p0.x) * mx + (stato.pos.z - _p0.z) * mz) / voluto > voluto * 0.5) return;
  // pedata davanti al piede: raggio verticale verso il basso da GRADINO + 5 cm sopra i piedi; deve trovare una faccia
  // rivolta in su fra 2 cm e GRADINO sopra i piedi (dentro una cassa o una panca il raggio arriva a terra: niente pedata)
  const piedi = _p0.y + stato.segmento.end.y - RAGGIO, k = (RAGGIO + DAVANTI) / voluto;
  _ray.direction.set(0, -1, 0);
  const quota = (k) => {
    _ray.origin.set(_p0.x + mx * k, piedi + GRADINO + 0.05, _p0.z + mz * k); let primo = null;
    for (const geo of collisori) {
      if (!geo.boundingBox.containsPoint(_ray.origin) && !_ray.intersectsBox(geo.boundingBox)) continue;
      const hit = geo.boundsTree.raycastFirst(_ray, THREE.DoubleSide, 0, GRADINO + 0.05);
      if (hit && (!primo || hit.distance < primo.distance)) primo = hit;
    }
    return primo && primo.face.normal.y >= 0.7 ? _ray.origin.y - primo.distance - piedi : -1;
  };
  const alzata = quota(k), pedata = alzata >= 0.02 && alzata <= GRADINO + 0.005;
  // premuto contro una parete appena inclinata (la pancia di una botte) il passo spingeva in su senza andare avanti, e a
  // forza di passi ci si arrampicava: se si sale piu' del doppio di quanto si avanza, e davanti non c'e' una pedata, il
  // passo si annulla
  const salito = stato.pos.y - _p0.y;
  if (!pedata && salito > 5e-4 && salito > 2 * Math.hypot(stato.pos.x - _p0.x, stato.pos.z - _p0.z)) { stato.pos.copy(_p0); stato.vel.set(0, 0, 0); stato.aTerra = true; return; }
  if (!pedata) return;
  _prova.segmento = stato.segmento;
  _prova.pos.set(_p0.x, _p0.y - 0.03, _p0.z);
  if (spinta(_prova, collisori).y < 0.02) return;
  // alzati fin sopra la pedata e fai il passo intero: se si avanza quasi tutto, la si sale (poi ci si posa col peso)
  _prova.pos.set(_p0.x + mx, _p0.y + alzata + 0.01, _p0.z + mz);
  const d = spinta(_prova, collisori);
  if (((_prova.pos.x + d.x - _p0.x) * mx + (_prova.pos.z + d.z - _p0.z) * mz) / voluto > voluto * 0.8 && d.y > -0.01) {
    stato.pos.copy(_prova.pos).add(d); stato.vel.set(0, 0, 0); stato.aTerra = false;
  }
}
export const FISICA = { VELOCITA, CORSA, RAGGIO, GRADINO };
