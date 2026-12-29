// Campagna fuori dal fossato: un terreno solo (prato, strade sterrate, campi: una draw call), i due poderi e i pagliai con
// i materiali del borgo raccolti in uno solo (texture a strati: una draw call per podere, una per i pagliai), gli
// alberi come cartelli girati verso chi guarda (una draw call; entro la distanza del preset diventano modelli veri) e i
// ciuffi d'erba e fiori lungo le strade (una draw call). Dati: esporta_campagna.py + npm run campagna.
// Le ombre degli alberi lontani sono disegnate qui, all'avvio, in una texture stesa sul terreno: niente da scaricare.
import * as THREE from 'three';
import { MeshBVH } from 'three-mesh-bvh';
import { ventoChioma, fogliaPiatta, inFloat, leggiJSON, opzioniTexture, pausa, uniformiAO, INTONACO_GLSL, SASSI_GLSL, TONO_GLSL, VETRO, SCHIARISCI, uniformiBase } from './citta.js';

const DENSITA = 0.0018;                 // foschia, come la nebbia dei preset da PC (main.js)
const BORGO = { x: 10, z: 0, r: 104 };  // disco delle mura (three x, z)
const OMBRE = { lato: 900, px: 1024, forza: 0.5 };   // texture delle ombre: metri coperti (centro nel borgo), pixel
// albero vicino e cartello lontano devono essere lo stesso albero: scala del modello (la sua chioma sporgeva oltre la
// sagoma) e luce della chioma, tarate con gli scatti a coppie
// dentro le mura (querciab, melob, siepe): verde piu' spento e meno giallo, vicino a quello che ha la campagna da lontano
const PARI = { querciab: { scala: [0.97, 0.95, 0.97], luce: 1.06 }, melob: { scala: [0.97, 0.96, 0.97], luce: 0.95 }, siepe: { scala: [1, 1, 1], luce: 1.3 },
  quercia: { scala: [0.96, 0.92, 0.96], luce: 1.52 }, pioppo: { scala: [0.93, 0.98, 0.93], luce: 1.38 }, melo: { scala: [0.96, 0.94, 0.96], luce: 1.22 }, biancospino: { scala: [1, 0.96, 1], luce: 1.06 } };
const SIEPE_VISTA = 45;   // m: piu' lontano basta il nucleo, che ha lo stesso fogliame nell'immagine
// chiome che si guardano da un metro: i ciuffi visti di taglio (foglie stirate) spariscono, il verde perde un po' di saturazione
function pulita(sh) {
  sh.fragmentShader = sh.fragmentShader.replace('#include <map_fragment>', `#include <map_fragment>
    { vec3 nT = normalize(cross(dFdx(vViewPosition), dFdy(vViewPosition))); diffuseColor.a *= smoothstep(0.12, 0.34, abs(dot(nT, normalize(vViewPosition))));
      diffuseColor.rgb = mix(diffuseColor.rgb, vec3(dot(diffuseColor.rgb, vec3(0.3, 0.6, 0.1))) * vec3(0.96, 1.0, 0.9), 0.22); }`);
}
const PRATO_MEDIO = 'vec3(0.0645, 0.0743, 0.0046)', TERRA_MEDIA = 'vec3(0.3256, 0.1834, 0.0887)';
const RUMORE = `
float hashC(vec2 p) { p = fract(p * vec2(0.1031, 0.1030)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.x); }
float rumoreC(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hashC(i), hashC(i + vec2(1.0, 0.0)), f.x), mix(hashC(i + vec2(0.0, 1.0)), hashC(i + vec2(1.0, 1.0)), f.x), f.y); }`;

// telefono: la nebbia del borgo e' piena a 150 m; la campagna ha la sua foschia, piu' lunga, tranne dove lo sguardo
// attraversa il borgo gia' svanito (li' le colline si vedrebbero attraverso le case) e quando ci si allontana dal borgo
function foschia(sh, vista, uniformi) {
  if (!vista) return;
  sh.uniforms.uLontano = uniformi.uLontano;
  if (!sh.vertexShader.includes('varying vec3 vMondo;')) sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vMondo;')
    .replace('#include <fog_vertex>', '#include <fog_vertex>\nvMondo = cameraPosition + transpose(mat3(viewMatrix)) * mvPosition.xyz;');
  sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nuniform float uLontano;' + (sh.fragmentShader.includes('varying vec3 vMondo;') ? '' : '\nvarying vec3 vMondo;'))
    .replace('#include <fog_fragment>', `{
      float dN = vFogDepth, chiara = 1.0 - exp(-dN * dN * ${(DENSITA * DENSITA).toExponential(4)});
      float borgo = pow(smoothstep(fogNear, fogFar, dN), ${vista.esponente.toFixed(2)});
      vec2 cN = vec2(${BORGO.x.toFixed(1)}, ${BORGO.z.toFixed(1)}) - cameraPosition.xz, vN = normalize(vMondo.xz - cameraPosition.xz);
      float bN = dot(cN, vN), lN = abs(cN.x * vN.y - cN.y * vN.x), mN = sqrt(max(0.0, ${(BORGO.r * BORGO.r).toFixed(1)} - lN * lN));
      float dietro = smoothstep(0.0, 22.0, ${BORGO.r.toFixed(1)} - lN) * smoothstep(100.0, 150.0, bN + mN) * step(bN - mN, dN);
      gl_FragColor.rgb = mix(gl_FragColor.rgb, coloreNebbia(vFogDir), mix(chiara, max(chiara, borgo), max(dietro, uLontano)));
    }`);
}

export class Campagna {
  constructor(citta, vista) { this.citta = citta; this.vista = vista; this.uniformi = { uLontano: { value: 0 } }; this.tempo = 1; this.vicini = 0; }

