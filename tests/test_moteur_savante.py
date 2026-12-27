import hashlib
import io
import json
import pathlib
import subprocess
import sys
import threading
import types
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import config  # noqa: E402
import moteur_savante as M  # noqa: E402
import passerelle  # noqa: E402
import premiere_fois as P  # noqa: E402
import reglages as R  # noqa: E402
import telechargement as T  # noqa: E402

CARTE = {"nom": "RTX 4050", "total": 6 * 2**30, "utilise": 0, "pilote": "591.44"}


@pytest.fixture
def dossier(monkeypatch, tmp_path):
    """Un Malo-IA vide dans un dossier temporaire."""
    d = tmp_path / "polystrata"
    monkeypatch.setattr(config, "BASE", tmp_path)
    monkeypatch.setattr(config, "ETAT", tmp_path)
    for nom, chemin in dict(DOSSIER="", PROGRAMME="programme", NVIDIA="nvidia", VOCABULAIRE="vocabulaire", PROFIL="profil.txt", CONFIG="config.json", POIDS=M.POIDS.name).items():
        monkeypatch.setattr(M, nom, d / chemin)
    monkeypatch.setattr(R, "carte", lambda: CARTE)
    monkeypatch.setattr(T, "ATTENTE", 0)
    R.stop.clear()
    return d


def archive(**fichiers):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, c in fichiers.items():
            z.writestr(n.replace("__", "/"), c)
    return b.getvalue()


