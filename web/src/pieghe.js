// Pieghe della tunica dell'anziano mentre cammina (31/12/2026). La lana si raccoglie dove la gamba non la tende: pieghe dalla
// cintura all'orlo, vere (la maglia si alza, verso fuori) e con i solchi piu' scuri, cosi' si leggono anche in ombra. Da fermo
// svaniscono: resta la tunica approvata. Valgono solo per i punti mossi dalle ossa della gonna (gonna.js).
import * as THREE from 'three';
const ALTE = 0.013, SOLCO = 0.50;       // m: altezza all'orlo; quanto e' scuro il fondo (0-1)
const RILIEVO = 1.5;                    // quanto pesano nella luce rispetto alla loro altezza vera
const NASCE = 0.45, SVANISCE = 1.1;     // s: quando parte, quando si ferma
const GLSL = /* glsl */`
float profiloPiega(vec2 q) {   // q.x = giro 0-1 (periodico), q.y = 0 cintura, 1 orlo
  float t = q.x * 6.2831853, p = q.x * 11.0 + 0.34 * sin(t * 2.0 + 1.3) + 0.22 * sin(t * 3.0 + 4.0) + 0.16 * (1.0 - q.y) * sin(t * 2.0 + 2.0);
  float c = 0.5 + 0.5 * cos(6.2831853 * p); return c * (0.35 + 0.65 * c) * (0.72 + 0.28 * sin(t * 5.0 + 0.7));
}
float forzaPiega(vec2 q) { float x = q.x * 20.0, i = floor(x); int a = int(mod(i, 20.0)), b = int(mod(i + 1.0, 20.0)); return mix(uTese[a], uTese[b], smoothstep(0.0, 1.0, x - i)) * pow(clamp(q.y, 0.0, 1.0), 0.65) * smoothstep(0.10, 0.36, q.y); }`;

// Il sole filtrava dove una piega lo prende di taglio (la riga chiara dentro il mantello e sul suo bordo): la luce diretta vale
// solo se la faccia vera, non la normale ammorbidita, guarda il sole. Dentro con piu' margine: li' la stoffa e' quasi sempre in ombra.
const DENTRO = [0.25, 0.55], FUORI = [0.0, 0.10], CIELO_DENTRO = 0.5;   // il riflesso del cielo, sotto il telo, arriva a meta'
const LUCE = /* glsl */`
#if NUM_SUN_LIGHTS > 0
if (vPiega.w > -0.5 && (!gl_FrontFacing || vPiega.w == 0.0)) { float s = dot(normalize(cross(dFdx(vViewPosition), dFdy(vViewPosition))), sunLights[0].direction), q = gl_FrontFacing ? smoothstep(${FUORI[0].toFixed(2)}, ${FUORI[1].toFixed(2)}, s) : smoothstep(${DENTRO[0].toFixed(2)}, ${DENTRO[1].toFixed(2)}, s);
  reflectedLight.directDiffuse *= q; reflectedLight.directSpecular *= q; if (!gl_FrontFacing) reflectedLight.indirectSpecular *= ${CIELO_DENTRO.toFixed(2)}; }
#endif`;

