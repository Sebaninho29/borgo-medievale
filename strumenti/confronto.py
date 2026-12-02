# A cosa serve: affianca le viste "prima" e "dopo" di scatta_dall_alto.py (tetti e sezione a 3,5 m) in un'unica immagine di confronto per vista.
# Legge CARTELLA\<vista>_{alto|pianta}_{prima|dopo}.jpg e scrive CARTELLA\<vista>_confronto.jpg.
# uso: python strumenti\confronto.py CARTELLA vista1,vista2,...   (serve Pillow)
import sys, os
from PIL import Image, ImageDraw, ImageFont
cart = sys.argv[1]; viste = sys.argv[2].split(",")
try:
    font = ImageFont.truetype("arialbd.ttf", 30)   # Arial grassetto di Windows; altrimenti il carattere di base
except OSError:
    font = ImageFont.load_default()
for v in viste:
    righe = []
    for tipo in ("alto", "pianta"):
        im = [Image.open(os.path.join(cart, f"{v}_{tipo}_{e}.jpg")).convert("RGB") for e in ("prima", "dopo")]
        w, h = im[0].size; r = Image.new("RGB", (2 * w + 10, h), "white")
        r.paste(im[0], (0, 0)); r.paste(im[1], (w + 10, 0))
        d = ImageDraw.Draw(r)
        for k, e in enumerate(("PRIMA", "DOPO")):
            t = f"{v.upper()} - {e} - {'TETTI' if tipo == 'alto' else 'SEZIONE A 3,5 M'} - NORD IN ALTO"
            x = k * (w + 10) + 12
            d.rectangle((x - 6, 8, x + d.textlength(t, font=font) + 6, 48), fill=(0, 0, 0))
            d.text((x, 10), t, fill=(255, 255, 255), font=font)
        righe.append(r)
    tot = Image.new("RGB", (righe[0].width, sum(r.height for r in righe) + 10), "white")
    tot.paste(righe[0], (0, 0)); tot.paste(righe[1], (0, righe[0].height + 10))
    tot.save(os.path.join(cart, f"{v}_confronto.jpg"), quality=88)
    print("CONFRONTO", os.path.join(cart, f"{v}_confronto.jpg"))
