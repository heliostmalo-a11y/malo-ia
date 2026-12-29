import json
import pathlib
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import config  # noqa: E402
import meteo  # noqa: E402
import navigateur  # noqa: E402
import outils  # noqa: E402
import passerelle  # noqa: E402
import recherche_web  # noqa: E402


@pytest.fixture(autouse=True)
def propre(monkeypatch):
    monkeypatch.setitem(outils.C, "internet", {"propose": True})
    monkeypatch.setitem(outils.C, "navigateur", {"propose": False})
    yield
    if outils._question:
        outils.fermer(outils._question)


def _faux_service(villes):
    heures = ["2026-12-27T%02d:00" % h for h in range(24)] + ["2026-12-28T%02d:00" % h for h in range(24)]
    prevision = {
        "current": {"time": "2026-12-27T14:30", "temperature_2m": 12.6, "apparent_temperature": 8.4, "weather_code": 3, "precipitation": 0.0, "wind_speed_10m": 22.2, "wind_gusts_10m": None},
        "hourly": {"time": heures, "temperature_2m": [10.0] * 48, "weather_code": [61] * 48, "precipitation_probability": [40] * 48, "wind_gusts_10m": [30.0] * 48},
        "daily": {
            "time": ["2026-12-27", "2026-12-28"], "weather_code": [3, 1234], "temperature_2m_min": [7.6, 5.0], "temperature_2m_max": [13.0, 9.0], "precipitation_sum": [0.4, 0.0],
            "precipitation_probability_max": [40, 10], "wind_gusts_10m_max": [42.0, 20.0], "sunrise": ["2026-12-27T09:01"] * 2, "sunset": ["2026-12-27T17:16"] * 2,
        },
    }  # fmt: skip
    return lambda adresse: {"results": villes} if adresse.startswith(meteo.VILLES) else prevision


DINARD = {"name": "Dinard", "admin1": "Bretagne", "country": "France", "country_code": "FR", "latitude": 48.6, "longitude": -2.0}


def test_meteo_lisible(monkeypatch):
    monkeypatch.setattr(recherche_web, "interroger", _faux_service([DINARD]))
    t = meteo.meteo("Dinard", 1)
    assert "Dinard, Bretagne, France" in t and "dimanche 27/12, 14:30) : couvert, 13 °C, ressenti 8 °C" in t and "rafales ?" in t
    assert "- dimanche 27/12 15:00 : pluie faible" in t and "27/12 14:00" not in t
    assert "8 à 13 °C, pluie 0,4 mm" in t and t.count("soleil") == 1
    assert "temps inconnu" in meteo.meteo("Dinard", "beaucoup")


def test_meteo_homonymes_et_erreurs(monkeypatch):
    texas = {"name": "Paris", "admin1": "Texas", "country": "États-Unis", "country_code": "US", "latitude": 33.6, "longitude": -95.5}
    monkeypatch.setattr(recherche_web, "interroger", _faux_service([dict(DINARD, name="Paris"), texas]))
    assert "Autres lieux du même nom : Paris, Texas" in meteo.meteo("Paris")
    assert "Météo pour Paris, Texas" in meteo.meteo("Paris, etats unis")
    for demande in ("", "Paris, Japon"):
        with pytest.raises(recherche_web.Erreur):
            meteo.meteo(demande)
    monkeypatch.setattr(recherche_web, "interroger", lambda a: {"results": [DINARD]} if a.startswith(meteo.VILLES) else {"error": True})
    with pytest.raises(recherche_web.Erreur):
        meteo.meteo("Dinard")


