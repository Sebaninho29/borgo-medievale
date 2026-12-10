# A cosa serve: posizioni degli oggetti che fanno suono, lette dal .blend (sola lettura: non salva il file).
# 1) elenca gli oggetti interessanti (righe OGG: centro e dimensioni del riquadro, coordinate Blender: x est, y nord,
#    z alto);
# 2) scrive web\public\suoni\sorgenti.json per il sito (web\src\suoni.js), in coordinate del sito (three: x, y alto,
#    z = -y di Blender): sorgenti puntiformi per tipo, linea del fossato, contorno delle mura, punti di riferimento.
# Uso (dalla cartella del progetto), da rilanciare quando la scena cambia:
#   "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" -b Blender\quartiere_mercato.blend --python strumenti\posizioni_suoni.py
# Le righe utili iniziano con OGG (oggetti), SRC (sorgenti trovate) e JSON (file scritto).
import bpy, re, os, json, math
from collections import defaultdict
from mathutils import Vector

# ---------------------------------------------------------------- parametri
RAGGIO_TELI = 8.0     # m: teli, tende e stendardi entro questo raggio diventano una sorgente sola
RAGGIO_CANNE = 8.0    # m: ciuffi di canne entro questo raggio = un canneto
GRADI_ANELLO = 4      # gradi: passo angolare della linea del fossato e del contorno delle mura
MURA_QUOTA_MIN = 4.0  # m: vertici delle mura sopra questa quota (corpo del muro, non le fondazioni)
PONTE_QUOTA_MAX = 0.3 # m: facce di assi delle porte sotto questa quota = tavolato del ponte sul fossato
ACQUA_ESCLUSA = re.compile(r'fossato', re.I)   # l'acqua del fossato NON e' un abbeveratoio (materiale e oggetto)
TELI = re.compile(r'^(telo_|tenda_bottega|stendardo|festone_)')

pat = re.compile(r'(Fontana|Pozzo|Abbever|Torre_Campanaria|Campan|Chiesa|Insegna|Festo|Tend|Luce_|Fabbro|Forno|Ponte|Porta|Fossato_canne|Bandier|Stendard|Locanda|Concer|Vasch|Stall|Mura|Torre)', re.I)
out = []
for o in bpy.data.objects:
    if not pat.search(o.name): continue
    if o.type == 'MESH' and len(o.data.vertices):
        bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
        mn = [min(v[i] for v in bb) for i in range(3)]; mx = [max(v[i] for v in bb) for i in range(3)]
        out.append((o.name, o.type, [round((a + b) / 2, 1) for a, b in zip(mn, mx)], [round(b - a, 1) for a, b in zip(mn, mx)], len(o.data.polygons)))
    else:
        out.append((o.name, o.type, [round(x, 1) for x in o.matrix_world.translation], None, 0))
for r in sorted(out): print('OGG', r)


# ---------------------------------------------------------------- strumenti
def sito(p):
    """Blender (x, y, z) -> sito (x, z, -y), arrotondato al cm."""
    return [round(p[0], 2), round(p[2], 2), round(-p[1], 2)]


def facce(filtro_mat, filtro_ogg=lambda n: True):
    """Centri (mondo) e aree delle facce i cui materiali passano il filtro: lista di (oggetto, materiale, centro, area)."""
    r = []
    for o in bpy.data.objects:
        if o.type != 'MESH' or not filtro_ogg(o.name): continue
        M = o.matrix_world
        for p in o.data.polygons:
            if p.material_index >= len(o.material_slots): continue
            m = o.material_slots[p.material_index].material
            if m and filtro_mat(m.name):
                r.append((o.name, m.name, M @ p.center, p.area))
    return r


def gruppi(punti, cella):
    """Punti vicini (celle di 'cella' m adiacenti, anche in diagonale) riuniti: lista di liste di indici."""
    celle = defaultdict(list)
    for i, p in enumerate(punti):
        celle[(math.floor(p[0] / cella), math.floor(p[1] / cella))].append(i)
    visti, out = set(), []
    for c in celle:
        if c in visti: continue
        coda, g = [c], []
        visti.add(c)
        while coda:
            a = coda.pop()
            g += celle[a]
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    b = (a[0] + dx, a[1] + dy)
                    if b in celle and b not in visti:
                        visti.add(b); coda.append(b)
        out.append(g)
    return out


