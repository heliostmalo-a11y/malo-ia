import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import pannes  # noqa: E402
import premiere_fois as P  # noqa: E402
import reglages as R  # noqa: E402

CARTE = {"nom": "RTX 5080", "total": 16303 * 2**20}
DISQUE = {"eligible": True, "libre": 500e9, "marge": 10 * 2**30}


def niveaux(**k):
    v = dict(dossier=pathlib.Path("D:/Malo-IA"), ram=61.6, carte=CARTE, disque=DISQUE, webview2=True)
    return [n for n, _ in P.controler(**dict(v, **k))]


@pytest.mark.parametrize("ram, vram, attendu", [(61.6, 15.9, P.COMPLET), (31.8, 15.9, P.LEGER), (61.6, 8, P.LEGER), (15.8, 24, P.PETIT), (61.6, 6, P.RAPIDE), (15.2, 6, P.RAPIDE), (7.8, 6, None), (15.8, 4, None)])
def test_modele_conseille(ram, vram, attendu):
    assert P.modele_conseille(ram, vram) == attendu


def test_controles():
    assert niveaux() == ["ok", "ok"]
    assert "attention" in niveaux(ram=31.8) and "bloquant" not in niveaux(ram=31.8)
    for refus in ({"dossier": pathlib.Path("D:/Hélène")}, {"ram": 7.8}, {"carte": {"nom": "GTX 1650", "total": 4096 * 2**20}}, {"carte": None}, {"disque": None}, {"webview2": False}):
        assert "bloquant" in niveaux(**refus), refus


def test_etapes_en_francais():
    assert P.etape_francais("downloading Qwen3.8-Flash-Next IQ3_XXS") == "Téléchargement de l'IA"
    assert P.etape_francais("Verifying a.gguf") == "Vérification de a.gguf"
    assert P.etape_francais("a.gguf") == "a.gguf"
    assert [P.duree(s) for s in (5, 150, 5400)] == ["1 min", "2 min", "1 h 30"]


def test_fichiers_du_modele_et_copie(tmp_path):
    d = tmp_path / "disque" / "models" / "IQ3_XXS"
    d.mkdir(parents=True)
    (d / "Qwen-IQ3_XXS-00001-of-00002.gguf").write_bytes(b"a" * 10)
    assert P.fichiers_du_modele(tmp_path, "IQ3_XXS") == []
    (d / "Qwen-IQ3_XXS-00002-of-00002.gguf").write_bytes(b"b" * 20)
    (d / "Qwen-Q2_0-00001-of-00001.gguf").write_bytes(b"c")
    f = P.fichiers_du_modele(tmp_path, "IQ3_XXS")
    assert [p.name[-10:-5] for p in f] == ["00002", "00002"] and [p.stat().st_size for p in f] == [10, 20]
    R.stop.clear()
    P.copier_fichiers(f, tmp_path / "cible")
    assert [p.read_bytes() for p in sorted((tmp_path / "cible").iterdir())] == [b"a" * 10, b"b" * 20]
    assert R.tache["fait"] == R.tache["total"] == 30


def test_copie_interrompue_ne_laisse_rien(tmp_path):
    (tmp_path / "x.gguf").write_bytes(b"a" * 10)
    R.stop.set()
    try:
        with pytest.raises(R.Arrete):
            P.copier_fichiers([tmp_path / "x.gguf"], tmp_path / "cible")
    finally:
        R.stop.clear()
    assert list((tmp_path / "cible").iterdir()) == []


def test_premiere_fois_seulement_sans_modele(monkeypatch):
    for installe in (True, False):
        monkeypatch.setattr(R, "catalogue", lambda refaire=False, i=installe: [{"installe": i}])
        assert P.necessaire() is not installe
    monkeypatch.setattr(R, "catalogue", lambda refaire=False: 1 / 0)
    assert P.necessaire() is False


def test_moteur_deja_la_ou_refuse(tmp_path, monkeypatch):
    monkeypatch.setattr(P.config, "BASE", tmp_path)
    appels = []
    monkeypatch.setattr(P, "strata_suivi", lambda *a: appels.append(a))
    with pytest.raises(R.Refus):
        P.installer_moteur()
    assert appels == [("update", "--yes", "--no-control")]
    (tmp_path / "components" / "engine" / "1").mkdir(parents=True)
    (tmp_path / "components" / "engine" / "1" / "strata.exe").touch()
    P.installer_moteur()
    assert len(appels) == 1