  async carica(dirSole) {
    const base = this.citta.base + 'campagna/', D = await leggiJSON(base + 'campagna.json'); this.dati = D;
    const z = typeof DecompressionStream !== 'undefined', nome = z ? 'terreno.z' : 'terreno.bin';
    const buf = await fetch(base + nome).then((r) => { if (!r.ok) throw new Error('campagna/' + nome + ': ' + r.status); return z ? new Response(r.body.pipeThrough(new DecompressionStream('deflate'))).arrayBuffer() : r.arrayBuffer(); });
    const car = new THREE.TextureLoader(this.citta.loader.manager);
    const tex = async (f, flip = true) => { const t = await car.loadAsync(this.citta.base + f); t.colorSpace = THREE.SRGBColorSpace; t.flipY = flip; t.anisotropy = opzioniTexture.anisotropia; return t; };
    const [prato, terra, sagome, foglie, corteccia, glb, glbCase] = await Promise.all([tex('tex/' + D.prato), tex('tex/' + D.terra), tex('campagna/tex/sagome.webp'),
      tex('campagna/tex/foglie.webp', false), tex('campagna/tex/corteccia.webp', false), this.citta.loader.loadAsync(base + 'alberi.glb'), this.citta.loader.loadAsync(base + 'case.glb')]);
    for (const t of [prato, terra, corteccia]) t.wrapS = t.wrapT = THREE.RepeatWrapping;
    car.load(base + 'base_muri.webp', (t) => { t.colorSpace = THREE.NoColorSpace; t.generateMipmaps = false; t.minFilter = THREE.LinearFilter; uniformiBase.uBaseMuri.value = t; const [x, y, l, a] = D.base.riquadro; uniformiBase.uBaseRett.value.set(x, y, 1 / l, 1 / a); });
    const n = D.vertici; let o = 0; const pezzo = (T, k) => { const a = new T(buf, o, k); o += k * T.BYTES_PER_ELEMENT; return a; };
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(pezzo(Float32Array, n * 3), 3)); g.setAttribute('aStrada', new THREE.BufferAttribute(pezzo(Float32Array, n * 3), 3));
    g.setAttribute('aTinta', new THREE.BufferAttribute(pezzo(Uint8Array, n * 4), 4, true)); g.setAttribute('aCampo', new THREE.BufferAttribute(pezzo(Uint8Array, n * 4), 4, true)); g.setAttribute('normal', new THREE.BufferAttribute(pezzo(Int8Array, n * 4), 4, true));
    g.setIndex(new THREE.BufferAttribute(pezzo(Uint16Array, D.indici), 1)); g.computeBoundingSphere();
    this.terreno = new THREE.Mesh(g, this.materialeTerreno(prato, terra, this.ombre(dirSole)));
    this.terreno.name = 'campagna:terreno'; this.terreno.receiveShadow = true; this.citta.scena.add(this.terreno);
    this.collisione(g); await this.poderi(glbCase.scene, car);
    this.cartelli(sagome); this.ciuffi(sagome); this.modelli(glb.scene, foglie, corteccia);
  }

  // ombre a terra di alberi, casolari e pagliai (il sole e' fermo): ellissi morbide allungate dalla parte opposta al sole
  ombre(dirSole) {
    const c = document.createElement('canvas'); c.width = c.height = OMBRE.px; const x = c.getContext('2d'), k = OMBRE.px / OMBRE.lato;
    x.fillStyle = '#fff'; x.fillRect(0, 0, OMBRE.px, OMBRE.px);
    const h = Math.hypot(dirSole.x, dirSole.z), dx = -dirSole.x / h, dz = -dirSole.z / h, cot = h / dirSole.y, ang = Math.atan2(dz, dx);
    const macchia = (px, pz, alto, largo, spesso, forza) => {   // centro a 'alto' m da terra, mezza larghezza, mezza altezza
      x.save(); x.translate((px + dx * alto * cot - BORGO.x) * k + OMBRE.px / 2, (pz + dz * alto * cot - BORGO.z) * k + OMBRE.px / 2); x.rotate(ang); x.scale(Math.hypot(largo, spesso * cot) * k, largo * k);
      const g = x.createRadialGradient(0, 0, 0, 0, 0, 1.15); g.addColorStop(0, `rgba(0,0,0,${forza})`); g.addColorStop(0.6, `rgba(0,0,0,${forza * 0.85})`); g.addColorStop(1, 'rgba(0,0,0,0)');
      x.fillStyle = g; x.beginPath(); x.arc(0, 0, 1.15, 0, 7); x.fill(); x.restore();
    };
    for (const [v, a] of Object.entries(this.dati.alberi)) for (const [px, , pz, , s, sz] of this.dati.piante[v] || []) {
      const l = (a.semi[0] + a.semi[1]) / 2 * s * 1.05; macchia(px, pz, a.centro[2] * sz, l, a.semi[2] * sz, 0.85);
      if (a.h > 4) macchia(px, pz, 0.2, 0.9 * s, 0.4, 0.7);
    }
    for (const [px, pz, l, h2] of this.dati.ombre || []) { macchia(px, pz, h2 * 0.45, l, h2 * 0.45, 0.9); macchia(px, pz, 0, l * 1.1, 0.3, 0.6); }
    const t = new THREE.CanvasTexture(c); t.flipY = false; t.anisotropy = opzioniTexture.anisotropia; return t;
  }

  // texture a strati (tutte le immagini in una sola): stesso lato per tutte, gia' girate con v verso l'alto
  async strati(car, file, lato, colore) {
    const c = document.createElement('canvas'); c.width = c.height = lato; const x = c.getContext('2d', { willReadFrequently: true }), dati = new Uint8Array(lato * lato * 4 * file.length);
    for (const [i, f] of file.entries()) { const t = await car.loadAsync(this.citta.base + f); x.setTransform(1, 0, 0, -1, 0, lato); x.clearRect(0, 0, lato, lato); x.drawImage(t.image, 0, 0, lato, lato); dati.set(x.getImageData(0, 0, lato, lato).data, i * lato * lato * 4); t.dispose(); await pausa(); }
    const a = new THREE.DataArrayTexture(dati, lato, lato, file.length); Object.assign(a, { wrapS: THREE.RepeatWrapping, wrapT: THREE.RepeatWrapping, minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter, generateMipmaps: true, anisotropy: opzioniTexture.anisotropia, colorSpace: colore ? THREE.SRGBColorSpace : THREE.NoColorSpace, needsUpdate: true });
    a.onUpdate = () => { a.image.data = null; a.onUpdate = null; };   // copiata nella scheda video: la memoria si libera
    return a;
  }

  // poderi e pagliai: un materiale solo che rifa' quelli del borgo (citta.js, conAO) strato per strato
  async poderi(radice, car) {
    const M = this.dati.materiali, dif = [...new Set(M.map((m) => m.diff).filter(Boolean))], nor = [...new Set(M.map((m) => m.nor).filter(Boolean))], l = this.citta.texRidotte ? 512 : 1024;
    const tD = await this.strati(car, dif, l, true), tN = await this.strati(car, nor, l / 2, false), n = M.length;
    const tipo = (m) => /^intonaco/.test(m.nome) ? 1 : /^pietra_(muro|blocchi)/.test(m.nome) ? 2 : /^mattoni/.test(m.nome) ? 3 : /^vetro/.test(m.nome) ? 4 : /^interno_buio/.test(m.nome) ? 5 : m.nome === 'pagliaio_fili' ? 6 : m.nome === 'pagliaio' ? 7 : 0;
    const uA = M.map((m) => new THREE.Vector4(m.diff ? dif.indexOf(m.diff) : -1, m.nor ? nor.indexOf(m.nor) : -1, m.scala, m.forza)), uB = M.map((m) => { const k = SCHIARISCI[m.nome] || 1, c = m.nome.startsWith('vetro') ? [0.012, 0.016, 0.02] : m.colore; return new THREE.Vector4(c[0] * k, c[1] * k, c[2] * k, m.ruvido); }), uT = M.map(tipo);
    const strato = `flat varying int vMat; varying vec2 vUvC; uniform vec4 uA[${n}]; uniform vec4 uB[${n}]; uniform int uT[${n}]; uniform mediump sampler2DArray uDiff; uniform mediump sampler2DArray uNor;\n`;
    const vtx = (s) => s.replace('#include <common>', '#include <common>\nattribute vec4 _mat; attribute vec2 _uv; flat varying int vMat; varying vec2 vUvC;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvMat = int(_mat.x + 0.5); vUvC = _uv / 512.0;');
    const sassi = SASSI_GLSL.replace('sassiColore(sampler2D t, vec2 uv, vec3 P)', 'sassiColore(mediump sampler2DArray t, float s, vec2 uv, vec3 P)').replace('sassiNormale(sampler2D t, vec2 uv)', 'sassiNormale(mediump sampler2DArray t, float s, vec2 uv)').replace(/textureGrad\(t, (.*?), gDx, gDy\)/g, 'textureGrad(t, vec3($1, s), gDx, gDy)');
    const fai = (doppio) => { const m = new THREE.MeshStandardMaterial({ roughness: 1, side: doppio ? THREE.DoubleSide : THREE.FrontSide }); m.name = doppio ? 'campagna_pagliai' : 'campagna_poderi';
      m.onBeforeCompile = (sh) => {
        Object.assign(sh.uniforms, { uA: { value: uA }, uB: { value: uB }, uT: { value: uT }, uDiff: { value: tD }, uNor: { value: tN }, uForzaAO: uniformiAO.forza, uAODiretta: uniformiAO.sulDiretta, uLuceMinima: uniformiAO.minima });
        sh.vertexShader = vtx(sh.vertexShader).replace('#include <common>', '#include <common>\nattribute vec4 _ao; attribute float aAlto; varying vec4 vAo; varying vec3 vPosMondo; varying vec3 vNormaleMuro;').replace('#include <project_vertex>', '#include <project_vertex>\nvAo = _ao; vPosMondo = vec3(position.x, aAlto, position.z); vNormaleMuro = objectNormal;');
        sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\n' + strato + 'varying vec4 vAo; uniform float uForzaAO, uAODiretta, uLuceMinima;\n' + TONO_GLSL + INTONACO_GLSL + sassi)
          .replace('#include <map_fragment>', `vec4 mA = uA[vMat], mB = uB[vMat]; int mT = uT[vMat]; vec2 uvC = vUvC * mA.z; vec3 emC = vec3(0.0); bool muroC = mT > 0 && mT < 4;
            vec4 tC = mA.x < 0.0 ? vec4(1.0) : mT == 2 ? sassiColore(uDiff, mA.x, uvC, vPosMondo) : texture(uDiff, vec3(uvC, mA.x));
            if (mT == 6 && tC.a < 0.4) discard;
            diffuseColor.rgb = tC.rgb * mB.rgb; if (mT == 5) emC = tC.rgb * vec3(0.45, 0.405, 0.36);
            if (mT == 1) { vec2 lm = normalize(vec2(vNormaleMuro.z, -vNormaleMuro.x) + 1e-5), qm = vec2(dot(vPosMondo.xz, lm), vPosMondo.y); vec3 dp = fwidth(vPosMondo);
              float cr = abs(vNormaleMuro.y) < 0.3 ? crepa(qm, 0.6 * max(dp.y, max(dp.x, dp.z)), normalize(vNormaleMuro.xz)) : 0.0; diffuseColor.rgb = intonacoVissuto(diffuseColor.rgb, vPosMondo, vAo.g, vAo.a, cr); }
            else if (muroC) diffuseColor.rgb = toniLarghi(sporcoBase(diffuseColor.rgb, vPosMondo, vec3(0.12, 0.105, 0.08), 0.5), vPosMondo, vAo.a, 0.3);
            else if (vAo.a > 0.01) diffuseColor.rgb = tonoPezzo(diffuseColor.rgb, vec2(vAo.a * 2.0, vAo.g - 0.5));`)
          .replace('#include <roughnessmap_fragment>', 'float roughnessFactor = mB.w;')
          .replace('#include <normal_fragment_maps>', `if (mA.y >= 0.0) { vec3 q0 = dFdx(-vViewPosition), q1 = dFdy(-vViewPosition); vec2 s0 = dFdx(uvC), s1 = dFdy(uvC); vec3 q1p = cross(q1, normal), q0p = cross(normal, q0), Tc = q1p * s0.x + q0p * s1.x, Bc = q1p * s0.y + q0p * s1.y; float dt = max(dot(Tc, Tc), dot(Bc, Bc)), sc = dt == 0.0 ? 0.0 : inversesqrt(dt);
            vec3 nC = (mT == 2 ? sassiNormale(uNor, mA.y, uvC) : texture(uNor, vec3(uvC, mA.y))).xyz * 2.0 - 1.0; nC.xy *= mA.w; normal = normalize(mat3(Tc * sc, Bc * sc, normal) * nC); }`)
          .replace('#include <emissivemap_fragment>', 'totalEmissiveRadiance += emC;')
          .replace('#include <lights_fragment_end>', `#include <lights_fragment_end>
            #ifdef USE_ENVMAP
            if (mT == 4) reflectedLight.indirectSpecular = radiance * mix(${VETRO.fronte.toFixed(2)}, ${VETRO.sbieco.toFixed(2)}, pow(1.0 - saturate(dot(geometryNormal, geometryViewDir)), ${VETRO.esponente.toFixed(1)}));
            #endif`)
          .replace('#include <aomap_fragment>', `#include <aomap_fragment>
            { float t = clamp(vPosMondo.y / 3.0, 0.0, 1.0), ao = mT == 4 ? 0.9 : mT < 6 && abs(vNormaleMuro.y) < 0.3 ? 0.55 + 0.45 * t * t * (3.0 - 2.0 * t) : vAo.r, a = mix(1.0, max(ao, 0.4), uForzaAO);
              reflectedLight.indirectDiffuse *= a; reflectedLight.indirectSpecular *= a; reflectedLight.directDiffuse *= mix(1.0, a, uAODiretta); reflectedLight.indirectDiffuse += diffuseColor.rgb * uLuceMinima; }`);
        foschia(sh, this.vista, this.uniformi);
      }; return m; };
    const materiali = [fai(false), fai(true)], ombra = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking });
    ombra.onBeforeCompile = (sh) => { Object.assign(sh.uniforms, { uA: { value: uA }, uB: { value: uB }, uT: { value: uT }, uDiff: { value: tD }, uNor: { value: tN } }); sh.vertexShader = vtx(sh.vertexShader);
      sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\n' + strato).replace('#include <map_fragment>', 'if (uT[vMat] == 6 && texture(uDiff, vec3(vUvC * uA[vMat].z, uA[vMat].x)).a < 0.4) discard;'); };
    radice.updateMatrixWorld(true); this.poderiMesh = []; const L = []; radice.traverse((o) => { if (o.isMesh) L.push(o); });
    for (const o of L) {
      const geo = inFloat(o.geometry).applyMatrix4(o.matrixWorld), pag = o.name.includes('pagliai'), m = new THREE.Mesh(geo, materiali[pag ? 1 : 0]); geo.computeBoundingSphere();
      const quota = this.dati.edifici.find((e) => e.nome === o.name)?.quota ?? 0, Pg = geo.attributes.position, al = new Float32Array(Pg.count); for (let i = 0; i < al.length; i++) al[i] = Pg.getY(i) - quota;
      geo.setAttribute('aAlto', new THREE.BufferAttribute(al, 1));   // altezza sul piano dell'aia (sporco e toni dei muri)
      m.name = o.name.replace('Campagna_', 'campagna:'); m.castShadow = m.receiveShadow = true; if (pag) m.customDepthMaterial = ombra; this.citta.scena.add(m); this.poderiMesh.push(m);
      // ostacoli: muri, staccionate, carri e pagliai; le ciocche di paglia no
      const I = geo.index.array, mt = geo.attributes._mat, fili = uT.indexOf(6), ind = []; for (let i = 0; i < I.length; i += 3) if (Math.round(mt.getX(I[i])) !== fili) ind.push(I[i], I[i + 1], I[i + 2]);
      const c = new THREE.BufferGeometry(); c.setAttribute('position', geo.attributes.position.clone()); c.setIndex(new THREE.BufferAttribute(Uint32Array.from(ind), 1)); c.boundsTree = new MeshBVH(c); c.computeBoundingBox(); this.citta.aggiungiCollisore(c, pag ? 'fieno_web' : 'pietra_muro_web'); await pausa();
    }
  }

  materialeTerreno(prato, terra, ombre) {
    const m = new THREE.MeshStandardMaterial({ map: prato, roughness: 0.92 }); m.name = 'prato_campagna';
    m.onBeforeCompile = (sh) => {
      sh.uniforms.uTerra = { value: terra }; sh.uniforms.uOmbre = { value: ombre };
      sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nattribute vec3 aStrada; attribute vec4 aTinta; attribute vec4 aCampo; varying vec4 vCampo; varying vec3 vStrada; varying vec4 vTinta; varying vec3 vMondo;')
        .replace('#include <begin_vertex>', '#include <begin_vertex>\nvStrada = aStrada; vCampo = vec4(aCampo.rgb * aCampo.rgb, aCampo.a); vTinta = vec4(aTinta.rgb * aTinta.rgb, aTinta.a); vMondo = position;')
        .replace('#include <uv_vertex>', 'vMapUv = vec2(position.x, -position.z) * 0.25;');
      sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nuniform sampler2D uTerra, uOmbre; varying vec4 vCampo; varying vec3 vStrada; varying vec4 vTinta; varying vec3 vMondo;' + RUMORE)
        .replace('#include <map_fragment>', `{
          vec2 pC = vMondo.xz; float dC = distance(pC, cameraPosition.xz);
          vec3 dt = texture2D(map, vMapUv).rgb / ${PRATO_MEDIO}; dt = mix(dt, vec3(dot(dt, vec3(0.45, 0.5, 0.05))), 0.35);
          float lC = dot(dt, vec3(0.45, 0.5, 0.05)), vicinoC = 1.0 - 0.6 * smoothstep(40.0, 220.0, dC);
          vec3 col = vTinta.rgb * mix(vec3(1.0), dt, vicinoC);
          float a = rumoreC(pC * 0.31), b = rumoreC(pC * 1.7 + 9.0), c = rumoreC(pC * 0.075 + 3.0);
          col *= 0.82 + 0.24 * a + 0.12 * b;                                                        // chiazze di qualche metro
          vec3 te = texture2D(uTerra, vMapUv * 0.87).rgb; te = mix(vec3(0.27, 0.168, 0.09), te, 0.42);   // terra battuta: pochi sassi
          // campi: il bordo e' una fascia irregolare, prima erba rada e terra, poi la coltura; solchi che svaniscono quando
          // diventano piu' fini di un pixel e che finiscono prima del bordo
          float kC = vCampo.a;
          if (kC > 0.0) {
            float n = kC * 1.35 + (rumoreC(pC * 0.55 + 5.0) - 0.5) * 0.75 + (b - 0.5) * 0.5 + (rumoreC(pC * 6.3) - 0.5) * 0.35 - 0.12;
            float dentro = smoothstep(0.42, 0.95, n), nudo = smoothstep(0.12, 0.5, n) * (1.0 - smoothstep(0.7, 1.15, n));
            float w = fwidth(vStrada.y) / 0.9, riga = 0.5 + 0.5 * sin(vStrada.y * 6.981 + (b - 0.5) * 0.9);
            vec3 cc = vCampo.rgb * mix(vec3(1.0), vec3(lC), 0.75 * vicinoC) * (0.84 + 0.22 * a + 0.12 * b); cc *= 1.0 - vStrada.z * mix(0.5, riga * riga, 1.0 - smoothstep(0.2, 0.5, w));
            col = mix(col, cc, dentro); col = mix(col, mix(te * 0.8, col, 0.35 + 0.4 * rumoreC(pC * 3.1 + 2.0)), nudo * 0.8);
          } else col *= 1.0 - 0.42 * smoothstep(300.0, 700.0, dC) * smoothstep(0.42, 0.7, c);       // macchie di bosco lontane
          // strada in terra battuta: bordo irregolare, due solchi dei carri, erba rada in mezzo
          float lat = vStrada.x, orlo = lat + (a - 0.5) * 0.9 + (b - 0.5) * 0.7, st = 1.0 - smoothstep(1.75, 2.45, orlo);
          if (st > 0.0) {
            float so = abs(lat - 0.78 + (a - 0.5) * 0.16), solco = 1.0 - smoothstep(0.08, 0.3, so), orl = smoothstep(0.16, 0.34, so) * (1.0 - smoothstep(0.34, 0.6, so));
            te *= 0.74 + 0.26 * a + 0.12 * b; te *= 1.0 - 0.42 * solco + 0.12 * orl;
            float mezzo = (1.0 - smoothstep(0.15, 0.5, lat)) * smoothstep(0.35, 0.7, a * 0.6 + b * 0.5);
            col = mix(col, mix(te, col * 1.05, mezzo * 0.75), st);
          }
          vec2 uvO = (pC - vec2(${BORGO.x.toFixed(1)}, ${BORGO.z.toFixed(1)})) / ${OMBRE.lato.toFixed(1)} + 0.5;
          if (all(greaterThan(uvO, vec2(0.0))) && all(lessThan(uvO, vec2(1.0)))) col *= mix(1.0, texture2D(uOmbre, uvO).r, ${OMBRE.forza} * smoothstep(18.0, 40.0, dC));
          diffuseColor.rgb = col;
        }`);
      // niente riflesso radente: verso il sole il prato diventava color sabbia
      sh.fragmentShader = sh.fragmentShader.replace('#include <aomap_fragment>', '#include <aomap_fragment>\nreflectedLight.directSpecular = vec3(0.0); reflectedLight.indirectSpecular *= 0.25;');
      foschia(sh, this.vista, this.uniformi);
    };
    return m;
  }

  // terreno sotto i piedi: la strada suona come terra, il resto come erba (citta.superficieSotto)
  collisione(g) {
    const geo = new THREE.BufferGeometry(); geo.setAttribute('position', g.attributes.position.clone()); geo.setIndex(new THREE.BufferAttribute(Uint32Array.from(g.index.array), 1));
    geo.boundsTree = new MeshBVH(geo); geo.computeBoundingBox();
    const st = g.attributes.aStrada, P = geo.attributes.position, a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), w = new THREE.Vector3();
    geo.userData.materialeDi = (hit) => { const f = hit.face; a.fromBufferAttribute(P, f.a); b.fromBufferAttribute(P, f.b); c.fromBufferAttribute(P, f.c);
      return THREE.Triangle.getBarycoord(hit.point, a, b, c, w) && st.getX(f.a) * w.x + st.getX(f.b) * w.y + st.getX(f.c) * w.z < 2.1 ? 'terra_web' : 'prato_web'; };
    this.citta.aggiungiCollisore(geo, 'prato_web');
  }

  // gli alberi come cartelli: un rettangolo per albero, sempre girato verso chi guarda, normali a cupola (lato in luce e
  // lato in ombra), specchiato a caso, toni diversi
  cartelli(sagome) {
    const lista = []; for (const [v, d] of Object.entries(this.dati.alberi)) for (const p of this.dati.piante[v] || []) lista.push({ v, d, p });
    this.lista = lista; const geo = new THREE.PlaneGeometry(1, 1, 2, 2).translate(0, 0.5, 0), N = lista.length;
    const cella = new Float32Array(N * 4), forma = new Float32Array(N * 2), col = new THREE.Color();
    const mat = new THREE.MeshStandardMaterial({ map: sagome, alphaTest: 0.4, roughness: 0.95 }); mat.name = 'campagna_alberi';
    const im = new THREE.InstancedMesh(geo, mat, N); im.name = 'campagna:alberi';
    this.matrici = lista.map(({ d, p }, i) => {
      const caso = (q) => { const s = Math.sin(i * 12.9898 + q * 78.233) * 43758.5453; return s - Math.floor(s); }, sp = caso(1) < 0.5 ? -1 : 1;
      cella.set([(d.cella[0] + (sp < 0 ? 1 : 0)) / 4, 1 - (d.cella[1] + 1) / 4, sp / 4, 1 / 4], i * 4); forma.set([d.lato, d.cx * sp], i * 2);
      const t = 0.8 + (caso(2) - 0.5) * 0.22, k = (caso(3) - 0.5) * 0.2; im.setColorAt(i, col.setRGB(t * (1.04 + k), t, t * (0.8 - k * 0.5), THREE.LinearSRGBColorSpace));
      const m = new THREE.Matrix4().compose(new THREE.Vector3(p[0], p[1], p[2]), new THREE.Quaternion(), new THREE.Vector3(p[4], p[5], p[4])); im.setMatrixAt(i, m); return m;
    });
    geo.setAttribute('aCella', new THREE.InstancedBufferAttribute(cella, 4)); geo.setAttribute('aForma', new THREE.InstancedBufferAttribute(forma, 2));
    mat.onBeforeCompile = (sh) => {
      sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nattribute vec4 aCella; attribute vec2 aForma;')
        .replace('#include <uv_vertex>', 'vMapUv = aCella.xy + uv * aCella.zw;')
        .replace('#include <beginnormal_vertex>', `vec2 vC = cameraPosition.xz - instanceMatrix[3].xz; vC /= max(length(vC), 0.01); vec3 destra = vec3(vC.y, 0.0, -vC.x);
          vec3 objectNormal = normalize(destra * position.x * 1.5 + vec3(0.0, 0.8 + (position.y - 0.5) * 0.9, 0.0) + vec3(vC.x, 0.0, vC.y) * 0.25);`)
        .replace('#include <begin_vertex>', 'vec3 transformed = destra * (position.x * aForma.x + aForma.y) + vec3(0.0, position.y * aForma.x, 0.0);');
      // mipmap: da lontano l'alfa media cala e la chioma si dirada; la si rialza con il livello della mipmap
      sh.fragmentShader = sh.fragmentShader.replace('#include <map_fragment>', `vec4 tC = texture2D(map, vMapUv); vec2 pT = fwidth(vMapUv) * vec2(textureSize(map, 0));
        tC.a *= 1.0 + 0.3 * max(0.0, log2(max(pT.x, pT.y))); diffuseColor *= tC; if (tC.r > tC.g) diffuseColor.rgb *= vec3(0.4, 0.38, 0.4); else { diffuseColor.rgb *= 0.92; if (vMapUv.y > 0.75) diffuseColor.rgb = mix(diffuseColor.rgb, vec3(dot(diffuseColor.rgb, vec3(0.3, 0.6, 0.1))) * vec3(0.96, 1.0, 0.9), 0.22); }   // corteccia come quella del modello vicino`);
      fogliaPiatta(sh); foschia(sh, this.vista, this.uniformi);
    };
    im.computeBoundingSphere(); im.boundingSphere.radius += 12; im.raycast = () => {}; this.imp = im; this.vicino = new Uint8Array(N); this.citta.scena.add(im);
    this.ombreBorgo(sagome, lista, cella, forma);
  }

  // alberi dentro le mura visti come cartelli: l'ombra la fanno due piani incrociati, disegnati solo nelle mappe delle
  // ombre (gruppo citta.ombre). Da vicino la fa il modello vero
  ombreBorgo(sagome, lista, cella, forma) {
    this.borgo = lista.flatMap(({ p }, i) => p[6] ? [i] : []); const N = this.borgo.length; if (!N) return;
    const piano = new THREE.PlaneGeometry(1, 1).translate(0, 0.5, 0), geo = new THREE.BufferGeometry(), a = piano, b = piano.clone().rotateY(Math.PI / 2), u = (k) => new THREE.Float32BufferAttribute([...a.attributes[k].array, ...b.attributes[k].array], a.attributes[k].itemSize);
    geo.setAttribute('position', u('position')); geo.setAttribute('uv', u('uv')); geo.setIndex([...a.index.array, ...[...b.index.array].map((q) => q + 4)]);
    const c = new Float32Array(N * 4), im = new THREE.InstancedMesh(geo, new THREE.MeshBasicMaterial({ map: sagome, alphaTest: 0.4, side: THREE.DoubleSide, shadowSide: THREE.DoubleSide }), N);
    this.borgo.forEach((i, k) => { const l = forma[i * 2], m = this.matrici[i].clone().multiply(new THREE.Matrix4().makeRotationY(lista[i].p[3])).scale(new THREE.Vector3(l, l, l)); c.set(cella.slice(i * 4, i * 4 + 4), k * 4); im.setMatrixAt(k, m); });
    geo.setAttribute('aCella', new THREE.InstancedBufferAttribute(c, 4)); this.matriciOmbra = this.borgo.map((_, k) => { const m = new THREE.Matrix4(); im.getMatrixAt(k, m); return m; });
    im.customDepthMaterial = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, map: sagome, alphaTest: 0.4 });
    im.customDepthMaterial.onBeforeCompile = (sh) => { sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nattribute vec4 aCella;').replace('#include <uv_vertex>', 'vMapUv = aCella.xy + uv * aCella.zw;'); };
    im.name = 'ombra:alberi'; im.castShadow = true; im.raycast = () => {}; im.computeBoundingSphere(); this.ombraAlberi = im; this.citta.ombre.add(im);
  }

  ciuffi(sagome) {
    const CELLA = { ciuffo_0: 0, ciuffo_1: 0, ciuffo_2: 1, ciuffo_3: 2, ciuffo_4: 3 }, lista = Object.entries(this.dati.piante).filter(([v]) => v in CELLA).flatMap(([v, L]) => L.map((p) => ({ v, p })));
    // base dei muri del borgo (punto 8): stessi ciuffi, piu' chiazze di foglie secche e sassolini stese a terra (casella 7
    // dell'atlante, divisa in quattro); tutto in questa stessa chiamata di disegno
    for (const p of this.dati.base.posti) { const k = p[6]; lista.push({ v: 'ciuffo_' + Math.min(k, 1), piatto: k > 1 ? k - 2 : -1, p: [...p.slice(0, 6), ...p.slice(7)] }); }
    const pos = [], uv = [], nor = [], ind = [];
    for (let j = 0; j < 3; j++) { const c = Math.cos(j * Math.PI / 3) / 2, s = Math.sin(j * Math.PI / 3) / 2;
      for (const [k, y] of [[-1, 0], [1, 0], [1, 1], [-1, 1]]) { pos.push(k * c, y, k * s); uv.push(k > 0 ? 1 : 0, y); nor.push(k * c * 0.5, 1, k * s * 0.5); } ind.push(...[0, 1, 2, 0, 2, 3].map((q) => q + 4 * j)); }
    const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); geo.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3)); geo.setIndex(ind);
    const cella = new Float32Array(lista.length * 4), mat = new THREE.MeshStandardMaterial({ map: sagome, alphaTest: 0.35, side: THREE.DoubleSide, roughness: 0.95 }); mat.name = 'campagna_erba';
    const im = new THREE.InstancedMesh(geo, mat, lista.length), q = new THREE.Quaternion(), su = new THREE.Vector3(0, 1, 0), col = new THREE.Color();
    lista.forEach(({ v, p, piatto = -1 }, i) => { const sp = i % 2; cella.set(piatto < 0 ? [(CELLA[v] + sp) / 4, 0, sp ? -0.25 : 0.25, 1 / 4] : [0.75 + (piatto % 2) / 8, 1 / 4 + (piatto >> 1) / 8, 1 / 8, 1 / 8], i * 4); const t = 0.92 + (i * 0.618 % 1) * 0.2; im.setColorAt(i, col.setRGB(t * p[6], t * p[7], t * p[8], THREE.LinearSRGBColorSpace));   // verde del prato in quel punto
      im.setMatrixAt(i, new THREE.Matrix4().compose(new THREE.Vector3(p[0], p[1], p[2]), q.setFromAxisAngle(su, p[3]), new THREE.Vector3(p[4], p[5], p[4]))); });
    geo.setAttribute('aCella', new THREE.InstancedBufferAttribute(cella, 4));
    mat.onBeforeCompile = (sh) => { ventoChioma(sh, 0, 1); fogliaPiatta(sh); foschia(sh, this.vista, this.uniformi);
      sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nattribute vec4 aCella;').replace('#include <uv_vertex>', 'vMapUv = aCella.xy + uv * aCella.zw;')
        .replace('#include <beginnormal_vertex>', '#include <beginnormal_vertex>\nif (aCella.y > 0.2) objectNormal = vec3(0.0, 1.0, 0.0);')
        .replace('#include <project_vertex>', `if (aCella.y > 0.2) {   // stesi a terra: tre chiazze girate; oltre 45 m spariscono (sarebbero un tremolio di punti)
          float jT = floor(float(gl_VertexID) / 4.0), aT = jT * 2.1; vec2 qT = uv - 0.5, oT = jT > 0.5 ? vec2(cos(aT * 1.7), sin(aT * 1.7)) * 0.3 : vec2(0.0);
          transformed = vec3(cos(aT) * qT.x - sin(aT) * qT.y + oT.x, 0.002 * jT, sin(aT) * qT.x + cos(aT) * qT.y + oT.y) * step(distance((modelMatrix * instanceMatrix[3]).xyz, cameraPosition), 45.0);
        }
        #include <project_vertex>`);
      sh.fragmentShader = sh.fragmentShader.replace('#include <map_fragment>', `#include <map_fragment>
        { float lE = dot(diffuseColor.rgb, vec3(0.45, 0.5, 0.05)) / ${this.dati.luceErba.toFixed(4)}; vec3 vE = ${PRATO_MEDIO} * (0.35 + 0.75 * lE);   // erba: chiaro e scuro del disegno, colore del prato
          diffuseColor.rgb = vMapUv.x < 0.25 ? vE : mix(diffuseColor.rgb, vE, 0.35 * step(diffuseColor.r, diffuseColor.g)); }
        diffuseColor.rgb *= 0.72 + 0.33 * smoothstep(0.0, 0.2, vMapUv.y);`); };   // piu' scuro al piede
    im.name = 'campagna:erba'; im.receiveShadow = true; im.raycast = () => {}; im.computeBoundingSphere(); this.erba = im; this.citta.scena.add(im);
  }

  modelli(radice, foglie, corteccia) {
    this.veri = {}; this.siepi = []; radice.updateMatrixWorld(true); const mesh = {}; radice.traverse((o) => { if (o.isMesh) mesh[o.name] = o; });
    for (const [v, d] of [...Object.entries(this.dati.alberi), ['siepe_0', { h: 0.8 }]]) {
      const dentro = /b_|siepe/.test(v), siepe = v === 'siepe_0';
      const N = (this.dati.piante[v] || []).length; if (!N) continue; this.veri[v] = [];
      for (const parte of siepe ? ['chioma'] : ['tronco', 'chioma']) {
        const o = mesh[`${v}_${parte}`]; if (!o) { console.warn('campagna: manca', v, parte); continue; }
        const geo = inFloat(o.geometry).applyMatrix4(o.matrixWorld).scale(...PARI[v.split('_')[0]].scala), ch = parte === 'chioma'; if (!ch) this.legnoInOmbra(geo, inFloat(mesh[`${v}_chioma`].geometry).applyMatrix4(mesh[`${v}_chioma`].matrixWorld).scale(...PARI[v.split('_')[0]].scala)); else this.addolcisci(geo);
        const mat = new THREE.MeshStandardMaterial(ch ? { map: foglie, alphaTest: 0.4, side: THREE.DoubleSide, vertexColors: true, roughness: 0.95, color: new THREE.Color().setRGB(0.83, 0.8, 0.64, THREE.LinearSRGBColorSpace).multiplyScalar(PARI[v.split('_')[0]].luce) } : { map: corteccia, vertexColors: true, roughness: 0.95, color: new THREE.Color().setRGB(0.86, 0.67, 0.49, THREE.LinearSRGBColorSpace) });
        mat.name = `campagna_${parte}`; if (ch && dentro) mat.customProgramCacheKey = () => 'chioma_dentro'; mat.onBeforeCompile = (sh) => { ventoChioma(sh, 0, d.h); if (ch) fogliaPiatta(sh); if (ch && dentro) pulita(sh); };
        const im = new THREE.InstancedMesh(geo, mat, siepe ? N : Math.min(N, 220)); im.count = 0; im.visible = false; im.castShadow = true; im.receiveShadow = !ch; im.name = `campagna:${v}:${parte}`; im.raycast = () => {};
        im.customDepthMaterial = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, ...(ch ? { map: foglie, alphaTest: 0.4 } : {}) }); im.customDepthMaterial.onBeforeCompile = (sh) => ventoChioma(sh, 0, d.h);
        if (siepe) { this.dati.piante[v].forEach((p, i) => im.setMatrixAt(i, new THREE.Matrix4().compose(new THREE.Vector3(p[0], p[1], p[2]), new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), p[3]), new THREE.Vector3(p[4], p[5], 1))));
          im.count = N; im.castShadow = false; im.receiveShadow = true; im.computeBoundingSphere(); this.siepi.push(im); delete this.veri[v]; this.citta.scena.add(im); continue; }   // l'ombra la fa il nucleo
        this.citta.scena.add(im); this.veri[v].push(im);
      }
    }
  }

  // rami dentro la chioma: piu' scuri e verdastri quanto piu' ciuffi hanno attorno (chiari come il tronco, i pezzetti che
  // spuntano fra le foglie sembravano rami staccati)
  legnoInOmbra(geo, chioma) {
    const p = geo.attributes.position, q = chioma.attributes.position, C = [], col = new Float32Array(p.count * 3); let lato = 0;
    for (let i = 0; i < q.count; i += 4) { C.push([(q.getX(i) + q.getX(i + 2)) / 2, (q.getY(i) + q.getY(i + 2)) / 2, (q.getZ(i) + q.getZ(i + 2)) / 2]); lato += Math.hypot(q.getX(i) - q.getX(i + 1), q.getY(i) - q.getY(i + 1), q.getZ(i) - q.getZ(i + 1)); }
    const r2 = (lato / C.length * 0.75) ** 2, quanti = new Float32Array(p.count);
    for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i); for (const c of C) if ((c[0] - x) ** 2 + (c[1] - y) ** 2 + (c[2] - z) ** 2 < r2) quanti[i]++; }
    const tanti = [...quanti].filter((v) => v > 0).sort((a, b) => a - b), pieno = Math.max(2, tanti[Math.floor(tanti.length * 0.6)] || 2);
    for (let i = 0; i < p.count; i++) { const a = THREE.MathUtils.smoothstep(quanti[i] / pieno, 0.1, 1); col[i * 3] = 1 - 0.68 * a; col[i * 3 + 1] = 1 - 0.58 * a; col[i * 3 + 2] = 1 - 0.68 * a; }
    geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
  }

  // chioma vera come il cartello che sostituisce: normali piu' verso l'alto (in controluce non diventa nera), occlusione leggera
  addolcisci(geo) {
    const n = geo.attributes.normal, c = geo.attributes.color, v = new THREE.Vector3();
    for (let i = 0; i < n.count; i++) { v.fromBufferAttribute(n, i); v.y += 0.75; v.normalize(); n.setXYZ(i, v.x, v.y, v.z); const a = 0.45 + 0.55 * c.getX(i); c.setXYZ(i, a, a, a); }
  }

  // ogni 0,1 s: entro la distanza del preset l'albero vero al posto del cartello (3 m di isteresi)
  aggiorna(pos, dt) {
    if (!this.lista) return;
    this.tempo += dt; if (this.tempo < 0.1) return; this.tempo = 0;
    this.uniformi.uLontano.value = THREE.MathUtils.smoothstep(Math.hypot(pos.x - BORGO.x, pos.z - BORGO.z) - BORGO.r, 60, 140);
    // ombre vere di poderi e pagliai solo quando si e' li' vicino: da lontano bastano quelle disegnate sul terreno
    for (const m of this.poderiMesh || []) { const c = m.geometry.boundingSphere, L = m.name.includes('pagliai') ? this.dati.pagliai.map((p) => [p[0], p[1], 4]) : [[c.center.x, c.center.z, c.radius]]; m.castShadow = L.some(([x, z, r]) => Math.hypot(x - pos.x, z - pos.z) < r + 38); }
    const D = this.citta.distanzaAlberi || 0, D1 = D * D, D2 = (D + 3) * (D + 3); let cambiato = false;
    this.lista.forEach(({ p }, i) => { const dx = p[0] - pos.x, dz = p[2] - pos.z, d = dx * dx + dz * dz, ora = D > 0 && d < (this.vicino[i] ? D2 : D1) ? 1 : 0; if (ora !== this.vicino[i]) { this.vicino[i] = ora; cambiato = true; } });
    for (const im of this.siepi || []) im.visible = this.dati.piante.siepe_0.some((p) => Math.hypot(p[0] - pos.x, p[2] - pos.z) < SIEPE_VISTA);
    if (!cambiato) return;
    const conta = {}, m = new THREE.Matrix4(), q = new THREE.Quaternion(), su = new THREE.Vector3(0, 1, 0), nullo = new THREE.Matrix4().makeScale(0, 0, 0); this.vicini = 0;
    this.lista.forEach(({ v, p }, i) => {
      if (this.vicino[i] && (conta[v] || 0) < this.veri[v][0].instanceMatrix.count) { const k = conta[v] || 0; m.compose(new THREE.Vector3(p[0], p[1], p[2]), q.setFromAxisAngle(su, p[3]), new THREE.Vector3(p[4], p[5], p[4])); for (const im of this.veri[v]) im.setMatrixAt(k, m); conta[v] = k + 1; this.vicini++; this.imp.setMatrixAt(i, nullo); }
      else this.imp.setMatrixAt(i, this.matrici[i]);
    });
    this.imp.instanceMatrix.needsUpdate = true;
    if (this.ombraAlberi) { this.borgo.forEach((i, k) => this.ombraAlberi.setMatrixAt(k, this.vicino[i] ? nullo : this.matriciOmbra[k])); this.ombraAlberi.instanceMatrix.needsUpdate = true; }
    for (const [v, L] of Object.entries(this.veri)) for (const im of L) { im.count = conta[v] || 0; im.visible = im.count > 0;   // a zero istanze three preparerebbe comunque lo shader
      im.instanceMatrix.needsUpdate = true; if (im.count) im.computeBoundingSphere(); }
  }
}