@pytest.fixture
def depot():
    """Serveur de fichiers qui coupe la connexion une fois sur deux au milieu du fichier."""
    contenus, demandes = {}, []

    class Depot(BaseHTTPRequestHandler):
        def log_message(s, *a):
            pass

        def do_GET(s):
            if s.path not in contenus:
                return s.send_error(404)
            debut = int(s.headers["Range"].split("=")[1].rstrip("-"))
            demandes.append((s.path, debut))
            reste = contenus[s.path][debut:]
            s.send_response(206)
            s.send_header("Content-Length", str(len(reste)))
            s.end_headers()
            s.wfile.write(reste[: len(reste) // 2] if len(demandes) % 2 else reste)

    s = ThreadingHTTPServer(("127.0.0.1", 0), Depot)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def ajouter(nom, octets):
        contenus["/" + nom] = octets
        return {"adresse": "http://127.0.0.1:%d/%s" % (s.server_port, nom), "octets": len(octets), "sha256": hashlib.sha256(octets).hexdigest()}

    ajouter.demandes = demandes
    yield ajouter
    s.shutdown()
    s.server_close()


def test_installation_complete_malgre_les_coupures(dossier, depot, monkeypatch):
    monkeypatch.setattr(M, "SOURCE_PROGRAMME", depot("p.zip", archive(**{"strata-poly.exe": "moteur" * 90})))
    monkeypatch.setattr(M, "SOURCE_NVIDIA", depot("n.whl", archive(**{"nvidia__cu13__bin__x86_64__" + n: n * 50 for n in M.DLL}, **{"nvidia__cu13__include__cublas.h": "inutile"})))
    monkeypatch.setattr(M, "SOURCE_IA", depot("ia", b"poids" * 900))
    monkeypatch.setattr(M, "preparer_vocabulaire", lambda: None)
    assert not M.fiche()["installe"] and M.fiche()["telechargement"] > 0
    M.installer()
    assert M.fiche()["installe"] and M.fiche()["telechargement"] == pytest.approx(sum(s["octets"] for s in (M.SOURCE_IA, M.SOURCE_PROGRAMME, M.SOURCE_NVIDIA)) / 1e9)
    assert sorted(p.name for p in M.NVIDIA.iterdir()) == sorted(M.DLL)
    assert not [p for p in dossier.iterdir() if p.suffix in (".zip", ".part", ".neuf")]
    assert any(debut for _, debut in depot.demandes)  # la suite a été demandée, pas le fichier entier


def test_fichier_copie_puis_controle(dossier, depot, monkeypatch):
    monkeypatch.setattr(M, "SOURCE_PROGRAMME", depot("p.zip", archive(**{"strata-poly.exe": "moteur"})))
    monkeypatch.setattr(M, "SOURCE_IA", depot("ia", b"poids" * 900))
    monkeypatch.setattr(M, "preparer_vocabulaire", lambda: None)
    composant = config.BASE / "components" / "engine" / "x"
    composant.mkdir(parents=True)
    for n in M.DLL:
        (composant / n).write_text("dll")
    dossier.mkdir()
    M.POIDS.write_bytes(b"poids" * 900)
    M.installer()
    assert M.nvidia() == composant and {c for c, _ in depot.demandes} == {"/p.zip"}
    M.POIDS.write_bytes(b"faux!" * 900)
    with pytest.raises(R.Refus, match="abîmé"):
        M.installer()
    assert not M.POIDS.exists() and not M.fiche()["installe"]


def test_adresse_disparue(dossier, depot):
    source = dict(depot("a", b"x"), adresse=depot("a", b"x")["adresse"] + "bis")
    with pytest.raises(R.Refus, match="téléchargement a échoué"):
        T.recuperer(source, dossier / "a.part", "du fichier")


def test_pilote_trop_ancien_refuse_avant_le_telechargement(dossier, monkeypatch):
    monkeypatch.setattr(R, "carte", lambda: dict(CARTE, pilote="576.80"))
    monkeypatch.setattr(R, "catalogue", lambda refaire=False: [M.fiche()])
    monkeypatch.setattr(R, "disques", lambda refaire=False: [{"lettre": R.LOCAL, "eligible": True, "libre": 10**12, "marge": 0}])
    monkeypatch.setattr(R, "lancer", lambda *a: pytest.fail("téléchargement lancé"))
    with pytest.raises(R.Refus, match="580.65"):
        R.telecharger(M.FAMILLE, M.MODELE, R.LOCAL)


def test_reglages_et_options(dossier, monkeypatch):
    monkeypatch.setattr(R, "FICHIER", config.BASE / "reglages.json")
    monkeypatch.setattr(R, "catalogue", lambda refaire=False: [dict(M.fiche(), installe=True)])
    monkeypatch.setattr(R, "disques", lambda refaire=False: [])
    monkeypatch.setattr(M, "nvidia", lambda: M.NVIDIA)
    r = R.valider(P.reglages_de_depart(P.SAVANTE, 7))
    assert (r["famille"], r["contexte"], r["extraits"], r["brouillon"]) == ("polystrata", "16k", 12, "off")
    with pytest.raises(R.Refus, match="12 extraits"):
        R.valider(dict(r, extraits=16))
    dossier.mkdir()
    monkeypatch.setattr(M, "ecran_ailleurs", lambda: True)
    M.ecrire_config(dict(r, avance="STRATA_VRAM_PHYSICAL=0"))
    assert json.loads(M.CONFIG.read_text(encoding="utf-8"))["env"] == {"STRATA_VRAM_PHYSICAL": "0"}  # le choix de la personne passe avant
    monkeypatch.setattr(M, "ecran_ailleurs", lambda: False)
    M.ecrire_config(dict(r, avance="threads=6\nSTRATA_ESSAI=1", reserve_vram=100))
    c = json.loads(M.CONFIG.read_text(encoding="utf-8"))
    a = c["args"]
    assert a[a.index("--max-context") + 1] == "16384" and a[a.index("--threads") + 1] == "6" and a[a.index("--vram-reserve-mib") + 1] == "256"
    assert "--tail-skip" in a and "--vram-pool" in a and c["env"] == {"STRATA_ESSAI": "1"}
    assert "--tail-skip" not in M.options(r, dict(CARTE, total=16 * 2**30)) and "--vram-reserve-mib" not in M.options(r, CARTE)


def test_choix_selon_la_carte(tmp_path):
    assert P.modeles_possibles(15.6, 5.9) == [P.RAPIDE, P.SAVANTE]
    assert P.modeles_possibles(15.6, 7.9) == [P.RAPIDE, P.SAVANTE, P.PETIT]
    assert P.fichiers_du_modele(tmp_path, P.SAVANTE) == []
    (tmp_path / "sous").mkdir()
    f = tmp_path / "sous" / M.POIDS.name
    f.write_text("x")
    assert P.fichiers_du_modele(tmp_path, P.SAVANTE) == [f]


FAUX_SERVEUR = """
import http.server, json, sys
class H(http.server.BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def do_GET(s):
        s.send_response(200); s.end_headers(); s.wfile.write(json.dumps({"loaded": True}).encode())
if sys.argv[1] == "panne": sys.exit("carte trop petite")
http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
"""


def test_demarrage_arret_et_panne(dossier, monkeypatch):
    import moteur_ollama

    monkeypatch.setattr(M, "racine_strata", lambda: config.BASE)
    port = moteur_ollama.port_libre()
    monkeypatch.setattr(M, "python_strata", lambda *a, **k: ([sys.executable, "-c", FAUX_SERVEUR, str(port)], dict(creationflags=R.NW, stdin=subprocess.DEVNULL)))
    assert M.demarrer({}, port).returncode == 0 and M.repond(port)
    assert M.arreter() and not M.arreter() and not M.repond(port)
    monkeypatch.setattr(M, "python_strata", lambda *a, **k: ([sys.executable, "-c", FAUX_SERVEUR, "panne"], dict(creationflags=R.NW, stdin=subprocess.DEVNULL)))
    p = M.demarrer({}, port)
    assert p.returncode == 1 and "carte trop petite" in p.stderr and M.serveur is None


def test_malo_ia_lance_le_bon_moteur(dossier, monkeypatch):
    from test_malo_ia import malo_ia

    faits = []
    dossier.mkdir()
    monkeypatch.setattr(malo_ia, "log", lambda *a: None)
    monkeypatch.setattr(malo_ia, "agrandir_reserve", lambda gio: faits.append(gio))
    monkeypatch.setattr(malo_ia, "strata", lambda *a, **k: pytest.fail("moteur de Strata lancé"))
    monkeypatch.setattr(R, "catalogue", lambda refaire=False: [M.fiche()])
    monkeypatch.setattr(M, "nvidia", lambda: M.NVIDIA)
    monkeypatch.setattr(M, "demarrer", lambda r: faits.append("demarre") or subprocess.CompletedProcess([], 0, "", ""))
    monkeypatch.setattr(M, "arreter", lambda: True)
    assert malo_ia.demarrer(dict(R.DEFAUT, famille=M.FAMILLE, modele=M.MODELE, contexte="16k")).returncode == 0 and malo_ia.arreter_moteur() == 0
    assert faits == [14, "demarre"]
    assert "internet" in json.loads(M.CONFIG.read_text(encoding="utf-8")).get("mcp_servers", {}) or not malo_ia.C["internet"]["propose"]


def test_carte_pleine_en_francais():
    panne = b'data: {"error": {"message": "not enough VRAM to grow the attention cache to 24576 rows", "type": "server_error"}}\n'
    assert json.loads(passerelle.traduire_panne(panne)[5:])["error"] == {"message": passerelle.CARTE_PLEINE, "type": "server_error"}
    for autre in (b"\n", b'data: {"choices": [{"delta": {"content": "not enough VRAM"}}]}\n', b'data: not enough VRAM "error"\n'):
        assert passerelle.traduire_panne(autre) == autre


def test_conversation_trop_longue_en_francais():
    refus = b'{"error": {"message": "request exceeds the context window: prompt (24521 tokens)"}}'
    assert json.loads(passerelle.traduire_refus(refus))["error"]["message"] == passerelle.TROP_LONG
    assert passerelle.traduire_refus(b'{"error": "autre"}') == b'{"error": "autre"}'


@pytest.mark.parametrize("sortie, attendu", [("Disabled, No\n", True), ("Enabled, Yes\n", False), ("Disabled, Yes\n", False), ("", False), ("Disabled, No\nEnabled, Yes\n", False)])
def test_carte_sans_ecran_utilisee_en_entier(monkeypatch, sortie, attendu):
    monkeypatch.setattr(M.subprocess, "run", lambda *a, **k: types.SimpleNamespace(stdout=sortie))
    assert M.ecran_ailleurs() is attendu
