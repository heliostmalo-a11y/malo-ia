"""Bouton « Coder ». Aucun test n'ouvre de fenêtre."""

import http.client
import http.server
import json
import pathlib
import re
import subprocess
import sys
import threading

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import coder  # noqa: E402
import config  # noqa: E402
import passerelle  # noqa: E402


@pytest.fixture
def lances(tmp_path, monkeypatch):
    """Le dossier temporaire est dans AppData, interdit à l'agent : AppData est déplacé pour le test."""
    L = []
    for v in ("APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(v, str(tmp_path / "AppData"))
    monkeypatch.setattr(coder, "RECENTS", tmp_path / "etat" / "projets.json")
    monkeypatch.setattr(coder.qwen, "installe", lambda: False)
    monkeypatch.setattr(coder, "dossier_propose", lambda: tmp_path / "Projets")
    monkeypatch.setattr(coder.malo, "empechement", lambda: None)
    monkeypatch.setattr(coder.subprocess, "Popen", lambda *a, **k: L.append((a[0], k)))
    return L


def test_nouveau_projet_cree_et_agent_ouvert_dedans(lances, tmp_path):
    d = coder.ouvrir(str(tmp_path / "Projets"), " Calcul de section ")
    assert pathlib.Path(d) == tmp_path / "Projets" / "Calcul de section" and pathlib.Path(d).is_dir()
    (commande, options), = lances
    assert pathlib.Path(commande[0]).name == "python.exe" and commande[-2:] == [str(config.APP / "agent" / "malo.py"), coder.malo.FENETRE]
    coder.ouvrir(d, boucle=True)
    assert lances.pop()[0][-1] == coder.malo.BOUCLE
    coder.ouvrir(d, boucle=True, auto=True)
    assert lances.pop()[0][-2:] == [coder.malo.BOUCLE, coder.malo.AUTO]
    assert str(options["cwd"]) == d and options["creationflags"] == subprocess.CREATE_NEW_CONSOLE and "shell" not in options


def test_reprend_la_derniere_conversation_du_dossier(lances, tmp_path, monkeypatch):
    monkeypatch.setattr(coder.malo, "DOSSIER", tmp_path / "agent")
    d = coder.ouvrir(str(tmp_path / "Projets"), "Déjà fait")
    coder.ouvrir(d, suite=True)  # jamais ouvert : Claude Code refuserait de reprendre
    assert coder.malo.SUITE not in lances.pop()[0] and coder.etat()["suites"] == []
    range_ = tmp_path / "agent" / "projects" / re.sub("[^a-zA-Z0-9]", "-", d)
    range_.mkdir(parents=True)
    (range_ / "x.jsonl").write_text("{}")
    assert coder.etat()["suites"] == [d]
    coder.ouvrir(d, boucle=True, auto=True, suite=True)
    assert lances.pop()[0][-3:] == [coder.malo.BOUCLE, coder.malo.AUTO, coder.malo.SUITE]
    coder.ouvrir(d)
    assert coder.malo.SUITE not in lances.pop()[0]
    options = [coder.malo.AUTO, coder.malo.SUITE]
    assert coder.malo.suite_a_choisir(options, d) == options
    (range_ / "y.jsonl").write_text("{}")
    assert coder.malo.suite_a_choisir(options, d) == [coder.malo.AUTO, "--resume"]


def test_dossier_existant_garde_ses_fichiers_et_devient_recent(lances, tmp_path):
    for n in ("a", "b"):
        (tmp_path / n).mkdir()
        (tmp_path / n / "x.py").write_text("x", encoding="utf-8")
        coder.ouvrir(str(tmp_path / n))
    coder.ouvrir(str(tmp_path / "a"))
    assert (tmp_path / "a" / "x.py").read_text(encoding="utf-8") == "x"
    assert coder.recents() == [str(tmp_path / "a"), str(tmp_path / "b")]
    coder.RECENTS.write_text("abîmé", encoding="utf-8")
    assert coder.recents() == []


@pytest.mark.parametrize("nom", ["..", ".", "a/b", "a\\b", "C:x", "con", "NUL.txt", "fin.", "x" * 61, 'a"b'])
def test_noms_refuses(lances, tmp_path, nom):
    with pytest.raises(coder.Erreur):
        coder.ouvrir(str(tmp_path), nom)
    assert not lances and not [p for p in tmp_path.iterdir()]


def test_dossiers_refuses(lances, tmp_path):
    maison = pathlib.Path.home()
    (tmp_path / "fichier").write_text("", encoding="utf-8")
    for d in ("", "relatif", "\\\\serveur\\partage", maison.anchor, str(maison), str(maison.parent), "C:\\Windows\\Temp", str(config.BASE / "app"), str(tmp_path / "absent"), str(tmp_path / "AppData")):
        with pytest.raises(coder.Erreur):
            coder.ouvrir(d)
    with pytest.raises(coder.Erreur, match="fichier porte"):
        coder.ouvrir(str(tmp_path), "fichier")
    with pytest.raises(coder.Erreur, match="introuvable"):
        coder.ouvrir(str(tmp_path / "absent"), "projet")
    assert not lances and not (tmp_path / "absent").exists()


def test_empechement_affiche_sans_rien_creer(lances, tmp_path, monkeypatch):
    monkeypatch.setattr(coder.malo, "empechement", lambda: (3, "Il manque Claude Code"))
    with pytest.raises(coder.Erreur, match="Claude Code"):
        coder.ouvrir(str(tmp_path / "Projets"), "x")
    assert not lances and not (tmp_path / "Projets").exists()


def test_qwen_code_ouvert_seulement_s_il_est_installe(lances, tmp_path, monkeypatch):
    monkeypatch.setattr(coder.qwen, "installe", lambda: True)
    monkeypatch.setattr(coder.qwen, "empechement", lambda: None)
    monkeypatch.setattr(coder.qwen, "conversations", lambda d: ["x"])
    d = coder.ouvrir(str(tmp_path / "Projets"), "x", suite=True)
    assert lances.pop()[0][-3:] == [str(config.APP / "agent" / "qwen.py"), coder.malo.FENETRE, coder.malo.SUITE]
    assert coder.etat()["programme"] == "Qwen Code" and coder.etat()["suites"] == [d]


def test_route_coder(lances, tmp_path, monkeypatch):
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), passerelle.H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    port = s.server_address[1]
    monkeypatch.setattr(passerelle, "PORT", port)
    monkeypatch.setitem(coder.config.C, "coder", {"accepter": False})
    monkeypatch.setattr(passerelle, "journal", lambda *a: None)

    def demander(methode, corps=None, origine=True):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        h = {"Content-Type": "application/json", **({"Origin": "http://127.0.0.1:%d" % port} if origine else {})} if methode == "POST" else {}
        c.request(methode, "/coder", corps, h)
        r = c.getresponse()
        return r.status, json.loads(r.read())

    try:
        assert demander("GET") == (200, {"programme": "Claude Code", "dossier": str(tmp_path / "Projets"), "recents": [], "suites": [], "refus": "", "accepter": False})
        demande = json.dumps({"dossier": str(tmp_path / "Projets"), "nom": "x", "boucle": "oui", "auto": 1, "commande": "calc"})
        assert demander("POST", demande, origine=False)[0] == 403 and not lances
        assert demander("POST", demande) == (200, {"dossier": str(tmp_path / "Projets" / "x")})
        assert len(lances) == 1 and lances[0][0][-1] == coder.malo.FENETRE
        assert demander("POST", "[]")[0] == 400 and demander("POST", "{")[0] == 400
        code, r = demander("POST", json.dumps({"dossier": "C:\\"}))
        assert code == 409 and "trop large" in r["erreur"]
    finally:
        s.shutdown()
        s.server_close()


@pytest.mark.parametrize("programme", ["malo.py", "qwen.py"])
def test_fenetre_reste_ouverte_pour_lire_l_explication(programme):
    """Lancé depuis le dossier personnel, l'agent refuse : l'explication doit rester à l'écran jusqu'à Entrée."""
    p = subprocess.run([sys.executable, "-X", "utf8", str(config.APP / "agent" / programme), coder.malo.FENETRE], cwd=pathlib.Path.home(), input=b"\n", capture_output=True, timeout=30)
    assert p.returncode == 2 and "Appuyez sur Entrée" in p.stdout.decode("utf-8")
