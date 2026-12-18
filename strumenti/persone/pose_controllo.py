# Controllo delle compenetrazioni di una posa (Blender): per ogni fotogramma dell'azione, mesh deformate dallo
# scheletro come nel .glb (suddivisione spenta, maschere applicate). Braccia, mani e maniche (vertici pesati sulle ossa
# del braccio di un lato) contro il resto della persona (busto, capi, cintura, borse, barba) e contro l'altro braccio.
# Un vertice e' "dentro" se sta oltre la superficie piu' vicina (verso l'interno, lungo la normale della faccia) di
# piu' di TOLLERANZA. Vicino alla spalla (ascella, la prima parte dell'omero) il contatto c'e' anche a riposo: li' non
# si conta.
# Contatto (dove la posa lo prevede): per ogni richiesta {"nome", "gruppi": [[ossa], ...], "su": "busto" o [ossa],
# "max": m, "almeno": k} la distanza minima di ogni gruppo di vertici (per osso dominante: per esempio la mano, o
# le tre falangi di un dito) dalla superficie "su"; la richiesta e' soddisfatta se almeno k gruppi (predefinito:
# tutti) stanno entro "max". Il risultato e' la distanza del k-esimo gruppo piu' vicino.
# Usato da mpfb_pose.py (sul .blend) e da mpfb_controlla_pose.py (sul .glb importato).
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

TOLLERANZA = 0.002      # m: oltre la superficie di piu' di 2 mm = compenetrazione
VICINO = 0.07           # m: si guarda la superficie entro 7 cm (con 4 cm un braccio entrato di piu' nel busto non si vedeva)
ASCELLA = 0.60          # vertici dell'omero nella prima parte dell'osso (60% dalla spalla): ascella e fianco, contatto anche a riposo
OSSA_BRACCIO = ("upperarm", "lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky")
SALTA = ("eyebrow", "eyelashes", "low-poly", "short02", "braid01", "Icosphere")   # carte di capelli e occhi: lontane

def oggetti(rig, base=None):
    """le mesh visibili legate allo scheletro (non il corpo base nascosto, non le carte di capelli e occhi)"""
    return [o for o in bpy.data.objects if o.type == "MESH" and o.find_armature() == rig and not o.hide_render
            and o.name != base and not any(k in o.name for k in SALTA)]

def pesi_lato(o):
    """per ogni gruppo di vertici: 'l', 'r' (osso del braccio di quel lato) o None"""
    lato = {}
    for g in o.vertex_groups:
        n = g.name
        if n.startswith(OSSA_BRACCIO) and n[-2:] in ("_l", "_r"): lato[g.index] = n[-1]
        elif n.startswith(OSSA_BRACCIO) and n[-2:] in (".L", ".R"): lato[g.index] = n[-1].lower()
    return lato

