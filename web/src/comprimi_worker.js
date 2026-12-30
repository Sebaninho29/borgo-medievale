// Compressione delle texture delle persone per la scheda grafica (30/12/2026), fuori dal thread della pagina.
// Le immagini viaggiano in webp (pochi MB) e qui diventano blocchi 4x4 che la GPU legge direttamente: un quarto della
// memoria. Il lavoro lo fa la GPU con un suo contesto, a strisce, cosi' la pagina non si ferma.
//   colore  -> BC7 (modo 6: sfumatura a 16 passi per blocco, 7 bit piu' uno per canale)
//   rilievo -> BC5 (x e y della normale a 8 bit; la z si ricava)      ruvido -> BC4 (un canale)
// Messaggi: { id, dati: ArrayBuffer webp, uso } -> { id, w, h, livelli: [{ data, width, height }] } oppure { id, errore }
const STRISCIA = 2 ** 19, BLOCCHI = 2 ** 16;   // pixel caricati e blocchi compressi per volta
let gl, prog = {}, fbo, pronto = null;
// un giro di eventi: setTimeout qui aspetterebbe fino a 15 ms ogni volta, e le volte sono migliaia
const canale = new MessageChannel(), turni = []; canale.port1.onmessage = () => turni.shift()(); const respiro = () => new Promise((ok) => { turni.push(ok); canale.port2.postMessage(0); });
/** aspetta che la GPU abbia finito quanto chiesto finora, senza bloccarla */
async function finito() { const s = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0); gl.flush(); do await respiro(); while (gl.clientWaitSync(s, 0, 0) === gl.TIMEOUT_EXPIRED); gl.deleteSync(s); }
const VERT = `#version 300 es
void main() { gl_Position = vec4(vec2((gl_VertexID << 1) & 2, gl_VertexID & 2) * 2.0 - 1.0, 0.0, 1.0); }`;
const TESTA = `#version 300 es
precision highp float; precision highp int; precision highp sampler2D;
uniform sampler2D img; uniform int livello; uniform ivec2 misura; uniform int riga0; out uvec4 esce;
vec3 punto(ivec2 b, int i) { return texelFetch(img, min(b * 4 + ivec2(i & 3, i >> 2), misura - 1), livello).rgb; }`;
const BC7 = `${TESTA}
vec3 cod(vec3 c) { return mix(c * 12.92, 1.055 * pow(max(c, vec3(1e-6)), vec3(1.0 / 2.4)) - 0.055, step(vec3(0.0031308), c)); }
const float W[16] = float[16](0.,4.,9.,13.,17.,21.,26.,30.,34.,38.,43.,47.,51.,55.,60.,64.);
vec3 c[16]; ivec3 q0, q1; int p0, p1; int ind[16];
void quanti(vec3 e, out ivec3 q, out int p) {   // 7 bit per canale + 1 in comune: si tiene il bit che sbaglia meno
  float m = 1e9; for (int k = 0; k < 2; k++) { ivec3 t = ivec3(clamp(floor((e - float(k)) * 0.5 + 0.5), 0.0, 127.0)); vec3 d = vec3(t * 2 + k) - e; float r = dot(d, d); if (r < m) { m = r; q = t; p = k; } }
}
float prova(vec3 a, vec3 b, inout float meglio) {   // quantizza gli estremi, sceglie i passi, tiene il risultato se migliora
  ivec3 qa, qb; int pa, pb; quanti(a, qa, pa); quanti(b, qb, pb); vec3 A = vec3(qa * 2 + pa), B = vec3(qb * 2 + pb), d = B - A; float dd = max(dot(d, d), 1e-6), err = 0.0; int t[16];
  for (int i = 0; i < 16; i++) { int k = int(clamp(floor(dot(c[i] - A, d) / dd * 15.0 + 0.5), 0.0, 15.0)); float m = 1e9; int s = k;
    for (int j = max(k - 1, 0); j <= min(k + 1, 15); j++) { vec3 e = floor((A * (64.0 - W[j]) + B * W[j] + 32.0) / 64.0) - c[i]; float r = dot(e, e); if (r < m) { m = r; s = j; } } t[i] = s; err += m; }
  if (err < meglio) { meglio = err; q0 = qa; q1 = qb; p0 = pa; p1 = pb; ind = t; } return err;
}
uint o[4]; void metti(int dove, int bit, int v) { uint u = uint(v); int k = dove >> 5, s = dove & 31; o[k] |= u << s; if (s + bit > 32) o[k + 1] |= u >> (32 - s); }
void main() {
  ivec2 b = ivec2(gl_FragCoord.xy) + ivec2(0, riga0); vec3 m = vec3(0.0); for (int i = 0; i < 16; i++) { c[i] = floor(cod(punto(b, i)) * 255.0 + 0.5); m += c[i]; } m /= 16.0;
  mat3 C = mat3(0.0); for (int i = 0; i < 16; i++) { vec3 d = c[i] - m; C += outerProduct(d, d); }
  vec3 v = vec3(C[0][0], C[1][1], C[2][2]); v = v.x > v.y ? (v.x > v.z ? C[0] : C[2]) : (v.y > v.z ? C[1] : C[2]); for (int i = 0; i < 8; i++) { float l = length(v); if (l < 1e-6) { v = vec3(0.577); break; } v = C * (v / l); } v = normalize(v + 1e-9);
  float a0 = 1e9, a1 = -1e9; for (int i = 0; i < 16; i++) { float t = dot(c[i] - m, v); a0 = min(a0, t); a1 = max(a1, t); }
  float meglio = 1e12; vec3 A = m + v * a0, B = m + v * a1; prova(A, B, meglio); float r = (a1 - a0) / 32.0; prova(A + v * r, B - v * r, meglio);
  for (int g = 0; g < 4; g++) {   // minimi quadrati: dati i passi, gli estremi migliori
    float aa = 0.0, ab = 0.0, bb = 0.0; vec3 x = vec3(0.0), y = vec3(0.0); for (int i = 0; i < 16; i++) { float w = W[ind[i]] / 64.0, u = 1.0 - w; aa += u * u; ab += u * w; bb += w * w; x += u * c[i]; y += w * c[i]; }
    float det = aa * bb - ab * ab; if (abs(det) < 1e-4) break; A = clamp((x * bb - y * ab) / det, 0.0, 255.0); B = clamp((y * aa - x * ab) / det, 0.0, 255.0); float prima = meglio; prova(A, B, meglio); if (meglio >= prima) break;
  }
  if (ind[0] > 7) { ivec3 t = q0; q0 = q1; q1 = t; int p = p0; p0 = p1; p1 = p; for (int i = 0; i < 16; i++) ind[i] = 15 - ind[i]; }
  o[0] = o[1] = o[2] = o[3] = 0u; metti(6, 1, 1); metti(7, 7, q0.x); metti(14, 7, q1.x); metti(21, 7, q0.y); metti(28, 7, q1.y); metti(35, 7, q0.z); metti(42, 7, q1.z); metti(49, 7, 127); metti(56, 7, 127); metti(63, 1, p0); metti(64, 1, p1); metti(65, 3, ind[0]);
  for (int i = 1; i < 16; i++) metti(64 + 4 * i, 4, ind[i]); esce = uvec4(o[0], o[1], o[2], o[3]);
}`;
const CANALE = `
uvec2 canale(float v[16]) {   // BC4: due estremi a 8 bit e 8 passi
  float lo = 255.0, hi = 0.0; for (int i = 0; i < 16; i++) { lo = min(lo, v[i]); hi = max(hi, v[i]); } if (hi - lo < 0.5) return uvec2(uint(hi + 0.5) | (uint(hi + 0.5) << 8), 0u);
  float L = lo, H = hi, meglio = 1e12; int ind[16]; float eL = lo, eH = hi;
  for (int g = 0; g < 4; g++) { float qH = floor(clamp(H, 0.0, 255.0) + 0.5), qL = floor(clamp(L, 0.0, 255.0) + 0.5); if (qH <= qL) break; float err = 0.0; int t[16];
    for (int i = 0; i < 16; i++) { t[i] = int(clamp(floor((qH - v[i]) / (qH - qL) * 7.0 + 0.5), 0.0, 7.0)); float e = mix(qH, qL, float(t[i]) / 7.0) - v[i]; err += e * e; }
    if (err >= meglio) break; meglio = err; eL = qL; eH = qH; ind = t; float aa = 0.0, ab = 0.0, bb = 0.0, x = 0.0, y = 0.0; for (int i = 0; i < 16; i++) { float w = float(t[i]) / 7.0, u = 1.0 - w; aa += u * u; ab += u * w; bb += w * w; x += u * v[i]; y += w * v[i]; }
    float det = aa * bb - ab * ab; if (abs(det) < 1e-4) break; H = (x * bb - y * ab) / det; L = (y * aa - x * ab) / det; }
  uint a = uint(eH) | (uint(eL) << 8), b = 0u; for (int i = 0; i < 16; i++) { uint k = uint(ind[i]); k = k == 0u ? 0u : k == 7u ? 1u : k + 1u; int s = 16 + 3 * i; if (s < 32) { a |= k << s; if (s > 29) b |= k >> (32 - s); } else b |= k << (s - 32); } return uvec2(a, b);
}`;
const BC5 = `${TESTA}${CANALE}
void main() { ivec2 b = ivec2(gl_FragCoord.xy) + ivec2(0, riga0); float x[16], y[16];
  for (int i = 0; i < 16; i++) { vec3 n = punto(b, i); n = n * 255.0 / 127.5 - 1.0; n = normalize(n + vec3(0.0, 0.0, 1e-5)); x[i] = (n.x * 0.5 + 0.5) * 255.0; y[i] = (n.y * 0.5 + 0.5) * 255.0; } esce = uvec4(canale(x), canale(y)); }`;
