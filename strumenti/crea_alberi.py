# A cosa serve: costruisce gli alberi della campagna (quercia, pioppo, melo, biancospino), quelli dentro le mura (querciab,
# melob: piu' piccoli, chioma irregolare, foglie fini perche' si guardano da un metro) e le siepi, tutti creati per il progetto:
# i rami crescono verso punti sparsi nel volume della chioma (space colonization), lo spessore viene dai rami che
# portano, le foglie stanno sui rametti. Corteccia: bark_willow_02 (Poly Haven, CC0). Foglie: strumenti\crea_foglie.py.
# uso (Blender chiuso, serve solo se si cambiano gli alberi):
#   blender -b --factory-startup --python-exit-code 1 --python strumenti\crea_alberi.py [-- prova]
# scrive  Blender\modelli\campagna\campagna_cache.blend        alberi completi per la scena (una collezione per variante)
#         web\_esportazione\campagna\sagome\*.png, ciuffi_*.png  immagini per il sito (poi: npm run campagna)
#         web\_esportazione\campagna\alberi.glb + alberi.json    versioni da vicino e misure
import bpy, bmesh, os, sys, math, random, json, time
import numpy as np
from mathutils import Vector, Matrix
from mathutils.kdtree import KDTree
RAD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOD = os.path.join(RAD, 'Blender', 'modelli', 'campagna'); TEX = os.path.join(MOD, 'textures')
WEB = os.path.join(RAD, 'web', '_esportazione', 'campagna'); os.makedirs(os.path.join(WEB, 'sagome'), exist_ok=True)
PROVA = 'prova' in sys.argv   # solo la versione da vicino in _prova_alberi.glb, senza immagini: pochi secondi
# lobi: (x, y, z, rx, ry, rz) in metri; tronco = altezza libera dai rami; foglie = quante; fo = lato della foglia (m);
# punta = raggio dei rametti; esp = legge degli spessori (piu' alto = tronco piu' sottile); carte = ciuffi da vicino
SPECIE = {
    'quercia': dict(varianti=2, h=12.5, tronco=2.6, punti=2000, passo=0.36, foglie=62000, fo=0.23, punta=0.011, esp=2.5, rmax=0.36, carte=620, raggio=0.85,
        lobi=[(0, 0, 7.4, 4.3, 4.3, 4.0), (3.6, 0.8, 6.3, 2.9, 2.8, 2.5), (-3.4, 1.4, 6.6, 3.0, 2.7, 2.7), (0.4, -3.5, 6.2, 2.9, 2.8, 2.5), (-0.8, 3.4, 7.2, 2.8, 2.7, 2.7), (1.0, 0.2, 9.8, 3.0, 2.9, 2.3), (-2.0, -0.6, 9.3, 2.6, 2.6, 2.2)]),
    'pioppo': dict(varianti=2, h=18.0, tronco=3.6, punti=1500, passo=0.38, foglie=42000, fo=0.19, punta=0.010, esp=2.6, rmax=0.25, carte=560, raggio=0.85,
        lobi=[(0, 0, 8.2, 2.5, 2.5, 4.4), (0.5, 0.3, 12.4, 2.2, 2.2, 3.8), (-0.3, 0.2, 15.6, 1.4, 1.4, 2.7), (1.2, -0.7, 7.0, 1.9, 1.9, 2.4), (-1.3, 0.6, 9.4, 1.8, 1.8, 2.6)]),
    'melo': dict(varianti=1, h=4.6, tronco=1.25, punti=900, passo=0.17, foglie=17000, fo=0.105, punta=0.006, esp=2.4, rmax=0.105, carte=330, raggio=0.42,
        lobi=[(0, 0, 2.95, 1.6, 1.6, 1.3), (1.15, 0.3, 2.6, 1.0, 1.0, 0.8), (-1.05, 0.5, 2.7, 1.05, 1.0, 0.85), (0.1, -1.15, 2.65, 1.0, 1.0, 0.8), (-0.1, 0.2, 3.7, 1.0, 1.0, 0.75)]),
    'biancospino': dict(varianti=2, h=2.4, tronco=0.12, punti=900, passo=0.13, foglie=17000, fo=0.085, punta=0.005, esp=2.3, rmax=0.035, carte=260, raggio=0.36,
        lobi=[(0, 0, 1.15, 1.05, 0.95, 1.05), (0.85, 0.2, 0.85, 0.8, 0.8, 0.8), (-0.8, -0.1, 0.95, 0.85, 0.8, 0.9), (0.15, 0.1, 1.7, 0.75, 0.75, 0.65)]),
    # dentro le mura: misura vera (niente ingrandimenti: le foglie restano piccole), foglie = immagine della specie 'come'
    'querciab': dict(come='quercia', varianti=2, h=8.0, tronco=2.1, punti=1500, passo=0.25, foglie=62000, fo=0.135, punta=0.008, esp=2.5, rmax=0.29, carte=1000, raggio=0.46, fini=True,
        lobi=[(0.2, 0, 4.7, 2.1, 2.0, 1.8), (2.4, 0.5, 4.2, 1.5, 1.4, 1.1), (-2.0, 1.4, 5.0, 1.5, 1.4, 1.2), (0.3, -2.3, 3.9, 1.4, 1.4, 1.0), (-0.9, 2.2, 4.1, 1.3, 1.2, 1.0), (1.2, 0.3, 6.5, 1.4, 1.3, 1.0), (-1.4, -1.1, 6.0, 1.3, 1.3, 1.0), (-2.8, -0.7, 3.7, 1.1, 1.1, 0.8)]),
    'melob': dict(come='melo', varianti=2, h=4.6, tronco=1.35, punti=1000, passo=0.15, foglie=30000, fo=0.07, punta=0.005, esp=2.4, rmax=0.105, carte=720, raggio=0.27, fini=True,
        lobi=[(0.1, 0, 2.95, 1.25, 1.2, 1.05), (1.25, 0.35, 2.75, 0.85, 0.8, 0.65), (-1.1, 0.6, 3.05, 0.9, 0.85, 0.7), (0.15, -1.25, 2.6, 0.85, 0.85, 0.6), (-0.6, 1.1, 2.55, 0.7, 0.7, 0.5), (0.45, 0.25, 3.95, 0.8, 0.8, 0.6), (-0.65, -0.5, 3.7, 0.75, 0.75, 0.6)]),
}
ATLANTE = ['quercia', 'pioppo', 'melo', 'biancospino', 'querciab', 'melob', 'siepe']   # casella dei ciuffi: colonna = resto di 4, coppia di righe
SIEPE = dict(foglie=3000, fo=0.036, carte=56, raggio=0.115, largo=0.23, alto=0.76)   # modulo di un metro lungo x; nucleo in genera_quartiere.py
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