class Controllo:
    def __init__(self, rig, base=None):
        self.rig = rig; self.ogg = oggetti(rig, base)
        self.spenti = []
        for o in self.ogg:   # suddivisione spenta: il .glb non ce l'ha
            for m in o.modifiers:
                if m.type == "SUBSURF" and m.show_viewport: m.show_viewport = False; self.spenti.append(m)
        self.lati = {o.name: pesi_lato(o) for o in self.ogg}
        self.spalla = {s: n for s in "lr" for n in ("upperarm_" + s, "upperarm." + s.upper()) if n in rig.pose.bones}

    def chiudi(self):
        for m in self.spenti: m.show_viewport = True

    def mesh_al_fotogramma(self, f):
        """vertici (mondo), pesi del braccio per lato, facce, oggetto di ogni faccia"""
        bpy.context.scene.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        V, WL, WR, F, FO, VO, OS = [], [], [], [], [], [], []
        for k, o in enumerate(self.ogg):
            ev = o.evaluated_get(dg); me = ev.to_mesh(); M = ev.matrix_world
            n = len(me.vertices); co = np.empty(n * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
            co = co @ np.array(M.to_3x3()).T + np.array(M.translation)
            wl = np.zeros(n); wr = np.zeros(n); lati = self.lati[o.name]
            nomi = {g.index: g.name for g in o.vertex_groups}
            for v in me.vertices:
                top = max(v.groups, key=lambda g: g.weight, default=None)
                OS.append(nomi.get(top.group, "?") if top else "?"); VO.append(k)
                for g in v.groups:
                    s = lati.get(g.group)
                    if s == "l": wl[v.index] += g.weight
                    elif s == "r": wr[v.index] += g.weight
            off = sum(len(x) for x in V)
            V.append(co); WL.append(wl); WR.append(wr)
            for p in me.polygons: F.append([off + i for i in p.vertices]); FO.append(k)
            ev.to_mesh_clear()
        self.VO, self.OS = VO, OS
        return np.concatenate(V), np.concatenate(WL), np.concatenate(WR), F, FO

    def fotogramma(self, f, dettagli=False, contatti=None):
        V, WL, WR, F, FO = self.mesh_al_fotogramma(f)
        busto = (WL < 0.1) & (WR < 0.1)
        braccio = {"l": WL > 0.5, "r": WR > 0.5}
        Vv = [Vector(x) for x in V]
        def albero(sel):
            ff = [i for i, p in enumerate(F) if all(sel[j] for j in p)]
            return BVHTree.FromPolygons(Vv, [F[i] for i in ff]), ff
        t_busto, f_busto = albero(busto)
        t_br = {s: albero(braccio[s]) for s in "lr"}
        risultato = {"dentro": 0, "max_mm": 0.0, "dove": {}}
        if dettagli: risultato["vertici"] = []
        for s in "lr":
            pb = self.rig.pose.bones[self.spalla[s]]
            h = np.array(self.rig.matrix_world @ pb.head); ax = np.array(self.rig.matrix_world @ pb.tail) - h
            t = (V - h) @ ax / (ax @ ax)   # posizione lungo l'omero (0 spalla, 1 gomito)
            omero = np.array([o_.startswith(self.spalla[s]) for o_ in self.OS])
            idx = np.nonzero(braccio[s] & ~(omero & (t < ASCELLA)))[0]
            altro = "r" if s == "l" else "l"
            for nome, (t, ff) in (("busto", (t_busto, f_busto)), ("braccio_" + altro, t_br[altro])):
                for i in idx:
                    q, n, fi, d = t.find_nearest(Vv[i], VICINO)
                    if q is None: continue
                    pen = -(Vv[i] - q).dot(n)
                    if pen > TOLLERANZA:
                        risultato["dentro"] += 1; risultato["max_mm"] = max(risultato["max_mm"], pen * 1000)
                        chi = self.ogg[FO[ff[fi]]].name if nome == "busto" else nome
                        k = f"braccio_{s} in {chi}"; risultato["dove"][k] = risultato["dove"].get(k, 0) + 1
                        if dettagli: risultato["vertici"].append((self.ogg[self.VO[i]].name, self.OS[i], [round(x, 3) for x in V[i]], chi, round(pen * 1000, 1)))
        risultato["max_mm"] = round(risultato["max_mm"], 1)
        if contatti:
            OS = np.array(self.OS); alberi = {}
            risultato["contatti"] = {}; risultato["manca_mm"] = 0.0
            for c in contatti:
                if c["su"] == "busto": T = t_busto
                else:   # ossa (con "busto" fra loro: anche il busto, per esempio dita sull'altra mano o sul grembiule)
                    k = tuple(c["su"])
                    if k not in alberi:
                        sel = np.isin(OS, [x for x in k if x != "busto"])
                        alberi[k] = albero(sel | busto if "busto" in k else sel)[0]
                    T = alberi[k]
                dm = []
                for g in c["gruppi"]:
                    d_ = 0.2
                    for i in np.nonzero(np.isin(OS, g))[0]:
                        h = T.find_nearest(Vv[i], d_)
                        if h[0] is not None: d_ = min(d_, h[3])
                    dm.append(d_)
                d = sorted(dm)[min(c.get("almeno", len(dm)), len(dm)) - 1]
                risultato["contatti"][c["nome"]] = round(d * 1000, 1)
                risultato["manca_mm"] += max(0.0, d - c["max"]) * 1000
            risultato["manca_mm"] = round(risultato["manca_mm"], 1)
        return risultato

    def azione(self, az, passo=1, contatti=None):
        """controllo su tutti i fotogrammi dell'azione (attiva sullo scheletro durante il controllo)"""
        ad = self.rig.animation_data; prima = (ad.action, getattr(ad, "action_slot", None))
        ad.action = az
        try:
            if az.slots and ad.action_slot is None: ad.action_slot = az.slots[0]
        except Exception: pass
        f0, f1 = (int(round(v)) for v in az.frame_range)
        per = {}
        for f in range(f0, f1 + 1, passo): per[f] = self.fotogramma(f, contatti=contatti)
        ad.action = prima[0]
        peggiore = max(per, key=lambda f: (per[f]["dentro"], per[f]["max_mm"]))
        dove = {}
        for r in per.values():
            for k, n in r["dove"].items(): dove[k] = max(dove.get(k, 0), n)
        out = {"azione": az.name, "fotogrammi": len(per), "con_compenetrazioni": sum(1 for r in per.values() if r["dentro"]),
               "vertici_max": per[peggiore]["dentro"], "profondita_max_mm": max(r["max_mm"] for r in per.values()),
               "fotogramma_peggiore": peggiore, "dove": dove}
        if contatti:   # la distanza peggiore (piu' grande) di ogni contatto su tutti i fotogrammi, in mm
            out["contatti_mm"] = {c["nome"]: max(r["contatti"][c["nome"]] for r in per.values()) for c in contatti}
            out["contatti_max_mm"] = {c["nome"]: c["max"] * 1000 for c in contatti}
            out["senza_contatto"] = sum(1 for r in per.values() if r["manca_mm"] > 0)
            out["peggiore_contatto"] = max(per, key=lambda f: per[f]["manca_mm"])
        return out