const BC4 = `${TESTA}${CANALE}
void main() { ivec2 b = ivec2(gl_FragCoord.xy) * ivec2(2, 1) + ivec2(0, riga0); float x[16], y[16]; for (int i = 0; i < 16; i++) { x[i] = punto(b, i).g * 255.0; y[i] = punto(b + ivec2(1, 0), i).g * 255.0; } esce = uvec4(canale(x), canale(y)); }`;
async function avvia() {
  gl = new OffscreenCanvas(4, 4).getContext('webgl2', { antialias: false, depth: false, powerPreference: 'high-performance' }); if (!gl) throw new Error('WebGL2 assente nel worker');
  const par = gl.getExtension('KHR_parallel_shader_compile'), P = [];
  for (const [n, f] of Object.entries({ colore: BC7, rilievo: BC5, ruvido: BC4 })) { const p = gl.createProgram(), S = [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, f]].map(([t, s]) => { const x = gl.createShader(t); gl.shaderSource(x, s); gl.compileShader(x); gl.attachShader(p, x); return x; }); gl.linkProgram(p); P.push({ n, p, S }); }
  gl.flush();
  for (const { n, p, S } of P) {   // chiedere l'esito prima che sia pronto fermerebbe anche la pagina (1-2 s la prima volta)
    if (par) while (!gl.getProgramParameter(p, par.COMPLETION_STATUS_KHR)) await new Promise((ok) => setTimeout(ok, 20));
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(`${n}: ${S.map((x) => gl.getShaderInfoLog(x)).join(' ')} ${gl.getProgramInfoLog(p)}`);
    prog[n] = { p, u: Object.fromEntries(['livello', 'misura', 'riga0'].map((k) => [k, gl.getUniformLocation(p, k)])) };
  }
  fbo = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, fbo); gl.bindVertexArray(gl.createVertexArray()); gl.disable(gl.DITHER);
}
async function comprimi({ dati, uso }) {
  if (!pronto) pronto = avvia(); await pronto;
  const img = await createImageBitmap(new Blob([dati], { type: 'image/webp' }), { premultiplyAlpha: 'none', colorSpaceConversion: 'none' }), w = img.width, h = img.height, L = Math.floor(Math.log2(Math.max(w, h))) + 1;
  const tex = gl.createTexture(); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, tex); gl.texStorage2D(gl.TEXTURE_2D, L, uso === 'colore' ? gl.SRGB8_ALPHA8 : gl.RGBA8, w, h);
  for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST_MIPMAP_NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
  gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE); const righe = Math.max(4, Math.floor(STRISCIA / w));
  for (let y = 0; y < h; y += righe) { const n = Math.min(righe, h - y), b = await createImageBitmap(img, 0, y, w, n, { premultiplyAlpha: 'none', colorSpaceConversion: 'none' }); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, y, gl.RGBA, gl.UNSIGNED_BYTE, b); b.close(); await finito(); }
  img.close(); gl.generateMipmap(gl.TEXTURE_2D);   // la media dei colori e' in luce lineare, come nelle altre texture del sito
  const { p, u } = prog[uso], livelli = [], mezzo = uso === 'ruvido', B = mezzo ? 8 : 16; gl.useProgram(p);
  for (let l = 0; l < L; l++) {
    const W = Math.max(1, w >> l), H = Math.max(1, h >> l), bw = Math.ceil(W / 4), bh = Math.ceil(H / 4), tw = mezzo ? Math.ceil(bw / 2) : bw, passo = Math.max(1, Math.min(bh, Math.floor(BLOCCHI / tw))), data = new Uint8Array(bw * bh * B);
    const rt = gl.createTexture(); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, rt); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA32UI, tw, passo); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, rt, 0);
    gl.activeTexture(gl.TEXTURE0); gl.uniform1i(u.livello, l); gl.uniform2i(u.misura, W, H);
    for (let y = 0; y < bh; y += passo) { const n = Math.min(passo, bh - y); gl.viewport(0, 0, tw, n); gl.uniform1i(u.riga0, y); gl.drawArrays(gl.TRIANGLES, 0, 3);
      const pbo = gl.createBuffer(); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, pbo); gl.bufferData(gl.PIXEL_PACK_BUFFER, tw * n * 16, gl.STREAM_READ); gl.readPixels(0, 0, tw, n, gl.RGBA_INTEGER, gl.UNSIGNED_INT, 0);
      await finito();
      const r = new Uint8Array(tw * n * 16); gl.getBufferSubData(gl.PIXEL_PACK_BUFFER, 0, r); gl.bindBuffer(gl.PIXEL_PACK_BUFFER, null); gl.deleteBuffer(pbo);
      if (!mezzo || bw === tw * 2) data.set(r, y * bw * B); else for (let j = 0; j < n; j++) data.set(r.subarray(j * tw * 16, j * tw * 16 + bw * B), (y + j) * bw * B); }
    gl.deleteTexture(rt); livelli.push({ data, width: W, height: H });
  }
  gl.deleteTexture(tex); const e = gl.getError(); if (e) throw new Error('errore WebGL ' + e); return { w, h, livelli };
}
let coda = Promise.resolve();
onmessage = ({ data: m }) => { coda = coda.then(async () => { try { const r = await comprimi(m); postMessage({ id: m.id, ...r }, r.livelli.map((x) => x.data.buffer)); } catch (e) { postMessage({ id: m.id, errore: String(e) }); } }); };
