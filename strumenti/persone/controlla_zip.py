# Controllo di uno zip di asset: estensioni, percorsi pericolosi, eseguibili (solo lettura)
import sys, zipfile, collections, posixpath
for z in sys.argv[1:]:
    zf = zipfile.ZipFile(z)
    est = collections.Counter(); male = []; sosp = []; tot = 0
    for i in zf.infolist():
        n = i.filename; tot += i.file_size
        if n.startswith('/') or '..' in n.split('/') or ':' in n or '\\' in n: male.append(n)
        e = posixpath.splitext(n)[1].lower(); est[e] += 1
        if e in ('.py','.pyc','.exe','.dll','.bat','.cmd','.ps1','.sh','.js','.vbs','.so','.dylib','.jar','.msi','.lnk','.scr','.com','.blend','.html','.htm'):
            sosp.append(n)
    top = sorted({i.filename.split('/')[0] for i in zf.infolist()})
    print(f"== {z.split('/')[-1]}: {len(zf.infolist())} file, {tot/1e6:.0f} MB scompattati, radice {top}")
    print("   estensioni:", dict(est.most_common()))
    print("   percorsi pericolosi:", male[:5] or "nessuno")
    print("   file sospetti:", sosp[:10] or "nessuno")