def test_firecrawl_puis_lecture_directe_s_il_refuse(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text("FIRECRAWL_API_KEY=cle-f\n", encoding="utf-8")
    monkeypatch.setattr(recherche_web, "FICHIER_CLE", f)
    monkeypatch.setattr(recherche_web, "trouvees", {"https://exemple.fr/a"})
    monkeypatch.setattr(recherche_web, "telecharger", lambda a, *x, **k: "<p>direct</p>")
    vus = []

    def bon(adresse, donnees=None, entetes=None, delai=None):
        vus.append((adresse, json.loads(donnees)["url"], entetes["Authorization"]))
        return {"success": True, "data": {"markdown": "# Titre\n\n![i](https://x/i.png)[lien](https://x/y)", "metadata": {"statusCode": 200}}}

    monkeypatch.setattr(recherche_web, "interroger", bon)
    texte = recherche_web.lire_page("https://exemple.fr/a")
    assert "Firecrawl" in texte and "# Titre\nlien" in texte and "https://x/" not in texte and "cle-f" not in texte
    assert vus == [(recherche_web.FIRECRAWL, "https://exemple.fr/a", "Bearer cle-f")]
    with pytest.raises(recherche_web.Erreur):
        recherche_web.lire_page("https://exemple.fr/b")

    def refus(*a, **k):
        raise recherche_web.Erreur("code 402", 402)

    monkeypatch.setattr(recherche_web, "interroger", refus)
    texte = recherche_web.lire_page("https://exemple.fr/a")
    assert "direct" in texte and "plus de crédit" in texte
    monkeypatch.setattr(recherche_web, "interroger", lambda *a, **k: {"success": True, "data": {"markdown": "introuvable", "metadata": {"statusCode": 404}}})
    assert "direct" in recherche_web.lire_page("https://exemple.fr/a")


def test_connecteur_lance_a_part_connait_la_meteo(tmp_path):
    """Comme le moteur le lance : Python isolé, dans un autre dossier. L'erreur de meteo.py doit revenir en clair."""
    demandes = [{"id": 1, "method": "tools/list"}, {"id": 2, "method": "tools/call", "params": {"name": "meteo", "arguments": {"ville": ""}}}]
    commande = [sys.executable, "-I", "-X", "utf8", recherche_web.__file__, str(tmp_path / ".env")]
    p = subprocess.run(commande, input="\n".join(map(json.dumps, demandes)), capture_output=True, text=True, encoding="utf-8", cwd=tmp_path, timeout=30)
    liste, erreur = (json.loads(x)["result"] for x in p.stdout.splitlines())
    assert {o["name"] for o in liste["tools"]} == {"chercher_web", "lire_page", "meteo"}
    assert erreur["isError"] and "nom de la ville" in erreur["content"][0]["text"]


def fiche_site(nom, genre="bouton", indices="", formulaire=False):
    return {"nom": nom, "genre": genre, "indices": indices, "formulaire": formulaire, "site": "exemple.fr", "rang": 0, "vue": 1}


def test_navigateur_seulement_si_choisi_et_avec_internet(monkeypatch):
    noms = {"ouvrir_site", "cliquer_site", "ecrire_site"}
    monkeypatch.setattr(navigateur, "installe", lambda: True)
    assert not noms & set(outils.catalogue())
    monkeypatch.setitem(outils.C, "navigateur", {"propose": True})
    assert noms <= set(outils.catalogue())
    monkeypatch.setattr(navigateur, "installe", lambda: False)
    assert not noms & set(outils.catalogue())


def test_navigateur_accord_avant_chaque_action(monkeypatch):
    faits, demandes = [], []
    monkeypatch.setitem(outils.C, "navigateur", {"propose": True})
    monkeypatch.setattr(navigateur, "installe", lambda: True)
    monkeypatch.setattr(recherche_web, "verifier", lambda a: None)
    monkeypatch.setattr(navigateur, "_acceptes", set())
    monkeypatch.setattr(navigateur, "_page", {"elements": [fiche_site("Payer"), fiche_site("Nom", "champ"), fiche_site("Code", "champ", "password")], "liste": None, "vue": 1})
    for nom in ("ouvrir", "cliquer", "ecrire"):
        monkeypatch.setattr(navigateur, nom, lambda *a, nom=nom: faits.append(nom) or "page")
    site = {"adresse": "https://exemple.fr"}
    assert outils.appeler("ouvrir_site", site)[1] and not faits  # aucune question ouverte
    question = outils.ouvrir()

    def refuser(q, titre, texte, but="", alertes=()):
        demandes.append((titre, list(alertes)))
        raise outils.Refus("non")

    monkeypatch.setattr(outils, "demander", refuser)
    for nom, k in (("ouvrir_site", {"adresse": "https://exemple.fr"}), ("cliquer_site", {"numero": "1", "but": "b"}), ("ecrire_site", {"numero": "2", "texte": "t"})):
        assert outils.appeler(nom, k)[1]
    assert not faits and len(demandes) == 3 and any("acheter" in a for a in demandes[1][1])
    assert "lui-même" in outils.appeler("ecrire_site", {"numero": "3", "texte": "t"})[0] and len(demandes) == 3
    monkeypatch.setattr(outils, "demander", lambda *a, **k: demandes.append(a))
    for _ in range(2):
        assert not outils.appeler("ouvrir_site", {"adresse": "https://exemple.fr"})[1]
    assert faits == ["ouvrir"] * 2 and len(demandes) == 4  # le même site n'est demandé qu'une fois
    outils.fermer(question)
    assert outils.appeler("ouvrir_site", site)[1] and len(faits) == 2


@pytest.mark.parametrize("cible", ["127.0.0.1:80", "localhost:443", "192.168.1.1:80", "[::1]:443", "10.0.0.5:80", "127.0.0.1:8792"])
def test_filtre_ferme_le_pc_et_la_maison(cible):
    s = navigateur.Serveur(("127.0.0.1", 0), navigateur.Filtre)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        for demande in ("CONNECT %s HTTP/1.1" % cible, "GET http://%s/ HTTP/1.1" % cible):
            with navigateur.socket.create_connection(s.server_address, timeout=5) as c:
                c.sendall((demande + "\r\nHost: x\r\n\r\n").encode())
                assert c.recv(100).startswith(b"HTTP/1.1 403")
    finally:
        s.shutdown()
        s.server_close()


def test_accord_dans_la_fenetre_et_adresses_fermees(monkeypatch):
    monkeypatch.setitem(outils.C, "navigateur", {"propose": True})
    monkeypatch.setattr(navigateur, "installe", lambda: True)
    monkeypatch.setitem(passerelle.R.moteur, "etat", "chargement")
    s = passerelle.ThreadingHTTPServer(("127.0.0.1", 0), passerelle.H)
    monkeypatch.setattr(passerelle, "PORT", s.server_port)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % s.server_port

    def poster(chemin, corps, **entetes):
        r = urllib.request.Request(base + chemin, json.dumps(corps).encode(), {"Content-Type": "application/json", **entetes})
        try:
            with urllib.request.urlopen(r, timeout=5) as f:
                return f.status, json.loads(f.read() or b"null")
        except urllib.error.HTTPError as e:
            return e.code, None

    def demande(q, r):
        try:
            r.append(outils.demander(q, "Titre", "texte"))
        except outils.Refus as e:
            r.append(str(e))

    try:
        m, bon = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, {outils.ENTETE: "1"}
        assert poster(outils.CHEMIN, m)[0] == 403 and poster(outils.CHEMIN, m, Origin=base, **bon)[0] == 403
        assert len(poster(outils.CHEMIN, m, **bon)[1]["result"]["tools"]) == 3
        assert poster("/outils/reponse", {"id": "x", "accord": True})[0] == 403
        for accord in (True, False):
            q, r, d, fin = outils.ouvrir(), [], None, time.time() + 5
            t = threading.Thread(target=demande, args=(q, r))
            t.start()
            while not d and time.time() < fin:
                time.sleep(0.02)
                d = json.loads(urllib.request.urlopen(base + "/outils/demande", timeout=5).read())["demande"]
            assert d["titre"] == "Titre"
            assert poster("/outils/reponse", {"id": d["id"], "accord": accord}, Origin=base) == (200, {"ok": True})
            t.join(5)
            outils.fermer(q)
            assert (r == [None]) if accord else ("refusé" in r[0])
    finally:
        s.shutdown()
        s.server_close()


def test_sans_navigateur_la_question_reste_comme_avant():
    assert passerelle.ouvrir_outils({"strata_mcp": True, "messages": []}) is None and outils._question is None
    assert config.DEFAUT["navigateur"] == {"propose": False}


def test_etat_des_outils_sans_montrer_les_cles(tmp_path, monkeypatch):
    import connexions

    f = tmp_path / ".env"
    monkeypatch.setattr(recherche_web, "FICHIER_CLE", f)
    monkeypatch.setitem(connexions.C, "internet", {"propose": True})
    monkeypatch.setitem(connexions.C, "navigateur", {"propose": False})
    monkeypatch.setitem(connexions.C, "rag", {"actif": True, "service": "http://127.0.0.1:9", "racine": str(tmp_path / "absent")})
    monkeypatch.setattr(connexions.recherche_gratuite, "installe", lambda: False)
    avant = {o["nom"]: o for o in connexions.lister(False)}
    assert avant["Recherche"]["etat"] == "limite" and avant["Lecture des images"]["etat"] == "eteint" and avant["Navigateur piloté"]["etat"] == "eteint"
    assert avant["Dossiers de documents (RAG)"]["resume"] == "Inaccessible"
    (tmp_path / "absent" / "affaire").mkdir(parents=True)
    (tmp_path / "absent" / "affaire" / "meta.json").write_text("{}", encoding="utf-8")
    f.write_text("TAVILY_API_KEY=cle-secrete\nFIRECRAWL_API_KEY=autre-secret\n", encoding="utf-8")
    code, r = passerelle.R.api("GET", "/reglages/outils", None)
    texte, apres = json.dumps(r, ensure_ascii=False), {o["nom"]: o for o in r["outils"]}
    assert code == 200 and "secret" not in texte
    assert apres["Recherche"]["resume"] == "Tavily" and apres["Lecture des pages"]["resume"] == "Firecrawl"
    assert apres["Dossiers de documents (RAG)"]["etat"] == "limite" and "1 dossier." in apres["Dossiers de documents (RAG)"]["detail"]


def test_fichier_des_cles_cree_mais_jamais_ecrase(tmp_path, monkeypatch):
    import connexions

    ouverts, f = [], tmp_path / ".env"
    monkeypatch.setattr(recherche_web, "FICHIER_CLE", f)
    monkeypatch.setattr(connexions.subprocess, "Popen", lambda c: ouverts.append(c))
    assert passerelle.R.api("POST", "/reglages/cles", b"{}") == (200, {"ok": True})
    assert "FIRECRAWL_API_KEY=" in f.read_text(encoding="utf-8") and not any(recherche_web.lire_env().values())
    f.write_text("A=1\n", encoding="utf-8")
    passerelle.R.api("POST", "/reglages/cles", b"{}")
    assert f.read_text(encoding="utf-8") == "A=1\n" and len(ouverts) == 2 and ouverts[0][1] == str(f)