def materiale_foglie(sp):
    m = bpy.data.materials.new(sp + '_leaves'); m.use_nodes = True; nt = m.node_tree; b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    t = nt.nodes.new('ShaderNodeTexImage'); t.image = bpy.data.images.load(os.path.join(TEX, sp + '_leaves_diff.png'))
    nt.links.new(t.outputs['Color'], b.inputs['Base Color']); nt.links.new(t.outputs['Alpha'], b.inputs['Alpha']); b.inputs['Roughness'].default_value = 0.7
    return m
def materiale_corteccia():
    m = bpy.data.materials.new('campagna_bark'); m.use_nodes = True; nt = m.node_tree; b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    t = nt.nodes.new('ShaderNodeTexImage'); t.image = bpy.data.images.load(os.path.join(RAD, 'Blender', 'textures', 'bark_willow_02_diff_1k.jpg'))
    nt.links.new(t.outputs['Color'], b.inputs['Base Color']); b.inputs['Roughness'].default_value = 0.9
    return m

def scheletro(P, rng, npr):
    """Nodi (posizione, padre) e raggi. Punti di richiamo soprattutto vicino alla superficie dei lobi."""
    lobi = [tuple(v * (rng.uniform(0.86, 1.14) if i > 2 else 1) + (rng.uniform(-0.12, 0.12) * l[3] if i < 2 else 0) for i, v in enumerate(l)) for l in P['lobi']]
    vol = np.array([l[3] * l[4] * l[5] for l in lobi]); A = []
    while len(A) < P['punti']:
        l = lobi[npr.choice(len(lobi), p=vol / vol.sum())]; d = npr.normal(size=3); d /= np.linalg.norm(d)
        q = np.array(l[:3]) + d * np.array(l[3:]) * npr.uniform(0.25, 1.0) ** 0.5
        if q[2] > P['tronco'] * 0.8 + 0.1:
            A.append(q)
    A = np.array(A); D = P['passo']; N = [np.array([0.0, 0.0, 0.0])]; padre = [-1]; pend = npr.normal(0, 0.05, 2)
    cespo = P['tronco'] < 0.3
    if cespo:   # cespuglio: tanti fusti da terra
        for k in range(9):
            a = k * 0.7 + rng.random(); N.append(np.array([math.cos(a) * 0.25 * rng.uniform(.4, 1.6), math.sin(a) * 0.2, 0.12])); padre.append(0)
    else:
        while N[-1][2] < P['tronco']:
            z = N[-1][2]; N.append(N[-1] + np.array([pend[0] + 0.10 * math.sin(z * 1.3 + pend[0] * 90), pend[1] + 0.10 * math.cos(z * 1.1 + pend[1] * 70), 1.0]) * D * 0.9); padre.append(len(N) - 2)
    vivi = np.ones(len(A), bool)
    for giro in range(140):
        kd = KDTree(len(N))
        for i, p in enumerate(N): kd.insert(p, i)
        kd.balance(); tira = {}
        for j in np.nonzero(vivi)[0]:
            _, i, dist = kd.find(A[j])
            if dist < D * 1.7: vivi[j] = False
            elif dist < D * (30 if giro < 30 else 14):
                v = A[j] - N[i]; tira.setdefault(i, []).append(v / np.linalg.norm(v))
        if not tira: break
        for i, vs in tira.items():
            v = np.sum(vs, 0) + npr.normal(0, 0.28, 3) * math.sqrt(len(vs)) + np.array([0, 0, 0.10 * len(vs)])
            n = np.linalg.norm(v)
            if n < 1e-3: continue
            q = N[i] + v / n * D
            if kd.find(q)[2] > D * 0.45: N.append(q); padre.append(i)
    N = np.array(N); padre = np.array(padre); figli = [[] for _ in N]
    for i, p in enumerate(padre):
        if p >= 0: figli[p].append(i)
    R = np.zeros(len(N))
    for i in range(len(N) - 1, -1, -1):
        R[i] = P['punta'] if not figli[i] else sum(R[f] ** P['esp'] for f in figli[i]) ** (1 / P['esp'])
    r0 = R[1:10].max() if cespo else R[1]; q = np.clip((R - P['punta']) / (r0 - P['punta']), 0, 1)   # il tronco ha lo spessore voluto (rmax), i rametti restano sottili
    R = P['punta'] + (P['rmax'] - P['punta']) * q ** (0.72 if P.get('fini') else 1.15)   # 'fini': rami maestri grossi, il tronco non finisce a bottiglia
    if not cespo: R *= 1 + 0.55 * np.exp(-N[:, 2] / 0.35) * (N[:, 2] < P['tronco'])   # il tronco si allarga al piede
    # una lisciata: i rami non fanno angoli a ogni passo
    for _ in range(2):
        M = N.copy()
        for i in range(1, len(N)):
            if len(figli[i]) == 1 and N[i][2] > 0.2: M[i] = 0.5 * N[i] + 0.25 * (N[padre[i]] + N[figli[i][0]])
        N = M
    return N, padre, figli, R