export class Pieghe {
  constructor(radice, gonna) {
    this.gonna = gonna; this.tese = { value: new Float32Array(20) }; this.via = 0; const { nc, nr } = gonna;
    radice.traverse((o) => {
      if (!o.isSkinnedMesh || o.geometry.attributes.piega) return; const g = o.geometry, N = o.skeleton.bones.map((b) => /^gonna_(\d+)_(\d+)$/.exec(b.name)), si = g.attributes.skinIndex, sw = g.attributes.skinWeight, n = si.count, q = new Float32Array(n * 4); let c = 0;
      for (let i = 0; i < n; i++) { let x = 0, y = 0, r = 0, w = 0; for (let k = 0; k < 4; k++) { const m = N[si.getComponent(i, k)], p = sw.getComponent(i, k); if (!m || !p) continue; const a = m[2] / nc * Math.PI * 2; x += p * Math.cos(a); y += p * Math.sin(a); r += p * m[1] / (nr - 1); w += p; } if (w > 0.5) { q[i * 4] = Math.cos(Math.atan2(y, x)); q[i * 4 + 1] = Math.sin(Math.atan2(y, x)); q[i * 4 + 2] = r / w; q[i * 4 + 3] = 1; c++; } }
      if (!c) return;
      const lana = (i) => { let w = 0; for (let k = 0; k < 4; k++) if (/^mant_/.test(o.skeleton.bones[si.getComponent(i, k)].name)) w += sw.getComponent(i, k); return w > 0.5; };
      // borsa e coda della cintura hanno le stesse ossa ma non arrivano all'orlo: fuori
      const P = g.attributes.position, pa = Int32Array.from({ length: n }, (_, i) => i), f = (i) => { while (pa[i] !== i) i = pa[i] = pa[pa[i]]; return i; }, H = new Map(), ix = g.index.array;
      for (let i = 0; i < n; i++) { const k = `${P.getX(i).toFixed(4)},${P.getY(i).toFixed(4)},${P.getZ(i).toFixed(4)}`; if (H.has(k)) pa[f(i)] = f(H.get(k)); else H.set(k, i); }
      for (let t = 0; t < ix.length; t += 3) { pa[f(ix[t + 1])] = f(ix[t]); pa[f(ix[t + 2])] = f(ix[t]); } const giu = new Float32Array(n); for (let i = 0; i < n; i++) giu[f(i)] = Math.max(giu[f(i)], q[i * 4 + 2]); for (let i = 0; i < n; i++) if (giu[f(i)] < 0.8) q[i * 4 + 3] = 0;
      // attorno a borsa e coda la stoffa resta liscia: le pieghe non passano davanti al cuoio
      const cuoio = []; for (let i = 0; i < n; i++) if (giu[f(i)] < 0.8 && q[i * 4 + 2] > 0) cuoio.push(i);
      for (let i = 0; i < n; i++) if (q[i * 4 + 3]) { let d = 1; for (const k of cuoio) d = Math.min(d, Math.hypot(P.getX(k) - P.getX(i), P.getY(k) - P.getY(i), P.getZ(k) - P.getZ(i))); q[i * 4 + 3] = THREE.MathUtils.smoothstep(d, 0.03, 0.09); }
      for (let i = 0; i < n; i++) if (!q[i * 4 + 3] && !lana(i) && !(giu[f(i)] >= 0.8)) q[i * 4 + 3] = -1;   // cuoio, calzoni, busto: niente pieghe e luce normale
      g.setAttribute('piega', new THREE.BufferAttribute(q, 4)); this.vesti(o.material);
    });
  }
  vesti(m) {
    const prima = m.onBeforeCompile, chiave = m.customProgramCacheKey.bind(m), tese = this.tese;
    m.onBeforeCompile = (s, r) => {
      prima.call(m, s, r); s.uniforms.uTese = tese;
      s.vertexShader = s.vertexShader.replace('#include <common>', `#include <common>\nattribute vec4 piega; varying vec4 vPiega; uniform float uTese[20];${GLSL}`)
        .replace('#include <begin_vertex>', `#include <begin_vertex>\nvPiega = piega; if (piega.w > 0.0) { vec2 q = vec2(fract(atan(piega.y, piega.x) / 6.2831853 + 1.0), piega.z); transformed += normalize(objectNormal) * profiloPiega(q) * forzaPiega(q) * piega.w * ${ALTE.toFixed(4)}; }`);
      s.fragmentShader = s.fragmentShader.replace('#include <common>', `#include <common>\nvarying vec4 vPiega; uniform float uTese[20];${GLSL}`)
        .replace('#include <color_fragment>', `#include <color_fragment>\nfloat piegaD = 0.0; if (vPiega.w > 0.0) { vec2 q = vec2(fract(atan(vPiega.y, vPiega.x) / 6.2831853 + 1.0), vPiega.z); float f = forzaPiega(q) * vPiega.w, h = profiloPiega(q);
          piegaD = (profiloPiega(q + vec2(0.004, 0.0)) - profiloPiega(q - vec2(0.004, 0.0))) * f * ${(ALTE * RILIEVO / (0.008 * 1.25)).toFixed(4)}; diffuseColor.rgb *= 1.0 - ${SOLCO.toFixed(3)} * f * (1.0 - smoothstep(0.0, 0.55, h)) + 0.26 * f * smoothstep(0.30, 0.90, h); }`)
        .replace('#include <lights_fragment_end>', `#include <lights_fragment_end>${LUCE}`)
        .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>\nif (vPiega.w > 0.0) { vec3 su = (viewMatrix * vec4(0.0, 1.0, 0.0, 0.0)).xyz, lato = normalize(cross(su, normal) + vec3(1e-5)); normal = normalize(normal - lato * piegaD); }`);
    };
    m.customProgramCacheKey = () => `${chiave()}|pieghe`; m.needsUpdate = true;
  }
  /** cammina: sta camminando? Dove la gamba spinge la stoffa e' tesa (poche pieghe), dove rientra si raccoglie */
  aggiorna(dt, cammina, salto) {
    const { W, r0, nc, nr } = this.gonna, t = this.tese.value; this.via += ((cammina ? 1 : 0) - this.via) * (salto ? 1 : 1 - Math.exp(-dt / (cammina ? NASCE : SVANISCE))); if (this.via < 0.004) this.via = 0;
    for (let i = 0; i < nc; i++) { let d = 0; for (let j = nr - 3; j < nr; j++) d += (W[j * nc + i] - r0[j * nc + i]) / 3; const f = Math.max(0.62, Math.min(1.2, 1.0 - d * 6)); this.f ??= new Float32Array(nc).fill(0.7); this.f[i] += (f - this.f[i]) * (salto ? 1 : 1 - Math.exp(-dt / 0.14)); t[i] = this.f[i] * this.via; }
  }
}
