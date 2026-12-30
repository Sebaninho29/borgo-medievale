// Texture delle persone compresse per la scheda grafica: un componente di GLTFLoader che manda le immagini webp al worker
// (comprimi_worker.js) e riceve i blocchi BC7/BC5/BC4. Se la scheda non li conosce o il worker non parte, le texture si
// caricano nel modo normale (stesso aspetto, piu' memoria).
import * as THREE from 'three';
const FORMATI = { colore: THREE.RGBA_BPTC_Format, rilievo: THREE.RED_GREEN_RGTC2_Format, ruvido: THREE.RED_RGTC1_Format };

export class Compressore {
  /** null se la scheda grafica non legge questi formati */
  static crea(renderer) { const e = renderer?.extensions; return e && e.has('EXT_texture_compression_bptc') && e.has('EXT_texture_compression_rgtc') && typeof OffscreenCanvas !== 'undefined' ? new Compressore() : null; }
  constructor() { this.attese = new Map(); this.n = 0; this.w = new Worker(new URL('./comprimi_worker.js', import.meta.url), { type: 'module' });
    this.w.onmessage = ({ data: r }) => { const a = this.attese.get(r.id); this.attese.delete(r.id); if (r.errore) a.ko(new Error(r.errore)); else a.ok(r); };
    this.w.onerror = (e) => { this.rotto = true; for (const a of this.attese.values()) a.ko(new Error(e.message || 'worker')); this.attese.clear(); }; }
  comprimi(dati, uso) { if (this.rotto) return Promise.reject(new Error('worker')); const id = ++this.n; return new Promise((ok, ko) => { this.attese.set(id, { ok, ko }); this.w.postMessage({ id, dati, uso }, [dati]); }); }
  chiudi() { this.w.terminate(); }   // libera anche la sua memoria video
  /** Prende il posto del lettore delle immagini webp di GLTFLoader. */
  componente(parser) {
    const usi = new Map(); for (const m of parser.json.materials ?? []) { const p = m.pbrMetallicRoughness ?? {}, s = (t, u) => t && usi.set(t.index, u); if (m.alphaMode === 'BLEND' || m.alphaMode === 'MASK') continue; s(p.baseColorTexture, 'colore'); s(m.normalTexture, 'rilievo'); s(p.metallicRoughnessTexture, 'ruvido'); }
    return { name: 'EXT_texture_webp', loadTexture: async (k) => {
      const def = parser.json.textures[k], src = def.extensions?.EXT_texture_webp?.source ?? def.source, uso = usi.get(k), im = parser.json.images[src];
      if (uso && im.bufferView !== undefined) try {
        const r = await this.comprimi((await parser.getDependency('bufferView', im.bufferView)).slice(0), uso), t = new THREE.CompressedTexture(r.livelli, r.w, r.h, FORMATI[uso], THREE.UnsignedByteType);
        t.wrapS = t.wrapT = THREE.RepeatWrapping; t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter; t.flipY = false; t.generateMipmaps = false; t.name = im.name ?? uso; t.needsUpdate = true; parser.associations.set(t, { textures: k }); return t;
      } catch (e) { console.warn('Texture non compressa:', im.name, e.message); }
      return parser.loadTextureImage(k, src, parser.textureLoader);
    } };
  }
}
