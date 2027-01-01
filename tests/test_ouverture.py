import json
import pathlib
import subprocess
import sys
import threading
import urllib.error
import urllib.request

import pytest

APP = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "tests"))
from test_malo_ia import malo_ia, passerelle, reglages  # noqa: E402


@pytest.fixture
def lanceur(monkeypatch, tmp_path):
    appels = []
    monkeypatch.setattr(malo_ia, "log", lambda *a: None)
    monkeypatch.setattr(malo_ia, "agrandir_reserve", lambda *a: None)
    monkeypatch.setattr(malo_ia, "brancher_internet", lambda r: None)
    monkeypatch.setattr(malo_ia.time, "sleep", lambda s: None)
    monkeypatch.setattr(reglages, "fiche", lambda *a: {"config": "x"})
    monkeypatch.setattr(malo_ia, "annule", threading.Event())
    codes = []

    def strata(*a, t=0):
        appels.append(a[:2])
        code, texte = (0, "") if a[-1] == "--stop" else codes.pop(0)
        return subprocess.CompletedProcess(a, code, texte, "")

    monkeypatch.setattr(malo_ia, "strata", strata)
    monkeypatch.setattr(malo_ia.depart, "retenir", lambda *a: appels.append("retenu"))
    monkeypatch.setattr(malo_ia.depart, "oublier", lambda: appels.append("oublie"))
    return appels, codes


def test_echec_du_depart_direct_revient_au_depart_complet(lanceur, monkeypatch):
    appels, codes = lanceur
    profils = iter(["launch-x", None])
    monkeypatch.setattr(malo_ia.depart, "profil_direct", lambda *a: next(profils))
    codes += [(6, "server_exited"), (0, "")]
    assert malo_ia.demarrer(dict(reglages.DEFAUT)).returncode == 0
    assert appels == [("runtime", "start"), "oublie", ("launch", "--stop"), ("launch", "--family"), "retenu"]


def test_manque_de_memoire_passager_garde_le_depart_direct(lanceur, monkeypatch):
    appels, codes = lanceur
    monkeypatch.setattr(malo_ia.depart, "profil_direct", lambda *a: "launch-x")
    codes += [(6, "[pinned-memory-exhausted] ..."), (0, "")]
    assert malo_ia.demarrer(dict(reglages.DEFAUT)).returncode == 0
    assert appels == [("runtime", "start"), ("launch", "--stop"), ("runtime", "start")]


def test_fermer_pendant_le_chargement_arrete_les_essais(lanceur, monkeypatch):
    appels, codes = lanceur
    monkeypatch.setattr(malo_ia.depart, "profil_direct", lambda *a: malo_ia.annule.set())
    codes += [(1, "")]
    assert malo_ia.demarrer(dict(reglages.DEFAUT)).returncode == malo_ia.ANNULE
    assert appels == [("launch", "--family")]


@pytest.fixture
def adresse(monkeypatch):
    monkeypatch.setattr(passerelle, "PORT", 0)
    s = passerelle.demarrer()
    monkeypatch.setattr(passerelle, "PORT", s.server_address[1])
    yield "http://127.0.0.1:%d" % s.server_address[1]
    s.shutdown()


@pytest.mark.parametrize("etat", ["chargement", "panne"])
def test_pendant_le_chargement_page_d_attente_et_moteur_injoignable(adresse, monkeypatch, etat):
    monkeypatch.setattr(reglages, "moteur", {"etat": etat, "message": "essai"})
    with urllib.request.urlopen(adresse + "/?lang=fr") as r:
        page = r.read().decode()
    assert "malo.question" in page and "/*NOM*/" not in page
    with urllib.request.urlopen(adresse + "/depart") as r:
        assert json.load(r)["etat"] == etat
    with pytest.raises(urllib.error.HTTPError) as e:  # la commande malo attend : elle ne doit pas croire l'IA prête
        urllib.request.urlopen(adresse + "/health")
    assert e.value.code == 503


def test_relancer_refuse_sans_origine(adresse):
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(urllib.request.Request(adresse + "/depart/relancer", data=b"{}"))
    assert e.value.code == 403 and not reglages.a_relancer.is_set()


def test_port_pris_sans_attendre():
    import socket
    import time

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        p = s.getsockname()[1]
        assert malo_ia.port_pris(p)
    debut = time.perf_counter()
    assert not malo_ia.port_pris(p)
    assert time.perf_counter() - debut < 0.5


def test_place_pour_les_programmes_de_la_carte():
    assert malo_ia.ENV["CUDA_CACHE_MAXSIZE"] == "4294967296"


def test_disque_du_modele_absent_affiche_la_raison(lanceur, monkeypatch):
    monkeypatch.setattr(malo_ia, "suspendre", lambda: None)
    monkeypatch.setattr(reglages, "moteur", {"etat": "arret", "message": ""})

    def absent(r):
        raise reglages.Refus("Le disque X: est-il branché ?")

    monkeypatch.setattr(reglages, "placer", absent)
    malo_ia.ouvrir()
    assert reglages.moteur == {"etat": "panne", "message": "Le disque X: est-il branché ?"}


@pytest.mark.parametrize("illisible", [False, True])
def test_question_quand_la_memoire_est_basse(monkeypatch, illisible):
    import types

    questions = []

    def lister(carte):
        if illisible:
            raise OSError("essai")
        return [{"nom": "Gros", "ram": 3 * 2**30}]

    monkeypatch.setattr(malo_ia, "log", lambda *a: None)
    monkeypatch.setattr(malo_ia.programmes, "lister", lister)
    monkeypatch.setattr(malo_ia, "port_pris", lambda p: False)
    monkeypatch.setattr(malo_ia, "nuit", lambda *a: False)
    monkeypatch.setattr(malo_ia.ctypes, "windll", types.SimpleNamespace(kernel32=types.SimpleNamespace(CreateMutexW=lambda *a: 1, GetLastError=lambda: 0)))
    monkeypatch.setattr(malo_ia.psutil, "virtual_memory", lambda: types.SimpleNamespace(available=39 * 2**30))
    monkeypatch.setattr(malo_ia, "boite", lambda t, *a: questions.append(t) or 7)
    malo_ia.main()  # réponse « Non » : rien ne s'ouvre
    assert len(questions) == 1 and ("illisible" if illisible else "Gros (3.0 Go)") in questions[0]


def test_ia_gardee_prete_arretee_la_nuit_ou_sans_memoire(monkeypatch):
    import datetime

    monkeypatch.setitem(malo_ia.C, "nuit", dict(malo_ia.C["nuit"], actif=True, debut="21:45", fin="07:00", rappel="21:55", limite="22:00"))
    jour, soir = datetime.datetime(2026, 1, 1, 15), datetime.datetime(2026, 1, 1, 21, 50)
    assert malo_ia.arret_ia_gardee(jour, 0) == ""
    assert malo_ia.arret_ia_gardee(jour, 5) == "mémoire basse"
    assert malo_ia.arret_ia_gardee(soir, 0) == "plage de nuit"
