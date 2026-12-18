# Catena delle persone a lotti: per ogni persona di persone/folla.json fa tutti i passi, dalla creazione con MPFB al
# .glb per il telefono, in una cartella sua (le texture di ogni passo vanno in <cartella>/textures/...).
# Passi: persona (mpfb_persone) -> animazione (mpfb_trasferisci + mpfb_posa_ferma, sul .blend della persona) ->
# prima (mpfb_strati) -> realismo (mpfb_realismo_vestiti) -> dopo (mpfb_strati) -> volti -> pelle -> pose (mpfb_pose,
# solo se la persona ha pose oltre la ferma: <id>_pose.blend) -> esporta (glb).
# I passi gia' fatti (elenco in <cartella>/passi.json) si saltano; con --da <passo> si rifa' da quel passo in poi.
# Si lancia con il Python di sistema (non quello di Blender): ogni passo e' un Blender in background, uno alla volta
# (la simulazione della stoffa vuole un solo Blender aperto).
# Uso: python strumenti/persone/folla_lotti.py [id ...] [--fase N] [--cartella DIR] [--da PASSO]
#   senza id: tutte le persone della tabella (con --fase: solo quelle della fase)
import json, os, subprocess, sys, time, argparse

# ---------------------------------------------------------------- parametri
BLENDER = os.environ.get("BLENDER", r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe")
QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.append(QUI)
import folla
CARTELLA = os.path.join(folla.RADICE, "anteprime", "prova_persone", "folla")   # una sottocartella per persona
PASSI = ["persona", "animazione", "prima", "realismo", "dopo", "volti", "pelle", "pose", "esporta"]

def comandi(R, D):
    """i Blender da lanciare per ogni passo della persona R nella cartella D: {passo: [(log, argomenti)]}"""
    n = R["id"]; b = lambda nome: os.path.join(D, nome)
    s = lambda script: os.path.join(QUI, script)
    def bl(blend, script, *arg): return [BLENDER, "-b"] + ([blend] if blend else []) + ["--python-exit-code", "1", "--python", s(script), "--"] + [str(x) for x in arg]
    po = R.get("posa", {})
    es = R.get("esporta", {})
    pose = [x for x in es.get("pose", []) if x != "ferma"]
    finale = b(f"{n}_pose.blend") if pose else b(f"{n}.blend")   # da qui si esporta
    return {
        "persona":    [("persona", bl(None, "mpfb_persone.py", n, D))],
        "animazione": [("trasferisci", bl(b(f"{n}_mpfb.blend"), "mpfb_trasferisci.py", f"{n}_rig", "UAL_rig", po.get("clip", "Idle_Loop"))),
                       ("posa", bl(b(f"{n}_mpfb.blend"), "mpfb_posa_ferma.py", f"{n}_rig", po.get("apertura", 0.18)))],
        "prima":      [("strati_prima", bl(b(f"{n}_mpfb.blend"), "mpfb_strati.py", "prima", b(f"{n}_prima.blend")))],
        "realismo":   [("realismo", bl(b(f"{n}_prima.blend"), "mpfb_realismo_vestiti.py", b(f"{n}_real.blend")))],
        "dopo":       [("strati_dopo", bl(b(f"{n}_real.blend"), "mpfb_strati.py", "dopo", b(f"{n}_strati.blend")))],
        "volti":      [("volti", bl(b(f"{n}_strati.blend"), "mpfb_volti.py", n, b(f"{n}_volti.blend")))],
        "pelle":      [("pelle", bl(b(f"{n}_volti.blend"), "mpfb_pelle.py", n, b(f"{n}.blend")))],
        "pose":       [("pose", bl(b(f"{n}.blend"), "mpfb_pose.py", n, finale))] if pose else [],
        "esporta":    [(f"esporta_{px}", bl(finale, "mpfb_esporta.py", b(f"{n}_tel{px}.glb"), px, b(f"numeri_{n}_tel{px}.json"),
                                            es.get("tetto", 15000))) for px in es.get("px", [1024, 512])],
    }

def fai(R, cartella, da=None):
    n = R["id"]; D = os.path.join(cartella, n); os.makedirs(D, exist_ok=True)
    f_passi = os.path.join(D, "passi.json")
    fatti = json.load(open(f_passi, encoding="utf-8")) if os.path.exists(f_passi) else []
    if da: fatti = [p for p in fatti if PASSI.index(p) < PASSI.index(da)]   # da li' in poi si rifa'
    C = comandi(R, D); t0 = time.time()
    for p in PASSI:
        if p in fatti: continue
        for nome_log, cmd in C[p]:
            t = time.time(); print("%s %-10s %-12s" % (time.strftime("%H:%M:%S"), n, nome_log), end="", flush=True)
            with open(os.path.join(D, f"log_{nome_log}.txt"), "w", encoding="utf-8") as lg:
                r = subprocess.run(cmd, stdout=lg, stderr=subprocess.STDOUT)
            print(" %4.0f s%s" % (time.time() - t, "" if r.returncode == 0 else "  ERRORE (codice %d)" % r.returncode), flush=True)
            if r.returncode != 0:
                coda = open(os.path.join(D, f"log_{nome_log}.txt"), encoding="utf-8", errors="replace").read().splitlines()[-15:]
                print("\n".join("    " + x for x in coda))
                return False
        fatti.append(p); json.dump(fatti, open(f_passi, "w", encoding="utf-8"))
    print("%s %-10s fatta in %.1f min" % (time.strftime("%H:%M:%S"), n, (time.time() - t0) / 60), flush=True)
    return True

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="catena delle persone a lotti (persone/folla.json)")
    ap.add_argument("id", nargs="*"); ap.add_argument("--fase", type=int); ap.add_argument("--cartella", default=CARTELLA)
    ap.add_argument("--da", choices=PASSI)
    a = ap.parse_args()
    righe = folla.tabella()["persone"]
    if a.id:
        noti = {r["id"]: r for r in righe}
        for x in a.id:
            if x not in noti: sys.exit(f"persona '{x}' non in {folla.TABELLA}")
        righe = [noti[x] for x in a.id]
    if a.fase is not None: righe = [r for r in righe if r.get("fase") == a.fase]
    falliti = [r["id"] for r in righe if not fai(r, os.path.abspath(a.cartella), a.da)]
    print("FINE: %d persone, %d con errori%s" % (len(righe), len(falliti), (": " + ", ".join(falliti)) if falliti else ""))
    sys.exit(1 if falliti else 0)
