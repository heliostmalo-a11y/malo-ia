import json
import pathlib
import sys

import pytest

APP = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
import config  # noqa: E402
import depart  # noqa: E402

ARGS = ["launch", "--model", "x"]


@pytest.fixture
def installation(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "BASE", tmp_path)
    monkeypatch.setattr(depart, "STRATA_ETAT", tmp_path / "Strata")
    monkeypatch.setattr(depart, "FICHIER", tmp_path / "depart_direct.json")
    for d in ("terminal/current", "components/engine/1.0", "Strata/launch", "Strata/runtime"):
        (tmp_path / d).mkdir(parents=True)
    modele = tmp_path / "modele.gguf"
    modele.write_bytes(b"abc")
    depart.marquer(ouverture=True)
    conf = tmp_path / "Strata/launch/x-64k.json"
    conf.write_text(json.dumps({"args": ["--native", str(modele)], "engine_ready_s": 900}), encoding="utf-8")
    inst = tmp_path / "strata-x.json"
    inst.write_text("{}", encoding="utf-8")
    return tmp_path, modele, conf, inst


def test_direct_seulement_apres_un_depart_complet(installation):
    _, _, _, inst = installation
    assert depart.profil_direct(ARGS, inst) is None
    assert depart.retenir(ARGS, inst)
    assert depart.profil_direct(ARGS, inst) == "launch-x-64k"
    depart.oublier()
    assert depart.profil_direct(ARGS, inst) is None


def test_tout_changement_redemande_un_depart_complet(installation):
    base, modele, conf, inst = installation
    depart.retenir(ARGS, inst)
    assert depart.profil_direct([*ARGS, "--set", "a=1"], inst) is None
    c = json.loads(conf.read_text(encoding="utf-8"))
    conf.write_text(json.dumps(dict(c, engine_ready_s=12)), encoding="utf-8")
    assert depart.profil_direct(ARGS, inst)  # valeur mesurée par le moteur, sans effet
    conf.write_text(json.dumps(dict(c, port=1)), encoding="utf-8")
    assert depart.profil_direct(ARGS, inst) is None
    conf.write_text(json.dumps(c), encoding="utf-8")
    (base / "components/engine/1.1").mkdir()
    assert depart.profil_direct(ARGS, inst) is None
    (base / "components/engine/1.1").rmdir()
    assert depart.profil_direct(ARGS, inst)
    modele.write_bytes(b"abcd")
    assert depart.profil_direct(ARGS, inst) is None
    modele.unlink()
    assert depart.profil_direct(ARGS, inst) is None


def test_les_habitudes_du_moteur_ne_bloquent_pas_le_depart_direct(installation):
    base, _, conf, inst = installation
    habitudes = base / "experts.bin"
    c = json.loads(conf.read_text(encoding="utf-8"))
    conf.write_text(json.dumps(dict(c, expert_profile_save=str(habitudes))), encoding="utf-8")
    habitudes.write_bytes(b"1")
    depart.retenir(ARGS, inst)
    habitudes.write_bytes(b"22")  # réécrit par le moteur toutes les quelques réponses
    assert depart.profil_direct(ARGS, inst)
    conf.write_text(json.dumps(dict(c, expert_profile_save=str(base / "autre.bin"))), encoding="utf-8")
    assert depart.profil_direct(ARGS, inst) is None


def test_avancement_lu_dans_les_journaux_du_seul_essai_en_cours(installation):
    base, *_ = installation
    j = base / "Strata/launch/x-64k.engine.log"
    j.write_text("FileExpertSource: mapped pinned cache complement ready\n", encoding="utf-8")
    depart.marquer()
    assert depart.avancement()[0] == 5
    with open(j, "a", encoding="utf-8") as f:
        f.write("FileExpertSource: copied cache complement through layer 24/48 (11 GiB, 2 s)\n")
    assert depart.avancement()[0] == 73
    with open(j, "a", encoding="utf-8") as f:
        f.write("FileExpertSource: mapped pinned cache complement ready: resident 22 GiB\n")
    assert depart.avancement()[0] == 90


def test_occupants_de_la_carte(monkeypatch):
    L = [{"nom": "Dictée", "vram": 4 * 10**9}, {"nom": "petit", "vram": 10**8}]
    monkeypatch.setattr(depart.programmes, "lister", lambda: L)
    depart._mesurer_occupants()
    assert depart.occupants() == [{"nom": "Dictée", "taille": 4 * 10**9}]


def test_moteur_sans_avancement_suit_la_derniere_duree(tmp_path, monkeypatch):
    monkeypatch.setattr(depart, "DUREES", tmp_path / "durees.json")
    monkeypatch.setattr(depart, "_marques", {})
    maintenant = [1000.0]
    monkeypatch.setattr(depart.time, "time", lambda: maintenant[0])
    depart.prevoir("petite")
    maintenant[0] += depart.DUREE_INCONNUE / 2
    assert depart.avancement()[0] == 50
    depart.noter_duree("petite")
    depart.prevoir("petite")
    maintenant[0] += depart.DUREE_INCONNUE / 2
    assert depart.avancement()[0] == 95  # jamais 100 avant la fin réelle
    (tmp_path / "durees.json").write_text("[abîmé", encoding="utf-8")
    depart.prevoir("petite")
    assert depart.avancement()[0] == 5
    depart.marquer()
    assert depart._prevue == 0
