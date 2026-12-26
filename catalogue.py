# Liste des modeles connus du moteur Strata et de leurs dossiers. Lecture seule. Se lance avec le Python du moteur ; resultat JSON sur la sortie.
import sys, json, pathlib

sys.path.insert(0, sys.argv[1])
from strata_cli.launch import catalog as C

c = C.Catalog()
L = []
base = pathlib.Path(sys.argv[2])
for x in c.rows():
    d = {
        "famille": x.family,
        "titre": x.family_title,
        "modele": x.model,
        "tag": x.id,
        "description": x.about,
        "telechargement": x.download_gb,
        "ram": x.need_ram_gb,
        "verdict": x.verdict,
        "installe": bool(x.installed),
        "dossier": None,
        "config": None,
        "pieces": [],
        "contextes": [],
    }
    try:
        d["contextes"] = [int(v) for v in c.contexts_for(x.family, x.model)]
    except Exception:
        pass
    try:
        d["dossier"] = str(c.model_folder(base, x.family, x.model))
    except Exception:
        pass
    if x.installed:
        try:
            p = c.installed_config(c.tag_of(x.family, x.model))
            a = [str(v) for v in json.loads(p.read_text(encoding="utf-8-sig"))["args"]]
            d["config"] = str(p)
            d["pieces"] = [v for v in a if len(v) > 3 and v[1:3] == ":\\" and v.lower().startswith(str(base).lower() + "\\")]
        except Exception as e:
            d["erreur"] = repr(e)[:200]
    L.append(d)
sys.stdout.reconfigure(encoding="utf-8")
print("@@" + json.dumps(L, ensure_ascii=False))
