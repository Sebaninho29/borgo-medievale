# A cosa serve: confronta due firme scritte da firma_generatore.py e dice quali oggetti e quali stati casuali (RNG, RNG_D) sono cambiati.
# uso: python strumenti\confronta_firme.py PRIMA.json DOPO.json [OGGETTO_DA_IGNORARE ...]
#   (dal 27/12/2026 non serve piu' ignorare Insegna_Cinghiale: ora e' identica a ogni generazione). Esce con codice 1 se resta qualche differenza.
import json, sys
a = json.load(open(sys.argv[1])); b = json.load(open(sys.argv[2])); ignora = set(sys.argv[3:])
print("stato prima:", a['stato']); print("stato dopo: ", b['stato'])
print("RNG uguale:", a['stato']['RNG'] == b['stato']['RNG'], "- RNG_D uguale:", a['stato']['RNG_D'] == b['stato']['RNG_D'])
A, B = a['oggetti'], b['oggetti']
print("oggetti:", len(A), "->", len(B))
solo_a = sorted(set(A) - set(B)); solo_b = sorted(set(B) - set(A))
print("solo prima:", solo_a); print("solo dopo:", solo_b)
diversi = [k for k in sorted(set(A) & set(B)) if A[k] != B[k]]
print("uguali:", len(set(A) & set(B)) - len(diversi), "- diversi:", len(diversi))
for k in diversi:
    print("  ", k, "(ignorato)" if k in ignora else "", "\n     prima", A[k], "\n     dopo ", B[k])
resto = [k for k in diversi if k not in ignora]
identiche = a['stato'] == b['stato'] and not solo_a and not solo_b and not resto
print("FIRME IDENTICHE" + (" (ignorati: " + ", ".join(sorted(ignora)) + ")" if ignora else "") if identiche
      else "FIRME DIVERSE: " + ", ".join(resto + solo_a + solo_b + ([] if a['stato'] == b['stato'] else ["stato"])))
sys.exit(0 if identiche else 1)
