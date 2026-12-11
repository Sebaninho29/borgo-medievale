# Carica pacchetti di asset in MPFB come fa il suo pulsante "Load pack": controllo + estrazione nei dati utente
import sys, zipfile, importlib
importlib.import_module("bl_ext.user_default.mpfb")
from bl_ext.user_default.mpfb.services.assetservice import AssetService
from bl_ext.user_default.mpfb.services.locationservice import LocationService
dest = LocationService.get_user_data()
for z in sys.argv[sys.argv.index("--") + 1:]:
    err = AssetService.check_asset_pack_zip(z)
    if err: print("RIFIUTATO", z, err); continue
    zipfile.ZipFile(z).extractall(dest)
    print("CARICATO", z.split("\\")[-1].split("/")[-1])
AssetService.update_all_asset_lists() if hasattr(AssetService, "update_all_asset_lists") else None
print("DATI", dest)
