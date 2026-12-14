// Prova persone MPFB: SOLO nel browser di prova (iniettato da Playwright), nessun file del sito cambia.
// window.__mpfb.metti(file, [x, y], gradi) aggiunge una persona (posa ferma "Idle") con l'altezza vera del modello.
(async () => {
  const urls = performance.getEntriesByType('resource').map((e) => e.name);
  const THREE = await import(urls.find((u) => /\.vite\/deps\/three\.js/.test(u)));
  const { GLTFLoader } = await import(urls.find((u) => /GLTFLoader__js\.js/.test(u)));
  const scena = window.__scena, loader = new GLTFLoader();
  const carica = (u) => new Promise((ok, no) => loader.load(u, ok, undefined, no));
  const mixer = [], orologio = new THREE.Clock();
  (function giro() { const dt = orologio.getDelta(); for (const m of mixer) m.update(dt); requestAnimationFrame(giro); })();
  const conta = (o) => { let t = 0; o.traverse((m) => { if (m.isMesh) { const g = m.geometry; t += (g.index ? g.index.count : g.attributes.position.count) / 3; } }); return t; };
  const CARTE = /eyebrow|eyelashes|low-poly|short02|braid01|beard/;
  window.__mpfb = {
    async metti(file, [x, y], gradi = 0) {
      const p = await carica('/__mpfb/' + file);
      p.scene.traverse((o) => {
        if (!o.isMesh) return;
        o.castShadow = true; o.receiveShadow = true; o.frustumCulled = false;
        const m = o.material;
        if (CARTE.test(m.name)) { m.transparent = false; m.alphaTest = 0.5; m.side = THREE.DoubleSide; m.depthWrite = true; }
        else { m.transparent = false; m.alphaTest = 0; }
        m.needsUpdate = true;
      });
      const g = new THREE.Group(); g.add(p.scene);
      const mx = new THREE.AnimationMixer(p.scene); const clip = p.animations.find((c) => c.name === 'Idle') || p.animations[0];
      if (clip) mx.clipAction(clip).play(); mixer.push(mx); mx.update(0.5);
      g.updateMatrixWorld(true);
      const box = new THREE.Box3().setFromObject(p.scene, true);
      g.position.set(x, -box.min.y, -y); g.rotation.y = THREE.MathUtils.degToRad(gradi);
      g.userData.persona = true; scena.add(g);
      return { file, triangoli: conta(p.scene), altezza: +(box.max.y - box.min.y).toFixed(3), animazioni: p.animations.map((c) => c.name) };
    },
    togli() { for (const c of [...scena.children]) if (c.isGroup && c.userData.persona) scena.remove(c); },
  };
  return 'ok';
})();