def test_accelerateur_facultatif(tmp_path, monkeypatch):
    monkeypatch.setattr(P.config, "BASE", tmp_path)

    def echec(*a):
        raise R.Refus("hors ligne")

    monkeypatch.setattr(P, "strata_suivi", echec)
    P.installer_accelerateur("IQ3_XXS")
    assert not P.accelerateur_present()


def test_petite_ia_proposee_et_reglee(tmp_path, monkeypatch):
    portable = {"nom": "RTX 4050 Laptop GPU", "total": 6141 * 2**20}
    assert niveaux(ram=15.7, carte=portable) == ["ok", "ok", "attention"]
    assert P.modeles_possibles(61.6, 15.9) == [P.COMPLET, P.LEGER, P.RAPIDE, P.SAVANTE, P.PETIT] and P.modeles_possibles(15.7, 6) == [P.RAPIDE, P.SAVANTE]
    monkeypatch.setattr(P.config, "BASE", tmp_path)
    monkeypatch.setattr(R, "FICHIER", tmp_path / "reglages.json")
    r = P.reglages_de_depart(P.PETIT, 0)
    assert (r["famille"], r["modele"], r["brouillon"], r["contexte"], r["experts"]) == ("inkling-2-mini", "SQ-10", "dflash2", "32k", "auto")
    a = R.arguments(r, 1)
    assert "resident-experts=on" not in a and a[a.index("--drafting") + 1] == "dflash2"
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "Inkling-2-Mini-SQ-10.strata").touch()
    assert [p.name for p in P.fichiers_du_modele(tmp_path, P.PETIT)] == ["Inkling-2-Mini-SQ-10.strata"]


def test_repartition_de_la_petite_ia_refaite_a_chaque_demarrage():
    r = dict(R.DEFAUT, famille="inkling-2-mini", modele="SQ-10", contexte="32k", avance="")
    assert R.part_memoire(r, 9.1) == ["--set", "ssd-experts=off", "--set", "vram-experts-gb=off", "--set", "ram-experts-gb=7.20"]
    assert R.part_memoire(dict(r, contexte="16k"), 9.1)[-1] == "ram-experts-gb=7.45"
    # Mémoire presque pleine : le moteur choisit seul, sans jamais recevoir zéro (il lirait alors tout sur le disque).
    assert R.part_memoire(r, 2.5)[-1] == "ram-experts-gb=off"
    # Un choix fait dans les réglages avancés reste prioritaire, et les autres IA ne changent pas.
    assert R.part_memoire(dict(r, avance="ram-experts-gb=5"), 9.1) == ["--set", "ssd-experts=off", "--set", "vram-experts-gb=off"]
    assert R.part_memoire(dict(r, famille="unsloth"), 9.1) == []


VIEUX = dict(CARTE, pilote="566.14")
SANS_MOTEUR = "the engine for Inkling-2-Mini could not be installed The update feed has no engine for Inkling-2-Mini for this computer."


@pytest.mark.parametrize("version, ancien", [("552.44", True), ("576.01", True), ("576.02", False), ("580.65", False), ("617.42", False), (None, False), ("", False)])
def test_pilote_ancien(version, ancien):
    assert pannes.pilote_ancien(version) == ancien


def test_pilote_ancien_arrete_et_explique():
    assert niveaux(carte=dict(CARTE, pilote="617.42")) == ["ok", "ok"]
    c = P.controler(pathlib.Path("D:/Malo-IA"), 61.6, VIEUX, DISQUE, True)
    texte = next(t for n, t in c if n == "bloquant")
    assert "566.14" in texte and "576.02" in texte and "Pourquoi :" in texte and "Que faire :" in texte


@pytest.mark.parametrize(
    "message, carte, attendu",
    [
        (SANS_MOTEUR, VIEUX, "Le pilote de la carte NVIDIA est trop ancien"),
        (SANS_MOTEUR, dict(CARTE, pilote="617.42"), "Il n'existe pas de moteur pour ce PC"),
        ("x needs NVIDIA driver 580.65 or newer, this PC has 566.14.", VIEUX, "Le pilote de la carte NVIDIA est trop ancien"),
        ("The engine for X could not be downloaded: timed out.", CARTE, "Le téléchargement a échoué"),
        ("The engine for X 0.1 was not installed because it did not start correctly (exit 1).", CARTE, "ne démarre pas"),
        ("this file did not pass the security check, so it was not used", CARTE, "abîmé"),
        ("not enough free space", CARTE, "place sur le disque"),
        ("something new", None, "something new"),
        ("", None, "L'installation de l'IA s'est arrêtée"),
    ],
)
def test_chaque_panne_dit_quoi_faire(message, carte, attendu):
    r = pannes.expliquer(message, carte)
    assert attendu in r and "\nPourquoi : " in r and "\nQue faire : " in r


