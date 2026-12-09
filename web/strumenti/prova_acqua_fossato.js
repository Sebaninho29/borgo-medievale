// A cosa serve: foto del fossato dagli stessi 4 punti (ponte della Porta Est, fossato della Porta Sud, due punti della
// campagna verso le mura). Nata come prova prima dell'acqua vera (9/12): se il sito ha gia' l'acqua del fossato
// (materiale acqua_fossato_web) fa solo le foto 'sito'; altrimenti fa le foto 'oggi' e poi aggiunge nella pagina
// (nessun file cambia) un piano d'acqua a -0,9 m e le sponde tinte, e rifa' le foto 'acqua'.
// Si lancia con lo strumento Playwright "run code" (parametro filename: web/strumenti/prova_acqua_fossato.js) con
// l'anteprima servita su http://localhost:4173 (vite preview della build). Foto in anteprime/prove_fossato/.
async (page) => {
  const D = 'D:/Quartiere_Mercato/anteprime/prove_fossato/';
  const viste = [
    ['ponte_est', 118.7, 15.4, 1.85, 119.6, -6.0, -0.8, 60],     // dal ponte della Porta Est, lungo il fossato verso sud
    ['ponte_sud', 7.4, -92.4, 1.85, -12.0, -93.5, -0.8, 60],     // dal ponte della Porta Sud, verso ovest
    ['campagna', 104.0, -84.0, 1.75, 86.0, -60.0, 2.5, 62],      // dalla campagna verso le mura (sud-est)
    ['campagna_est', 142.0, 2.0, 1.75, 112.0, 14.0, 3.0, 60],    // dalla campagna verso la Porta Est
  ];
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto('http://localhost:4173/?bench&q=medio');
  await page.waitForFunction(() => window.__tutto && window.__scena, null, { timeout: 300000 });
  await page.waitForTimeout(3000);
  await page.evaluate(() => { const e = document.getElementById('ingresso'); if (e) e.style.display = 'none'; window.__vento({ fermo: true }); window.__tempoVento(1.0); });
  const foto = async (suf) => {
    for (const [n, cx, cy, cz, tx, ty, tz, fov] of viste) {
      const dx = tx - cx, dy = ty - cy, dz = tz - cz;
      const yaw = Math.atan2(-dx, dy) * 180 / Math.PI, pitch = Math.atan2(dz, Math.hypot(dx, dy)) * 180 / Math.PI;
      await page.evaluate(([x, y, z, yw, p, f]) => window.__vista(x, y, z, yw, p, true, f), [cx, cy, cz, yaw, pitch, fov]);
      await page.waitForTimeout(2500);
      await page.screenshot({ path: D + n + '_' + suf + '.png' });
    }
  };
  const vera = await page.evaluate(() => { let si = false; window.__scena.traverse((o) => { if (o.isMesh && (o.material.name || '').startsWith('acqua_fossato_web')) si = true; }); return si; });
  if (vera) { await foto('sito'); return 'il sito ha gia\' l\'acqua del fossato: solo le foto sito'; }
  await foto('oggi');
  await page.evaluate(() => {
    const S = window.__scena, LIV = -0.9;
    const anyMesh = []; S.traverse((o) => { if (o.isMesh) anyMesh.push(o); });
    const THREE = { Mesh: anyMesh[0].constructor };
    const Mat = anyMesh.find((o) => o.material && o.material.isMeshStandardMaterial).material.constructor;
    const Geo = anyMesh[0].geometry.constructor;
    const Attr = anyMesh[0].geometry.attributes.position.constructor;
    // piano d'acqua a quota LIV: fuori dal fossato resta sotto il terreno
    const g = new Geo(); const L = 700, cx = 10, cz = 0;
    g.setAttribute('position', new Attr(new Float32Array([cx - L, LIV, cz - L, cx - L, LIV, cz + L, cx + L, LIV, cz + L, cx + L, LIV, cz - L]), 3));
    g.setAttribute('normal', new Attr(new Float32Array([0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0]), 3));
    g.setIndex([0, 1, 2, 0, 2, 3]);
    const m = new Mat({ color: 0x33412f, roughness: 0.12, metalness: 0.0, envMapIntensity: 1.0, name: 'acqua_fossato_prova' });
    m.onBeforeCompile = (sh) => {
      sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vPw;')
        .replace('#include <project_vertex>', '#include <project_vertex>\nvPw = (modelMatrix * vec4(transformed, 1.0)).xyz;');
      sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vPw;')
        .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        { vec2 P = vPw.xz; vec2 gr = 0.035 * vec2(cos(P.x * 1.7 + P.y * 0.6), cos(P.y * 1.5 - P.x * 0.4))
                     + 0.02 * vec2(cos(P.x * 4.1 - P.y * 2.7), cos(P.y * 4.6 + P.x * 1.9))
                     + 0.012 * vec2(cos(P.x * 9.0 + P.y * 6.0), cos(P.y * 10.0 - P.x * 7.0));
          normal = normalize((viewMatrix * vec4(normalize(vec3(-gr.x, 1.0, -gr.y)), 0.0)).xyz); }`)
        .replace('#include <lights_fragment_end>', `#include <lights_fragment_end>
        #ifdef USE_ENVMAP
        { float nv = saturate(dot(normal, normalize(vViewPosition) * -1.0));
          reflectedLight.indirectSpecular = radiance * mix(0.06, 0.85, pow(1.0 - nv, 4.0)); }
        #endif`);
    };
    m.customProgramCacheKey = () => 'acqua_fossato_prova';
    const w = new THREE.Mesh(g, m); w.name = 'acqua_fossato_prova'; w.receiveShadow = true; S.add(w);
    // sponde: erba in alto, terra a meta', fango scuro e lucido nei 30 cm sopra l'acqua (solo il colore, nessuna texture)
    S.traverse((o) => {
      if (!o.isMesh || o.material.name !== 'terra_fossato_web' || o.material.userData.sponde) return;
      const mt = o.material; mt.userData.sponde = true; const prima = mt.onBeforeCompile;
      mt.onBeforeCompile = (sh, r) => {
        if (prima) prima(sh, r);
        sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying float vQz;')
          .replace('#include <project_vertex>', '#include <project_vertex>\nvQz = (modelMatrix * vec4(transformed, 1.0)).y;');
        sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nvarying float vQz;')
          .replace('#include <map_fragment>', `#include <map_fragment>
          { float erba = smoothstep(-0.55, -0.2, vQz);
            vec3 verde = vec3(dot(diffuseColor.rgb, vec3(0.33))) * vec3(0.78, 1.05, 0.55);
            diffuseColor.rgb = mix(diffuseColor.rgb, verde, erba * 0.85);
            float fango = 1.0 - smoothstep(${LIV.toFixed(2)} + 0.05, ${LIV.toFixed(2)} + 0.4, vQz);
            diffuseColor.rgb = mix(diffuseColor.rgb, diffuseColor.rgb * vec3(0.42, 0.38, 0.33), fango); }`)
          .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
          roughnessFactor = mix(roughnessFactor, 0.45, 1.0 - smoothstep(${LIV.toFixed(2)} + 0.02, ${LIV.toFixed(2)} + 0.15, vQz));`);
      };
      const k = mt.customProgramCacheKey ? mt.customProgramCacheKey() : '';
      mt.customProgramCacheKey = () => k + '|sponde';
      mt.needsUpdate = true;
    });
  });
  await page.waitForTimeout(1500);
  await foto('acqua');
  return 'ok';
}