def legno(N, padre, figli, R, lati, minimo, salta=1, curvo=None):
    """Tubi lungo i rami: da ogni biforcazione il ramo piu' grosso prosegue, gli altri nascono DENTRO il padre, un nodo prima
    della biforcazione, ed escono dal suo fianco. 'salta' toglie nodi (versione da vicino) ma mai quelli da cui nasce un
    ramo; dove il legno scende sotto 'minimo' il ramo non si tronca: si assottiglia e finisce a punta."""
    V, F, UV = [], [], []; partenze = [(0, -1)] if len(figli[0]) == 1 else [(f, 0) for f in figli[0]]; catene = []; tieni = set()
    while partenze:
        i, da = partenze.pop(); catena = [da] if da >= 0 else []
        if da > 0 and padre[da] > 0: catena.insert(0, padre[da])
        tieni.update(catena); n0 = len(catena)
        while True:
            catena.append(i); fs = sorted((f for f in figli[i] if R[f] > minimo), key=lambda f: -R[f])
            if not fs: break
            partenze += [(f, i) for f in fs[1:]]; i = fs[0]
        catene.append((catena, n0))
    if salta > 1:   # legno grosso, visto da vicino: le pieghe secche si distribuiscono su piu' nodi; i rami che ne nascono si spostano insieme
        N = N.copy()
        for catena, n0 in catene:
            c = np.array(catena); w = np.clip((R[c] - 0.05) / 0.05, 0, 1)[1:-1, None] * 0.5; w[:max(n0 - 1, 0)] = 0
            for _ in range(5): N[c[1:-1]] = N[c[1:-1]] * (1 - w) + (N[c[:-2]] + N[c[2:]]) * w / 2
        curvo[:] = N   # posizioni vere, per i ciuffi (scansa)
    for catena, n0 in catene:
        if len(catena) < 2: continue
        r = R[catena].copy(); P = N[catena].copy()
        if n0 == 2:   # la base scivola gia' verso il lato da cui il ramo esce: si stacca dal padre poco a poco, senza gradino
            t_ = P[1] - P[0]; t_ = t_ / (np.linalg.norm(t_) + 1e-9); l_ = P[2] - P[1]; l_ = l_ - t_ * l_.dot(t_); l_ = l_ / (np.linalg.norm(l_) + 1e-9); P[1] += l_ * 0.24 * r[1]; P[0] += l_ * 0.1 * r[0]
        if n0: r[:n0] = np.minimum(r[:n0] * 0.66, r[n0] * np.array([0.7, 0.88])[-n0:])   # base affogata nel padre
        if minimo:   # punta di pochi millimetri, dove prima il ramo era troncato (piu' in la' sbucherebbe dalla chioma)
            m = max(1, min(3, len(catena) - n0 - 1)); r[-m:] = r[-m - 1] * np.linspace(1, 0.10, m + 1)[1:]
        else: r[-1] *= 0.4
        if salta > 1:
            usa = [0] + [j for j in range(1, len(catena) - 1) if catena[j] in tieni or j < n0 + 1 or (j - 1) % salta == 0] + [len(catena) - 1]
            r = r[usa]; P = P[usa]
        if salta > 1 and r.max() > 0.07 and len(P) > 2:   # legno grosso, visto da vicino: le pieghe secche diventano curve
            pp, rr = [P[0]], [r[0]]
            for j in range(1, len(P)):
                if r[j - 1] > 0.07: a_, b_ = P[max(j - 2, 0)], P[min(j + 1, len(P) - 1)]; pp.append((9 * (P[j - 1] + P[j]) - a_ - b_) / 16); rr.append((r[j - 1] + r[j]) / 2)
                pp.append(P[j]); rr.append(r[j])
            P, r = np.array(pp), np.array(rr)
        rm = float(r.max()); k = max(3, int(lati(rm))); u = Vector((1, 0, 0)); v0 = 0.0; base = len(V)
        for j in range(len(P)):
            t = Vector(P[min(j + 1, len(P) - 1)] - P[max(j - 1, 0)]).normalized(); u = (u - t * u.dot(t)); u = u.normalized() if u.length > 1e-3 else t.orthogonal().normalized(); w = t.cross(u)
            if j: v0 += float(np.linalg.norm(P[j] - P[j - 1]))
            for a in range(k + 1):
                an = 2 * math.pi * a / k; V.append(Vector(P[j]) + (u * math.cos(an) + w * math.sin(an)) * r[j]); UV.append((a / k * max(1, round(2 * math.pi * rm / 0.6)), v0 / 0.9))
            if j:
                for a in range(k):
                    s = base + (j - 1) * (k + 1) + a; F.append((s, s + 1, s + k + 2, s + k + 1))
    return V, F, UV

