# Tabella della folla (persone/folla.json), in comune fra gli script della catena delle persone MPFB.
# Ogni persona e' una riga: corpo, vestiti, capi da simulare, posa, strati, volto, pelle, esportazione. Gli script non
# hanno piu' rami per nome: leggono la riga della persona (il nome degli oggetti nel .blend e' l'"id" della riga).
# Misure: le misure di forma (lunghezze, larghezze, quote dei perni...) sono tarate su un corpo di riferimento e si
# scalano sulla statura della persona: k = statura / statura di riferimento, arrotondato al millesimo (per il corpo
# su cui sono state tarate k vale esattamente 1, quindi il risultato non cambia). Spessori e distanze dalla pelle
# (stoffa, cuoio, stacchi di pochi mm) non si scalano.
import json, os

RADICE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # cartella del progetto
TABELLA = os.path.join(RADICE, "persone", "folla.json")

def tabella():
    with open(TABELLA, encoding="utf-8") as f:
        return json.load(f)

def riga(id_):
    """la riga della persona (KeyError se manca)"""
    for p in tabella()["persone"]:
        if p["id"] == id_: return p
    raise KeyError(f"persona '{id_}' non in {TABELLA}")

def capo_guardaroba(chiave):
    """parametri di simulazione del capo (sezione 'guardaroba')"""
    return dict(tabella()["guardaroba"][chiave])

def statura(corpo):
    """statura (m) dal corpo semplificato (oggetto <id>_corpo), coordinate della mesh (posa di riposo, piedi a terra):
    dalla pianta dei piedi alla cima della testa, al decimo di millimetro"""
    zs = [v.co.z for v in corpo.data.vertices]
    return round(max(zs) - min(zs), 4)

def scala(h, rif):
    """fattore di scala delle misure tarate sul corpo alto rif (m), al millesimo: 1.0 esatto per il corpo di riferimento"""
    return round(h / rif, 3)

def quota(z, k):
    """quota scalata; i limiti "infiniti" (|z| >= 9, nei perni della simulazione) restano come sono"""
    return z if abs(z) >= 9 else z * k
