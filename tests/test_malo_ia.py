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
import recherche_web  # noqa: E402
import reglages  # noqa: E402
from importlib.machinery import SourceFileLoader  # noqa: E402

_chargeur = SourceFileLoader("malo_ia", str(APP / "malo_ia.pyw"))
malo_ia = importlib.util.module_from_spec(importlib.util.spec_from_loader("malo_ia", _chargeur))
_chargeur.exec_module(malo_ia)

PAGE = (
    b'<html><head><title>Strata</title><link rel="icon" href="web/favicon.svg"></head><body><header>'
    b'<a class="st-header__brand" href="https://github.com/Niko1221/Strata">\n<svg></svg><span>strata</span></a>'
    b'<nav class="st-tabs"><button>Chat</button></nav><span class="st-pill" id="pill" data-state="connecting"></span></header><main><div class="about"><div class="about-head"><h1>About</h1>'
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


def test_nom_du_modele_en_haut(monkeypatch):
    monkeypatch.setattr(reglages, "fiche", lambda f, m: {"famille": "x", "titre": "Petite <IA>", "modele": "Q2"})
    b = passerelle.habiller(PAGE).decode()
    assert "Petite &lt;IA&gt; Q2</span>" in b and b.index("ia-modele") < b.index("ia-pic") < b.index('id="pill"')
    assert "Petite &lt;IA&gt; Q2" in passerelle.attente().decode()

    def panne(f, m):
        raise OSError("illisible")

    monkeypatch.setattr(reglages, "fiche", panne)
    assert passerelle.nom_modele() == "" and b"id=\"pill\"" in passerelle.habiller(PAGE)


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


@pytest.mark.parametrize(
    "demande, dossier, historique, permis",
    [
        (True, "", "", True),
        (False, "", "", False),
        (True, "GROS CHANTIER", "", False),
        (True, "", passerelle.MARQUE_DOSSIER + "cctp.pdf p. 3", False),
    ],
)
def test_internet_seulement_si_demande_et_sans_dossier(demande, dossier, historique, permis):
    corps = {"strata_mcp": True, "messages": [{"role": "assistant", "content": historique}, {"role": "user", "content": "bonjour"}]}
    message = passerelle.filtrer_internet(corps, demande, dossier)
    assert ("strata_mcp" in corps) is permis
    assert bool(message) is (demande and not dossier and not permis)


def test_question_posee_sur_un_dossier_reste_hors_internet(monkeypatch):
    monkeypatch.setattr(passerelle, "chercher", lambda *a: [])
    monkeypatch.setattr(passerelle, "questions_dossier", set())
    question = {"role": "user", "content": "Quel est le délai du marché ?"}
    passerelle.enrichir({"messages": [dict(question)]}, "X")
    corps = {"strata_mcp": True, "messages": [question, {"role": "user", "content": "et sur Internet ?"}]}
    assert passerelle.filtrer_internet(corps, True, "") and "strata_mcp" not in corps


@pytest.mark.parametrize(
    "adresse", ["http://127.0.0.1:80/", "http://localhost/", "http://192.168.1.1/", "http://[::1]/", "file:///C:/x", "https://a:b@example.com/", "http://169.254.169.254/"]
)
def test_adresses_locales_refusees(adresse):
    with pytest.raises(recherche_web.Erreur):
        recherche_web.verifier(adresse)


def test_page_non_trouvee_par_la_recherche_refusee():
    r = recherche_web.repondre({"id": 1, "method": "tools/call", "params": {"name": "lire_page", "arguments": {"adresse": "https://example.com/"}}})
    assert r["result"]["isError"]


def test_recherche_avec_cle_et_sans_cle(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    monkeypatch.setattr(recherche_web, "FICHIER_CLE", f)
    vus = []

    def faux(adresse, donnees=None, entetes=None):
        vus.append((adresse, entetes))
        if donnees:
            return {"results": [{"title": "T", "url": "https://example.com/a", "content": "C"}]}
        return {"query": {"pages": {"1": {"index": 1, "title": "W", "fullurl": "https://fr.wikipedia.org/wiki/W", "extract": "E"}}}}

    monkeypatch.setattr(recherche_web, "interroger", faux)
    assert "Wikipédia seulement" in recherche_web.chercher_web("essai")
    f.write_text("TAVILY_API_KEY = cle-essai\n", encoding="utf-8")
    texte = recherche_web.chercher_web("essai")
    assert "https://example.com/a" in texte and "cle-essai" not in texte
    assert vus[1] == (recherche_web.TAVILY, {"Authorization": "Bearer cle-essai", "Content-Type": "application/json"})


def test_texte_de_page_sans_scripts():
    t = recherche_web.Texte()
    t.feed("<nav>menu</nav><h1>Titre</h1><script>x()</script><table><tr><td>Prix</td><td>12 €</td></tr></table>")
    assert t.lire() == "Titre\nPrix | 12 €"


def test_connecteur_ajoute_puis_retire(tmp_path, monkeypatch):
    f = tmp_path / "modele.json"
    f.write_text('{"exe": "x", "mcp_servers": {"autre": {"command": "y"}}}', encoding="utf-8")
    monkeypatch.setattr(reglages, "fiche", lambda *a: {"config": str(f)})
    monkeypatch.setitem(malo_ia.C, "internet", {"propose": True})
    malo_ia.brancher_internet({"famille": "a", "modele": "b"})
    assert set(json.loads(f.read_text(encoding="utf-8"))["mcp_servers"]) == {"autre", "internet"}
    monkeypatch.setattr(malo_ia.outils, "propose", lambda: True)
    malo_ia.brancher_internet({"famille": "a", "modele": "b"})
    assert set(json.loads(f.read_text(encoding="utf-8"))["mcp_servers"]) == {"autre", "internet", "navigateur"}
    monkeypatch.setattr(malo_ia.outils, "propose", lambda: False)
    monkeypatch.setitem(malo_ia.C, "internet", {"propose": False})
    malo_ia.brancher_internet({"famille": "a", "modele": "b"})
    assert set(json.loads(f.read_text(encoding="utf-8"))["mcp_servers"]) == {"autre"}


def test_perplexity_passe_avant_tavily_et_explique_ses_refus(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text("PERPLEXITY_API_KEY=cle-p\nTAVILY_API_KEY=cle-t\n", encoding="utf-8")
    monkeypatch.setattr(recherche_web, "FICHIER_CLE", f)
    vus = []

    def faux(adresse, donnees=None, entetes=None):
        vus.append((adresse, json.loads(donnees), entetes["Authorization"]))
        return {"results": [{"title": "T", "url": "https://example.com/p", "snippet": "S", "date": "2026-12-01"}, {"title": "U", "url": "https://example.com/q", "snippet": None}]}

    monkeypatch.setattr(recherche_web, "interroger", faux)
    texte = recherche_web.chercher_web("prix cuivre")
    assert "par Perplexity" in texte and "[2026-12-01] S" in texte and "cle-p" not in texte and "https://example.com/p" in recherche_web.trouvees
    assert vus[0][0] == recherche_web.PERPLEXITY and vus[0][1]["query"] == "prix cuivre" and vus[0][2] == "Bearer cle-p"

    def refuse(*a, **k):
        raise recherche_web.Erreur("Le site a refusé la demande (code 401).", 401)

    monkeypatch.setattr(recherche_web, "interroger", refuse)
    with pytest.raises(recherche_web.Erreur, match="Perplexity refuse.*clé") as e:
        recherche_web.chercher_web("prix cuivre")
    assert "cle-p" not in str(e.value)
    f.write_text("PERPLEXITY_API_KEY=\nTAVILY_API_KEY=cle-t\n", encoding="utf-8")
    assert "Tavily" in recherche_web.moteur_de_recherche()[0]


def test_version_affichee_partout():
    page = '<head></head><a class="st-header__brand">Strata</a><nav class="st-tabs"></nav><div class="about-head"><label></label></div><main></main><body></body>'
    t = passerelle.habiller(page.encode()).decode()
    assert t.count(passerelle.config.VERSION) == 2 and "ia-version" in t
    assert ("Version " + passerelle.config.VERSION).encode() in passerelle.attente()
