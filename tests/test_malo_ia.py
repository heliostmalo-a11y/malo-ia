import datetime
import importlib.util
import json
import pathlib
import sys

import pytest

APP = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
import config  # noqa: E402
import passerelle  # noqa: E402
import reglages  # noqa: E402
from importlib.machinery import SourceFileLoader  # noqa: E402

_chargeur = SourceFileLoader("malo_ia", str(APP / "malo_ia.pyw"))
malo_ia = importlib.util.module_from_spec(importlib.util.spec_from_loader("malo_ia", _chargeur))
_chargeur.exec_module(malo_ia)

PAGE = (
    b'<html><head><title>Strata</title><link rel="icon" href="web/favicon.svg"></head><body><header>'
    b'<a class="st-header__brand" href="https://github.com/Niko1221/Strata">\n<svg></svg><span>strata</span></a>'
    b'<nav class="st-tabs"><button>Chat</button></nav></header><main><div class="about"><div class="about-head"><h1>About</h1>'
    b"<label>x</label>\n</div></div></main></body></html>"
)


def test_exemple_identique_aux_valeurs_de_base():
    assert json.loads((APP / "config.exemple.json").read_text(encoding="utf-8")) == config.DEFAUT


def test_config_absente_puis_partielle(tmp_path):
    f = tmp_path / "config.json"
    assert config.charger(f) == config.DEFAUT
    f.write_text('{"nom": "Essai", "rag": {"actif": true}}', encoding="utf-8")
    c = config.charger(f)
    assert c["nom"] == "Essai" and c["rag"]["actif"] and c["rag"]["service"] == config.DEFAUT["rag"]["service"]


@pytest.mark.parametrize("texte", ['{"inconnu": 1}', '{"rag": {"inconnu": 1}}', "{"])
def test_config_invalide_refusee(tmp_path, texte):
    f = tmp_path / "config.json"
    f.write_text(texte, encoding="utf-8")
    with pytest.raises(ValueError):
        config.charger(f)


def test_page_a_notre_nom_avec_credit():
    b = passerelle.habiller(PAGE).decode()
    assert "<title>%s</title>" % passerelle.NOM_HTML in b
    assert "<span>strata</span>" not in b and "logo.svg" in b
    assert b.count("Niko1221 and the Strata contributors") == 1
    assert "tab-btn-reglages" in b and "reglages.js" in b


def test_plage_de_nuit(monkeypatch):
    h = lambda t: datetime.datetime.combine(datetime.date(2026, 1, 1), datetime.time.fromisoformat(t))
    monkeypatch.setitem(malo_ia.C, "nuit", dict(config.DEFAUT["nuit"], actif=True))
    assert [malo_ia.nuit(h(t)) for t in ("21:44", "21:45", "23:59", "06:59", "07:00", "12:00")] == [False, True, True, True, False, False]
    assert [malo_ia.rappel_nuit(h(t)) for t in ("21:54", "21:55", "21:59", "22:00")] == [False, True, True, False]
    monkeypatch.setitem(malo_ia.C, "nuit", dict(config.DEFAUT["nuit"]))
    assert not malo_ia.nuit(h("23:00")) and not malo_ia.rappel_nuit(h("21:56"))


def test_dossier_refuse_hors_index(monkeypatch, tmp_path):
    (tmp_path / "affaire").mkdir()
    (tmp_path / "affaire" / "meta.json").write_text("{}")
    monkeypatch.setattr(passerelle, "RACINE", tmp_path)
    monkeypatch.setattr(passerelle, "RAG_ACTIF", True)
    assert passerelle.nom_valide("affaire")
    assert not passerelle.nom_valide("../affaire") and not passerelle.nom_valide("absent") and not passerelle.nom_valide("")
    monkeypatch.setattr(passerelle, "RAG_ACTIF", False)
    assert not passerelle.nom_valide("affaire") and not passerelle.nom_valide(passerelle.OBS)


@pytest.mark.parametrize("ligne", ["host=0.0.0.0", "STRATA_HOME=x", "a b=1", "nom"])
def test_reglage_avance_refuse(ligne):
    with pytest.raises(reglages.Refus):
        reglages.lignes_avance(ligne)