def mesh(nome, V, F, UV, mat):
    me = bpy.data.meshes.new(nome); me.from_pydata([tuple(v) for v in V], [], F); l = me.uv_layers.new(name='UVMap'); vi = np.empty(len(me.loops), np.int64); me.loops.foreach_get('vertex_index', vi)
    l.data.foreach_set('uv', np.array(UV, np.float32)[vi].ravel()); me.materials.append(mat); me.polygons.foreach_set('use_smooth', [True] * len(me.polygons)); me.update(); return me

def foglie(P, N, padre, R, npr):
    rami = np.nonzero((R < P['punta'] * 3.2) & (padre >= 0))[0]; pesi = 1 / R[rami]; pesi /= pesi.sum(); n = P['foglie']
    i = npr.choice(rami, n, p=pesi); t = npr.random(n)[:, None]; c = N[i] * t + N[padre[i]] * (1 - t) + npr.normal(0, P['passo'] * 0.42, (n, 3))
    c[:, 2] = np.maximum(c[:, 2], 0.05); centro = N[rami].mean(0); fuori = c - centro; fuori /= np.linalg.norm(fuori, axis=1)[:, None] + 1e-6
    nr = npr.normal(size=(n, 3)) * 0.75 + fuori * 0.55 + np.array([0, 0, 0.75]); nr /= np.linalg.norm(nr, axis=1)[:, None]
    giu = npr.normal(size=(n, 3)) * 0.6 + np.array([0, 0, -0.5]) + fuori * 0.5; b = giu - nr * (giu * nr).sum(1)[:, None]; b /= np.linalg.norm(b, axis=1)[:, None] + 1e-6; a = np.cross(nr, b)
    s = (P['fo'] * npr.uniform(0.7, 1.25, n))[:, None] / 2; V = np.stack([c - a * s, c + a * s, c + a * s + b * 2 * s, c - a * s + b * 2 * s], 1).reshape(-1, 3)
    k = npr.integers(0, 4, n)
    if P in (SPECIE['melo'], SPECIE['melob']): k = np.where((k == 3) & (npr.random(n) > 0.02), npr.integers(0, 3, n), k)   # poche mele
    u0, v0 = (k % 2) * 0.5, 0.5 - (k // 2) * 0.5; UV = np.stack([np.stack([u0 + x * .5, v0 + y * .5], 1) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))], 1).reshape(-1, 2)
    F = np.arange(4 * n).reshape(-1, 4); return V, F.tolist(), UV, c

def scena_render(lato):
    s = bpy.data.scenes.new('_r'); s.render.engine = 'CYCLES'; s.cycles.samples = 48; s.cycles.use_denoising = False
    s.render.film_transparent = True; s.render.resolution_x = s.render.resolution_y = lato; s.view_settings.view_transform = 'Standard'
    s.render.image_settings.file_format = 'PNG'; s.render.image_settings.color_mode = 'RGBA'; s.cycles.transparent_max_bounces = 24
    for p in s.render.bl_rna.properties:
        if p.identifier.startswith('use_stamp') and not p.is_readonly: setattr(s.render, p.identifier, False)
    try:
        pr = bpy.context.preferences.addons['cycles'].preferences
        for tipo in ('OPTIX', 'CUDA', 'HIP'):
            try: pr.compute_device_type = tipo; pr.get_devices(); break
            except TypeError: pass
        for d in pr.devices: d.use = True
        s.cycles.device = 'GPU'
    except Exception as ex: print('GPU no:', ex)
    w = bpy.data.worlds.new('_r'); w.use_nodes = True; w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.0; s.world = w
    cd = bpy.data.cameras.new('_c'); cd.type = 'ORTHO'; cam = bpy.data.objects.new('_c', cd); s.collection.objects.link(cam); s.camera = cam
    return s, cam
def emetti(mat, dist, minimo):
    """Copia del materiale in emissione: colore x occlusione (la luce la mette il sito)."""
    m = mat.copy(); nt = m.node_tree; out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'); t = next(n for n in nt.nodes if n.type == 'TEX_IMAGE')
    ao = nt.nodes.new('ShaderNodeAmbientOcclusion'); ao.inputs['Distance'].default_value = dist; ao.samples = 8
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['To Min'].default_value = minimo; mr.inputs['From Max'].default_value = 0.75; nt.links.new(ao.outputs['AO'], mr.inputs['Value'])
    e = nt.nodes.new('ShaderNodeEmission'); vm = nt.nodes.new('ShaderNodeVectorMath'); vm.operation = 'SCALE'; nt.links.new(t.outputs['Color'], vm.inputs[0]); nt.links.new(mr.outputs[0], vm.inputs['Scale']); nt.links.new(vm.outputs[0], e.inputs['Color'])
    if 'leaves' in mat.name:
        tr = nt.nodes.new('ShaderNodeBsdfTransparent'); mx = nt.nodes.new('ShaderNodeMixShader'); nt.links.new(t.outputs['Alpha'], mx.inputs[0]); nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(e.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], out.inputs['Surface'])
    else: nt.links.new(e.outputs[0], out.inputs['Surface'])
    return m

