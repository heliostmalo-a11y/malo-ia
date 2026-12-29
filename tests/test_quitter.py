"""Question posée avant de quitter. Aucun test n'ouvre de fenêtre."""

import pathlib
import sys
import types

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
fenetre = pytest.importorskip("fenetre")


@pytest.fixture
def gardien(monkeypatch):
    poignee = types.SimpleNamespace(Handle=types.SimpleNamespace(ToInt64=lambda: 7))
    g = fenetre.Gardien(types.SimpleNamespace(native=poignee, hide=lambda: None, destroy=lambda: None))
    monkeypatch.setattr(fenetre, "ia_prete", lambda: True)
    monkeypatch.setattr(fenetre.reglages, "lire", lambda: {"garder_prete": 0})
    g.questions = []
    g.reponse = False
    monkeypatch.setattr(fenetre, "confirmer", lambda h: g.questions.append(h) or g.reponse)
    return g


def test_non_garde_la_fenetre_ouverte(gardien):
    assert gardien.fermeture() is False and gardien.questions == [7]
    gardien.reponse = True
    assert gardien.fermeture() is True


def test_fermeture_demandee_par_malo_sans_question(gardien):
    gardien.pour_de_bon = True
    assert gardien.fermeture() is True and not gardien.questions


def test_ia_gardee_prete_sans_question(gardien, monkeypatch):
    monkeypatch.setattr(fenetre.reglages, "lire", lambda: {"garder_prete": 30})
    caches = []
    monkeypatch.setattr(gardien, "cacher", caches.append)
    assert gardien.fermeture() is False and caches == [30] and not gardien.questions


def test_texte_dit_ce_qui_sera_coupe():
    assert "Coder" in fenetre.texte_confirmation(True, True) and "réponse" in fenetre.texte_confirmation(False, True)
    assert "\n" not in fenetre.texte_confirmation(False, False)
    assert fenetre.agent_ouvert() in (True, False)
