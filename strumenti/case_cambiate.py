# A cosa serve: dice quali case dell'interno degli isolati cambiano fra due generazioni (vertici spostati, assegnati alla casa che li contiene).
# Usa i file scritti da firma_generatore.py: due .npz (prima/dopo) e il _voci.json della generazione "dopo".
# uso (con il Python di Blender, che ha numpy):
#   blender -b --factory-startup --python strumenti\case_cambiate.py -- PRIMA.npz DOPO.npz DOPO_voci.json [USCITA.json]
import numpy as np, sys, json
arg = sys.argv[sys.argv.index("--") + 1:]
a = np.load(arg[0]); b = np.load(arg[1])
voci = json.load(open(arg[2]))
USCITA = arg[3] if len(arg) > 3 else None
case = [(k, v) for k, v in enumerate(voci) if not v['tolto'] and v['tipo'] in ('casa', 'rimessa', 'orto')]
Minv = [(k, v, np.linalg.inv(np.array(v['M']))) for k, v in case]
def padrone(p):
    for k, v, Mi in Minv:
        q = Mi @ np.array([p[0], p[1], p[2], 1.0])
        if -0.6 <= q[0] <= v['W'] + 0.6 and -0.6 <= q[1] <= v['D'] + 0.6:
            return k
    return -1
cambiate = {}; nessuno = 0; tot_v = 0
for nome in sorted(set(a.files) | set(b.files)):
    if not nome.startswith('Interno_'):
        if nome in a.files and nome in b.files and (a[nome].shape != b[nome].shape or np.abs(a[nome] - b[nome]).max() > 1e-4):
            print("RISULTATO altro oggetto cambiato:", nome)
        continue
    if nome not in a.files or nome not in b.files:
        print("RISULTATO", nome, "presente in una sola generazione"); continue
    A, B = a[nome], b[nome]
    if A.shape != B.shape:
        print("RISULTATO", nome, "numero di vertici diverso", A.shape, B.shape); continue
    m = np.nonzero(np.linalg.norm(A - B, axis=1) > 1e-4)[0]; tot_v += len(m)
    for i in m[::4]:   # un vertice ogni 4 basta per trovare la casa
        k = padrone(A[i])
        if k < 0:
            nessuno += 1
        else:
            cambiate.setdefault(k, set()).add(nome)
    print("RISULTATO", nome, "vertici spostati", len(m))
print("RISULTATO vertici spostati in tutto:", tot_v, "- senza casa:", nessuno)
print("RISULTATO case cambiate:", len(cambiate), "su", sum(1 for _, v in case if v['tipo'] == 'casa'), "case;",
      "ricostruite (accorciate o con la porta):", sum(1 for _, v in case if v['tipo'] == 'casa' and (v['esito'] or v['porta'])))
el = []
for k in sorted(cambiate):
    v = voci[k]
    el.append(dict(k=k, c=v['c'], W=v['W'], D=v['D'], esito=v['esito'], porta=v['porta'], oggetti=sorted(cambiate[k])))
    print("RISULTATO   ", v['tipo'], v['c'], f"{v['W']} x {v['D']}", v['esito'] or ('porta' if v['porta'] else 'NON ricostruita'), sorted(cambiate[k]))
if USCITA:
    json.dump(el, open(USCITA, "w"), indent=0)