def casella(sp, k, uu, vv): i = ATLANTE.index(sp); return (i % 4 + uu) / 4, (i // 4 * 2 + k + vv) / 4

def scansa(p, n, s, rami):
    """Un ciuffo di traverso su un ramo, da vicino, sembra una spaccatura: si stende lungo il ramo, sopra. Nessun numero casuale."""
    for giro in range(6):
        colpo = None
        for a, b, r in rami:
            if min((p - a).length, (p - b).length) > s * 1.5 + (b - a).length: continue
            da, db = (a - p).dot(n), (b - p).dot(n)
            if min(da, db) > r * 1.1 + 0.01 or max(da, db) < -r * 1.1 - 0.01: continue
            t = min(1, max(0, da / (da - db))) if abs(da - db) > 1e-6 else 0.5; q = a.lerp(b, t)
            if (q - p).length < s * 1.05 + r and (colpo is None or r > colpo[3]): colpo = (a, b, q, r)
        if colpo is None: return p, n, True
        a, b, q, r = colpo; d = (b - a).normalized(); m = n - d * n.dot(d)
        if m.length < 0.2: m = Vector((0, 0, 1)) - d * d.z
        if m.length < 0.2: m = (p - q) - d * (p - q).dot(d)
        n = m.normalized(); n = -n if n.z < 0 else n; p = p + n * (r * 1.25 + 0.03 - (p - q).dot(n)) if giro < 4 else p + n * (r + 0.1)
    return p, n, False
def carte(P, centri, cc, semi, lo, hi, rng, npr, sp, rami=()):
    """Chioma da vicino: ciuffi (carte) sparsi dove stanno le foglie, normali a sfera e occlusione nei colori."""
    bm = bmesh.new(); uv = bm.loops.layers.uv.new('UVMap'); col = bm.loops.layers.float_color.new('AO'); ns = []
    if P.get('fini'):   # solo dove la chioma e' fitta: niente ciuffi isolati, che da vicino sembrano foglie staccate
        kd = KDTree(len(centri)); [kd.insert(q, i) for i, q in enumerate(centri)]; kd.balance(); idx = npr.permutation(len(centri))[:P['carte'] * 4]
        fitti = np.array([len(kd.find_range(centri[i], P['raggio'])) for i in idx]); scelti = idx[fitti > np.percentile(fitti, 22)][:P['carte']]
    else: scelti = npr.choice(len(centri), P['carte'], replace=False)
    for i in scelti:
        p = Vector(centri[i]); s = P['raggio'] * rng.uniform(0.85, 1.3); est = Vector([(p[j] - cc[j]) / semi[j] for j in range(3)]); est = est.normalized() if est.length > 1e-4 else Vector((0, 0, 1))
        n = (Vector(npr.normal(size=3)).normalized() + est * 0.9).normalized(); caso = Vector(npr.normal(size=3)); k = rng.randrange(2); fl = rng.random() < .5; vs = []
        p, n, libero = scansa(p, n, s, rami)
        if not libero: continue   # in mezzo a una forcella: pochi, la chioma li copre
        t = n.cross(caso).normalized(); b = n.cross(t)
        for a, c, uu, vv in ((-1, -1, 0, 0), (1, -1, 1, 0), (1, 1, 1, 1), (-1, 1, 0, 1)):
            vs.append((bm.verts.new(p + t * a * s + b * c * s), casella(sp, k, 1 - uu if fl else uu, vv)))
        f = bm.faces.new([v for v, _ in vs])
        for l, (_, q) in zip(f.loops, vs):
            l[uv].uv = q; w = l.vert.co; e = math.sqrt(sum(((w[j] - cc[j]) / semi[j]) ** 2 for j in range(3))); al = min(1, max(0, (w.z - lo[2]) / (hi[2] - lo[2])))
            ao = (0.5 + 0.5 * min(1, max(0, (e - .25) / .75))) * (0.75 + 0.25 * al); l[col] = (ao, ao, ao, 1)
    me = bpy.data.meshes.new('c'); bm.to_mesh(me); bm.free()
    for v in me.vertices:
        d = Vector([(v.co[j] - cc[j]) / semi[j] for j in range(3)]); ns.append(tuple((d.normalized() * .8 + Vector((0, 0, .35))).normalized()))
    me.normals_split_custom_set_from_vertices(ns); me.color_attributes.active_color = me.color_attributes['AO']; return me

def siepe(s2, cam2):
    """Siepe di bosso a moduli di un metro (lungo x, da 0 a 1): foglie vere per Blender, ciuffi per il sito, e
    un'immagine di fogliame fitto che si ripete ogni metro per il nucleo (Blender\\textures\\siepe_foglie_diff_1k.png)."""
    P = SIEPE; mf = materiale_foglie('melo'); mf.name = 'siepe_leaves'; nt = mf.node_tree; t = next(n for n in nt.nodes if n.type == 'TEX_IMAGE'); b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    hs = nt.nodes.new('ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = 0.85; hs.inputs['Value'].default_value = 0.62; nt.links.new(t.outputs['Color'], hs.inputs['Color']); nt.links.new(hs.outputs[0], b.inputs['Base Color'])
    def quadri(C, N_, fo, npr):   # una foglia per punto, quasi stesa lungo la normale data
        n = len(C); nr = N_ + npr.normal(size=(n, 3)) * 0.55; nr /= np.linalg.norm(nr, axis=1)[:, None]; g = npr.normal(size=(n, 3)); b = g - nr * (g * nr).sum(1)[:, None]; b /= np.linalg.norm(b, axis=1)[:, None]; a = np.cross(nr, b)
        s = (fo * npr.uniform(0.7, 1.3, n))[:, None] / 2; V = np.stack([C - a * s - b * s, C + a * s - b * s, C + a * s + b * s, C - a * s + b * s], 1).reshape(-1, 3)
        k = npr.integers(0, 3, n); u0, v0 = (k % 2) * 0.5, 0.5 - (k // 2) * 0.5; UV = np.stack([np.stack([u0 + x * .5, v0 + y * .5], 1) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))], 1).reshape(-1, 2); return V, np.arange(4 * n).reshape(-1, 4).tolist(), UV
    def pelle(n, npr, fuori):   # punti sulla pelle del modulo: due fianchi, cima tonda; (posizione, normale)
        L, H = P['largo'], P['alto']; giro = 2 * H + 2 * L; q = npr.random(n) * giro; x = npr.random(n); y = np.where(q < H, -L, np.where(q < H + 2 * L, q - H - L, L)); z = np.where(q < H, q, np.where(q < H + 2 * L, H, giro - q))
        N_ = np.stack([np.zeros(n), np.where(q < H, -1., np.where(q < H + 2 * L, 0., 1.)), np.where((q >= H) & (q < H + 2 * L), 1., 0.1)], 1)
        sp_ = np.clip((z - (H - .1)) / .1, 0, 1) * np.clip((np.abs(y) - (L - .1)) / .1, 0, 1); y = y * (1 - .22 * sp_); z = z * (1 - .05 * sp_)   # spigoli tondi
        gobbe = 0.022 * np.sin(x * 12.57 + z * 5) + 0.018 * np.sin(x * 25.1 + y * 9 + 1.3); C = np.stack([x, y, np.maximum(z, 0.03)], 1) + N_ * (gobbe + fuori * npr.normal(0, 1, n))[:, None]; return C, N_
    me_e = emetti(mf, 0.05, 0.3); nt = me_e.node_tree; hs = next(n for n in nt.nodes if n.type == 'HUE_SAT'); vm = next(n for n in nt.nodes if n.type == 'VECT_MATH'); nt.links.new(hs.outputs[0], vm.inputs[0]); out = []
    # immagine del nucleo: foglie sparse su un metro quadro, ripetute oltre i bordi
    npr = np.random.default_rng(91); n = 5200; C = np.concatenate([npr.random((n, 2)), npr.uniform(-0.09, 0, (n, 1))], 1); V, F, UV = quadri(C, np.tile([0., 0., 1.], (n, 1)), 0.042, npr)
    V = np.concatenate([V + np.array([i, j, 0]) for i in (-1, 0, 1) for j in (-1, 0, 1)]); UV = np.tile(UV, (9, 1)); me = mesh('siepe_tessera', V, np.arange(len(V)).reshape(-1, 4).tolist(), UV, me_e); o = bpy.data.objects.new('t', me); s2.collection.objects.link(o)
    fd = bpy.data.materials.new('fondo'); fd.use_nodes = True; e = fd.node_tree.nodes.new('ShaderNodeEmission'); e.inputs['Color'].default_value = (0.006, 0.010, 0.003, 1); fd.node_tree.links.new(e.outputs[0], next(n for n in fd.node_tree.nodes if n.type == 'OUTPUT_MATERIAL').inputs['Surface'])
    pf = bpy.data.objects.new('f', mesh('f', [(-1, -1, -.12), (2, -1, -.12), (2, 2, -.12), (-1, 2, -.12)], [(0, 1, 2, 3)], [(0, 0)] * 4, fd)); s2.collection.objects.link(pf)
    cam2.data.ortho_scale = 1; cam2.location = (.5, .5, 5); cam2.rotation_euler = (0, 0, 0); cam2.data.clip_start = 1; cam2.data.clip_end = 9; s2.render.resolution_x = s2.render.resolution_y = 1024; s2.cycles.samples = 64
    s2.render.filepath = os.path.join(RAD, 'Blender', 'textures', 'siepe_foglie_diff_1k.png'); bpy.ops.render.render(write_still=True, scene=s2.name); s2.render.resolution_x = s2.render.resolution_y = 512
    for q in (o, pf): s2.collection.objects.unlink(q)
    # due ciuffi: foglie dentro un tondo irregolare, piu' rade verso il bordo, tutte attaccate al mucchio
    for k in range(2):
        npr = np.random.default_rng(300 + k); r = P['raggio']; a = npr.random(420) * 6.283; d = r * 0.84 * npr.random(420) ** 0.62 * (1 + 0.16 * np.sin(a * 3 + k) + 0.1 * np.sin(a * 5 + 2 * k)) / 1.2
        C = np.stack([d * np.cos(a), d * np.sin(a), npr.uniform(-.05, 0, 420) - d * .25], 1); V, F, UV = quadri(C, np.tile([0., 0., 1.], (420, 1)), P['fo'], npr); o = bpy.data.objects.new('t', mesh('t', V, F, UV, me_e)); s2.collection.objects.link(o)
        cam2.data.ortho_scale = 2 * r; cam2.location = (0, 0, 5); s2.render.filepath = os.path.join(WEB, f'ciuffi_siepe_{k}.png'); bpy.ops.render.render(write_still=True, scene=s2.name); s2.collection.objects.unlink(o)
    npr = np.random.default_rng(17); C, N_ = pelle(P['foglie'], npr, 0.02); V, F, UV = quadri(C, N_, P['fo'], npr); c = bpy.data.collections.new('siepe_0'); c.objects.link(bpy.data.objects.new('siepe_0_foglie', mesh('siepe_0_foglie', V, F, UV, mf)))
    # carte del sito: appoggiate alla pelle, un po' inclinate, normale della pelle (luce morbida)
    npr = np.random.default_rng(23); C, N_ = pelle(P['carte'], npr, 0.012); V, UV, ns, cl = [], [], [], []
    for i, (q, m) in enumerate(zip(C, N_)):
        n = Vector(m) + Vector(npr.normal(size=3)) * 0.26; n.normalize(); t = n.orthogonal().normalized(); t.rotate(Matrix.Rotation(npr.random() * 6.283, 3, n)); b = n.cross(t); s = P['raggio'] * npr.uniform(0.75, 1.2); ao = 0.55 + 0.45 * min(1, max(0, q[2] / P['alto']))
        for a, c_, uu, vv in ((-1, -1, 0, 0), (1, -1, 1, 0), (1, 1, 1, 1), (-1, 1, 0, 1)): V.append(Vector(q) + t * a * s + b * c_ * s); UV.append(casella('siepe', i % 2, uu, vv)); ns.append(tuple((Vector(m) + Vector((0, 0, .5))).normalized())); cl += [ao, ao, ao, 1]
    me = mesh('siepe_0_chioma', V, np.arange(len(V)).reshape(-1, 4).tolist(), UV, mf); me.normals_split_custom_set_from_vertices(ns); at = me.color_attributes.new('AO', 'FLOAT_COLOR', 'CORNER'); vi = np.empty(len(me.loops), np.int64); me.loops.foreach_get('vertex_index', vi); at.data.foreach_set('color', np.array(cl, np.float32).reshape(-1, 4)[vi].ravel()); me.color_attributes.active_color = at
    print('SIEPE foglie', P['foglie'], 'carte', P['carte'], flush=True); return c, me

def main():
    t0 = time.time(); cort = materiale_corteccia(); info = {}; vicini = []; coll = []
    s, cam = scena_render(1024); s2, cam2 = scena_render(512); cort_e = emetti(cort, 1.5, 0.35)
    for sp, P in SPECIE.items():
        mf = materiale_foglie(P.get('come', sp)); mf_e = emetti(mf, 0.16 * P['h'] ** 0.9, 0.36)
        for var in range(P['varianti']):
            nome = f'{sp}_{var}'; rng = random.Random(nome); npr = np.random.default_rng(sum(map(ord, nome)) + 5)
            N, padre, figli, R = scheletro(P, rng, npr)
            g = 0.1 if P['h'] > 6 else 0.03
            curvo = N.copy(); trova_rami = lambda: [(Vector(curvo[padre[i]]), Vector(curvo[i]), float(max(R[i], R[padre[i]]))) for i in range(1, len(N)) if R[i] > P['punta'] * (4.2 if P.get('fini') else 2.6)]
            if PROVA:
                mv = mesh(nome + '_tronco', *legno(N, padre, figli, R, lambda r: 9 if r > g else 5 if r > g * .35 else 3, P['punta'] * (4.2 if P.get('fini') else 2.6), 2, curvo), cort); o = bpy.data.objects.new(mv.name, mv); sc.collection.objects.link(o); vicini.append(o); continue
            me_l = mesh(nome + '_legno', *legno(N, padre, figli, R, lambda r: 16 if r > g else 7 if r > g * .3 else 4, 0.0), cort)
            V, F, UV, cen = foglie(P, N, padre, R, npr); me_f = mesh(nome + '_foglie', V, F, UV, mf)
            c = bpy.data.collections.new(nome); coll.append(c)
            for me in (me_l, me_f): c.objects.link(bpy.data.objects.new(me.name, me))
            # sagoma: vista di lato, tutto l'albero
            for me, m in ((me_l, cort_e), (me_f, mf_e)): me.materials[0] = m
            obs = list(c.objects)
            for o in obs: s.collection.objects.link(o)
            x0, x1, z1 = V[:, 0].min(), V[:, 0].max(), V[:, 2].max(); lato = max(x1 - x0, z1) * 1.03
            cam.data.ortho_scale = lato; cam.location = ((x0 + x1) / 2, -60, lato / 2); cam.rotation_euler = (math.pi / 2, 0, 0)
            s.render.filepath = os.path.join(WEB, 'sagome', nome + '.png'); bpy.ops.render.render(write_still=True, scene=s.name)
            for o in obs: s.collection.objects.unlink(o)
            if var == 0:   # due ciuffi per specie, presi da un cubo dentro la chioma
                o = next(o for o in obs if 'foglie' in o.name); s2.collection.objects.link(o); prove = 0; fatti = 0; ord_ = npr.permutation(len(cen))
                while fatti < 2 and prove < 60:
                    q = Vector(cen[ord_[prove]]); prove += 1; r = P['raggio']; a = rng.uniform(0, 6.28); el = rng.uniform(-.2, .7); d = Vector((math.cos(a) * math.cos(el), math.sin(a) * math.cos(el), math.sin(el)))
                    cam2.data.ortho_scale = 2 * r; cam2.location = q + d * (r + 5); cam2.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler(); cam2.data.clip_start = 5; cam2.data.clip_end = 5 + 1.4 * r
                    f = os.path.join(WEB, f'ciuffi_{sp}_{fatti}.png'); s2.render.filepath = f; bpy.ops.render.render(write_still=True, scene=s2.name)
                    im = bpy.data.images.load(f); px = np.array(im.pixels[:], np.float32).reshape(512, 512, 4); bpy.data.images.remove(im)
                    if (px[..., 3] > .5).mean() > 0.42: fatti += 1
                assert fatti == 2, nome; s2.collection.objects.unlink(o)
            for me, m in ((me_l, cort), (me_f, mf)): me.materials[0] = m
            lo, hi = np.percentile(cen, 2, 0), np.percentile(cen, 98, 0); cc = (lo + hi) / 2; semi = (hi - lo) / 2
            mv = mesh(nome + '_tronco', *legno(N, padre, figli, R, lambda r: 9 if r > g else 5 if r > g * .35 else 3, P['punta'] * (4.2 if P.get('fini') else 2.6), 2, curvo), cort); mc = carte(P, cen, cc, semi, lo, hi, rng, npr, sp, trova_rami()); mc.name = nome + '_chioma'
            for me in (mv, mc): o = bpy.data.objects.new(me.name, me); sc.collection.objects.link(o); vicini.append(o)
            info[nome] = dict(lato=round(float(lato), 3), cx=round(float((x0 + x1) / 2), 3), h=round(float(z1), 2), centro=[round(float(v), 3) for v in cc], semi=[round(float(v), 3) for v in semi], tri=[sum(len(p.vertices) - 2 for p in m.polygons) for m in (mv, mc)])
            print('ALBERO', nome, 'nodi', len(N), 'raggio tronco', round(float(R[1]), 2), info[nome], round(time.time() - t0, 1), 's', flush=True)
    if PROVA: bpy.ops.export_scene.gltf(filepath=os.path.join(WEB, '_prova_alberi.glb'), export_format='GLB', export_materials='NONE', export_yup=True); return
    c, me = siepe(s2, cam2); coll.append(c); o = bpy.data.objects.new(me.name, me); sc.collection.objects.link(o); vicini.append(o)
    # ciuffi d'erba e fiori: tre carte incrociate alte 1 m (immagini di crea_foglie.py), solo per la scena di Blender
    for k in range(5):
        m = bpy.data.materials.new(f'ciuffo_{k}'); m.use_nodes = True; nt = m.node_tree; b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'); t = nt.nodes.new('ShaderNodeTexImage')
        t.image = bpy.data.images.load(os.path.join(TEX, f'ciuffo_{k}.png')); nt.links.new(t.outputs['Color'], b.inputs['Base Color']); nt.links.new(t.outputs['Alpha'], b.inputs['Alpha']); V, F, UV = [], [], []
        for j in range(3):
            c_, s_ = math.cos(j * math.pi / 3) / 2, math.sin(j * math.pi / 3) / 2; F.append(tuple(range(4 * j, 4 * j + 4))); V += [(-c_, -s_, 0), (c_, s_, 0), (c_, s_, 1), (-c_, -s_, 1)]; UV += [(0, 0), (1, 0), (1, 1), (0, 1)]
        c = bpy.data.collections.new(f'ciuffo_{k}'); c.objects.link(bpy.data.objects.new(f'ciuffo_{k}', mesh(f'ciuffo_{k}', V, F, UV, m))); coll.append(c)
    for o in vicini: o.select_set(True)
    bpy.context.view_layer.objects.active = vicini[0]
    bpy.ops.export_scene.gltf(filepath=os.path.join(WEB, 'alberi.glb'), export_format='GLB', use_selection=True, export_materials='NONE', export_vertex_color='ACTIVE', export_yup=True, export_normals=True, export_texcoords=True)
    json.dump(info, open(os.path.join(WEB, 'alberi.json'), 'w'), indent=1)
    bpy.data.libraries.write(os.path.join(MOD, 'campagna_cache.blend'), set(coll), path_remap='RELATIVE', compress=True)
    print('FATTO', round(time.time() - t0, 1), 's')
main()