def gruppi_raggio(punti, raggio):
    """Gruppi compatti: dal punto piu' a ovest rimasto, tutti i punti entro 'raggio' (in pianta); poi si ripete.
    Diversamente da gruppi(), una fila lunga (tende di una via) si spezza in tratti invece di diventare un gruppo solo."""
    resto = sorted(range(len(punti)), key=lambda i: (punti[i][0], punti[i][1]))
    out = []
    while resto:
        s = punti[resto[0]]
        g = [i for i in resto if (punti[i][0] - s[0]) ** 2 + (punti[i][1] - s[1]) ** 2 <= raggio * raggio]
        out.append(g)
        dentro = set(g)
        resto = [i for i in resto if i not in dentro]
    return out


def centro(pts):
    n = len(pts)
    return Vector((sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n, sum(p[2] for p in pts) / n))


def anello(pts, passo, scelta):
    """Linea chiusa attorno al centro dei punti: per ogni settore di 'passo' gradi un punto alla distanza scelta
    (scelta = funzione sulla lista delle distanze) e alla direzione media del settore."""
    c = centro(pts)
    settori = defaultdict(list)
    for p in pts:
        a = math.degrees(math.atan2(p[1] - c[1], p[0] - c[0])) % 360
        settori[int(a // passo)].append((math.hypot(p[0] - c[0], p[1] - c[1]), a))
    linea = []
    for k in sorted(settori):
        d = sorted(x[0] for x in settori[k])
        a = math.radians((k + 0.5) * passo)
        r = scelta(d)
        linea.append((c[0] + r * math.cos(a), c[1] + r * math.sin(a)))
    return linea


# ---------------------------------------------------------------- sorgenti
sorg = []   # dict(tipo, p (sito), r = raggio dell'area in m, nome)
def aggiungi(tipo, p, nome, r=0.0):
    sorg.append(dict(tipo=tipo, nome=nome, p=sito(p), r=round(r, 1)))

ob = bpy.data.objects
aggiungi('fontana', centro([ob['Fontana'].matrix_world.translation]) + Vector((0, 0, 1.0)), 'Fontana')
aggiungi('forgia', ob['Luce_forgia'].matrix_world.translation, 'Luce_forgia')
aggiungi('forno', ob['Luce_forno'].matrix_world.translation, 'Luce_forno')
ins = ob['Insegna_Cinghiale']
aggiungi('insegna', ins.matrix_world @ (sum((Vector(c) for c in ins.bound_box), Vector()) / 8), 'Insegna_Cinghiale')

# acqua ferma: abbeveratoi, pozzo escluso (materiale 'acqua'; esclusi la fontana, che ha la sua sorgente, e il fossato)
acq = facce(lambda m: m.startswith('acqua') and not ACQUA_ESCLUSA.search(m),
            lambda n: n != 'Fontana' and not ACQUA_ESCLUSA.search(n))
for g in gruppi([f[2] for f in acq], 1.0):
    pts = [acq[i][2] for i in g]; c = centro(pts); nomi = sorted({acq[i][0] for i in g})
    area = sum(acq[i][3] for i in g)
    # la vera del pozzo e' rotonda e al centro dell'oggetto del pozzo; l'abbeveratoio accanto e' rettangolare
    po = ob['Pozzo_degli_Artigiani']; cp = po.matrix_world @ (sum((Vector(v) for v in po.bound_box), Vector()) / 8)
    pozzo = 'Pozzo_degli_Artigiani' in nomi and (c.xy - cp.xy).length < 0.8   # centro del riquadro, non l'origine
    # il pozzo non ha piu' una sorgente: dopo il primo ascolto (10/12/2026) le gocce sono state tolte dal sito
    # (pozzo_gocce.m4a non c'e' piu'); il gruppo si riconosce comunque, per non scambiarlo per un abbeveratoio
    print('SRC acqua', 'pozzo (escluso)' if pozzo else 'abbeveratoio', nomi, [round(v, 2) for v in c], 'area %.2f m2' % area)
    if pozzo: continue
    aggiungi('abbeveratoio', c, '+'.join(nomi), math.sqrt(area))

# teli: bancarelle, tende di bottega, stendardi, festoni
tel = facce(lambda m: bool(TELI.match(m)))
for g in gruppi_raggio([f[2] for f in tel], RAGGIO_TELI):
    pts = [tel[i][2] for i in g]; c = centro(pts)
    r = max((p.xy - c.xy).length for p in pts)
    aggiungi('teli', c, '+'.join(sorted({tel[i][0] for i in g}))[:80], r)

# canneti: ciuffi di Fossato_canne vicini
can = facce(lambda m: m.startswith('canne'), lambda n: n == 'Fossato_canne')
for g in gruppi_raggio([f[2] for f in can], RAGGIO_CANNE):
    pts = [can[i][2] for i in g]; c = centro(pts)
    aggiungi('canneto', c, 'Fossato_canne', max((p.xy - c.xy).length for p in pts))

# ---------------------------------------------------------------- linee e riferimenti
fos = [f[2] for f in facce(lambda m: m == 'acqua_fossato')]
q_fos = sum(p[2] for p in fos) / len(fos)
linea_fossato = anello(fos, GRADI_ANELLO, lambda d: d[len(d) // 2])
mura = ob['Mura']; Mm = mura.matrix_world
vm = [Mm @ v.co for v in mura.data.vertices]
vm = [v for v in vm if v[2] > MURA_QUOTA_MIN]
contorno_mura = anello(vm, GRADI_ANELLO, lambda d: d[len(d) // 2])
cam = ob['Torre_Campanaria']; bb = [cam.matrix_world @ Vector(c) for c in cam.bound_box]
cella = Vector((sum(v[0] for v in bb) / 8, sum(v[1] for v in bb) / 8, max(v[2] for v in bb) - 6.0))
nob = ob['Torre_dei_Nobili']; bb = [nob.matrix_world @ Vector(c) for c in nob.bound_box]
torre_nobili = Vector((sum(v[0] for v in bb) / 8, sum(v[1] for v in bb) / 8, max(v[2] for v in bb) - 4.0))

# ponti sul fossato (genera_quartiere.py: tavolato di assi a terra davanti a ogni porta): asse lungo la direzione
# principale delle assi (estremi a, b) e mezza larghezza, in pianta; suoni.js abbassa il fossato sopra i ponti
ponti = []
for nome in sorted(n for n in ob.keys() if re.match(r'Porta_', n)):
    pts = [f[2] for f in facce(lambda m: m.startswith('assi'), lambda n, nome=nome: n == nome) if f[2][2] < PONTE_QUOTA_MAX]
    if len(pts) < 4: continue
    cx = sum(p[0] for p in pts) / len(pts); cy = sum(p[1] for p in pts) / len(pts)
    sxx = sum((p[0] - cx) ** 2 for p in pts); syy = sum((p[1] - cy) ** 2 for p in pts); sxy = sum((p[0] - cx) * (p[1] - cy) for p in pts)
    ang = 0.5 * math.atan2(2 * sxy, sxx - syy); u = (math.cos(ang), math.sin(ang)); v = (-u[1], u[0])
    lu = [(p[0] - cx) * u[0] + (p[1] - cy) * u[1] for p in pts]; lv = [(p[0] - cx) * v[0] + (p[1] - cy) * v[1] for p in pts]
    a = (cx + u[0] * min(lu), cy + u[1] * min(lu)); b = (cx + u[0] * max(lu), cy + u[1] * max(lu))
    mezza = max(abs(x) for x in lv)
    ponti.append(dict(nome=nome, a=[round(a[0], 2), round(-a[1], 2)], b=[round(b[0], 2), round(-b[1], 2)], mezza=round(mezza, 2)))
    print('SRC ponte', nome, 'da', [round(x, 2) for x in a], 'a', [round(x, 2) for x in b], 'mezza larghezza %.2f' % mezza)

dati = dict(
    nota="Generato da strumenti/posizioni_suoni.py dal file Blender/quartiere_mercato.blend: non modificare a mano. "
         "Coordinate del sito (three): x est, y alto, z = -nord.",
    sorgenti=sorg,
    fossato=dict(quota=round(q_fos, 2), linea=[[round(x, 2), round(-y, 2)] for x, y in linea_fossato]),
    mura=[[round(x, 2), round(-y, 2)] for x, y in contorno_mura],
    ponti=ponti,
    riferimenti=dict(piazza=sito(ob['Fontana'].matrix_world.translation), campanile=sito(cella),
                     torre_nobili=sito(torre_nobili)),
)
radice = os.path.dirname(os.path.dirname(bpy.data.filepath))
dest = os.path.join(radice, 'web', 'public', 'suoni', 'sorgenti.json')
os.makedirs(os.path.dirname(dest), exist_ok=True)
with open(dest, 'w', encoding='utf-8') as f:
    json.dump(dati, f, ensure_ascii=False, separators=(',', ':'))
conta = defaultdict(int)
for s in sorg: conta[s['tipo']] += 1
print('JSON', dest, os.path.getsize(dest), 'byte;', dict(conta), '; fossato', len(linea_fossato), 'punti a quota',
      round(q_fos, 2), '; mura', len(contorno_mura), 'punti')