def test_detail_sans_nom_d_utilisateur():
    d = pannes.detail("fichier %s absent" % (pathlib.Path.home() / "x"), VIEUX, 15.7, "SQ-10")
    assert str(pathlib.Path.home()) not in d and "566.14" in d


ANNONCE = "=== Step 4 ===\n  Downloading the engine for Inkling-2-Mini 0.1.83 (446 MB)\n"


def test_avancement_du_moteur(tmp_path):
    f = tmp_path / "a.part"
    f.write_bytes(b"x" * 1000)
    assert R.avancement_moteur("=== Step 1 ===", [f]) is None
    assert R.avancement_moteur(ANNONCE, []) == (R.ETAPE_MOTEUR, 0, 446 * 10**6)
    assert R.avancement_moteur(ANNONCE, [f, tmp_path / "parti.part"]) == (R.ETAPE_MOTEUR, 1000, 446 * 10**6)
    assert R.avancement_moteur(ANNONCE + "  Test-starting the engine for Inkling-2-Mini 0.1.83\n", [f]) == (R.ETAPE_MOTEUR_FIN, 0, 0)
    assert R.avancement_moteur(ANNONCE + "  Engine for Inkling-2-Mini 0.1.83 (cuda) is installed.\n", [f]) is None


def _proposition(monkeypatch, tmp_path, reponse, installe=False, famille="inkling-2-mini", vram=6, ouverte=True):
    ecrits, questions, fenetres = [], [], []
    monkeypatch.setattr(P, "REFUS_RAPIDE", tmp_path / "refus")
    monkeypatch.setattr(P.R, "lire", lambda: {"famille": famille, "modele": "SQ-10"})
    monkeypatch.setattr(P.R, "carte", lambda: {"nom": "carte", "total": vram * 2**30})
    monkeypatch.setattr(P.psutil, "virtual_memory", lambda: type("M", (), {"total": 15.6 * 2**30})())
    monkeypatch.setattr(P.R, "catalogue", lambda *a: [{"famille": "ollama", "modele": P.RAPIDE, "installe": installe, "ram": 4}])
    monkeypatch.setattr(P, "accelerateur_present", lambda: False)
    monkeypatch.setattr(P.R, "ecrire", ecrits.append)
    monkeypatch.setattr(P, "ouvrir", lambda proposees=None: fenetres.append(proposees) or ouverte)
    P.proposer_rapide(lambda t: questions.append(t) or reponse)
    return ecrits, questions, fenetres


def test_ia_rapide_installee_puis_choisie(monkeypatch, tmp_path):
    ecrits, questions, fenetres = _proposition(monkeypatch, tmp_path, P.OUI, installe=True)
    assert len(questions) == 1 and not fenetres
    assert ecrits[0]["famille"] == "ollama" and ecrits[0]["modele"] == P.RAPIDE and ecrits[0]["contexte"] == "8k"


def test_ia_rapide_a_telecharger(monkeypatch, tmp_path):
    ecrits, _, fenetres = _proposition(monkeypatch, tmp_path, P.OUI, ouverte=False)
    assert fenetres == [(P.RAPIDE, P.SAVANTE)] and not ecrits


def test_ia_rapide_refusee_une_fois_pour_toutes(monkeypatch, tmp_path):
    assert len(_proposition(monkeypatch, tmp_path, P.NON)[1]) == 1
    assert _proposition(monkeypatch, tmp_path, P.NON)[1] == []


def test_ia_rapide_sans_reponse_redemandee(monkeypatch, tmp_path):
    assert len(_proposition(monkeypatch, tmp_path, 32000)[1]) == 1
    assert len(_proposition(monkeypatch, tmp_path, 32000)[1]) == 1


def test_ia_rapide_pas_proposee_ailleurs(monkeypatch, tmp_path):
    assert _proposition(monkeypatch, tmp_path, P.OUI, vram=12)[1] == []
    assert _proposition(monkeypatch, tmp_path, P.OUI, famille="ollama")[1] == []
