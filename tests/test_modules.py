"""Recherche gratuite et voix. Aucun test ne va sur Internet."""

import json
import pathlib
import subprocess
import sys
import time
import types

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import connexions  # noqa: E402
import config  # noqa: E402
import passerelle  # noqa: E402
import recherche_gratuite  # noqa: E402
import recherche_web  # noqa: E402
import telechargement  # noqa: E402
import voix  # noqa: E402

RU = "https://r.search.yahoo.com/_ylt=x/RU=%s/RK=2/RS=y"


def resultat(href="", title="", body=""):
    return types.SimpleNamespace(href=href, title=title, body=body)


@pytest.fixture
def sans_cle(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    monkeypatch.setattr(recherche_web, "FICHIER_CLE", f)
    monkeypatch.setattr(recherche_gratuite, "installe", lambda: True)
    monkeypatch.setattr(recherche_web, "chercher_wikipedia", lambda q: [{"titre": "W", "adresse": "https://fr.wikipedia.org/wiki/W", "extrait": "w"}])
    return f


# ---------------------------------------------------------------- recherche


def test_recherche_gratuite_sans_publicite_ni_doublon(monkeypatch):
    bruts = [resultat("https://www.bing.com/aclick?ld=1", "Pub"), resultat("/go/v1/x", "Cassé"), resultat(RU % "x", "Non décodé"), resultat("https://a.fr/1", "A", "a"), resultat("https://a.fr/1", "A")]
    monkeypatch.setattr(recherche_gratuite, "_moteur", lambda: types.SimpleNamespace(search=lambda q, region: bruts))
    assert recherche_gratuite.chercher("câble") == [{"titre": "A", "adresse": "https://a.fr/1", "extrait": "a"}]


@pytest.mark.parametrize("search", [lambda q, region: None, lambda q, region: 1 / 0])
def test_recherche_gratuite_refusee(monkeypatch, search):
    monkeypatch.setattr(recherche_gratuite, "_moteur", lambda: types.SimpleNamespace(search=search))
    with pytest.raises(recherche_gratuite.Indisponible):
        recherche_gratuite.chercher("câble")


@pytest.mark.skipif(not recherche_gratuite.installe(), reason="ddgs absent")
def test_les_deux_mises_en_page_de_yahoo():
    def bloc(n, extrait=True):
        return (
            '<div class="grp grp-talgo ag-%d"><div class="compTitle p-r"><h3 class="title"><a href="%s"><span class="d-ib p-abs">Site › page</span>Câble <b>R2V</b> C15-<b>100</b></a></h3></div></div>'
            % (n, RU % ("https%%3a%%2f%%2fa.fr%%2f%d" % n)) + ('<div class="compText"><p>Extrait %d</p></div>' % n if extrait else "")
        )

    m = recherche_gratuite._moteur()
    L = m.post_extract_results(m.extract_results("<html><body>%s%s%s</body></html>" % (bloc(1), bloc(2, False), bloc(3))))
    assert [(x.href, x.title, x.body) for x in L] == [("https://a.fr/1", "Câble R2V C15-100", "Extrait 1"), ("https://a.fr/2", "Câble R2V C15-100", ""), ("https://a.fr/3", "Câble R2V C15-100", "Extrait 3")]
    ancienne = '<div class="x relsrch"><div class="compTitle"><h3><a href="%s">T</a></h3></div><div class="compText">E</div></div>' % (RU % "https%3a%2f%2fb.fr")
    assert [x.href for x in m.post_extract_results(m.extract_results("<html><body>%s</body></html>" % ancienne))] == ["https://b.fr"]


def test_ordre_tavily_puis_gratuite_puis_wikipedia(sans_cle, monkeypatch):
    monkeypatch.setattr(recherche_gratuite, "chercher", lambda q: [{"titre": "G", "adresse": "https://g.fr/%d" % i, "extrait": "g"} for i in range(9)])
    t = recherche_web.chercher_web("prix cuivre")
    assert "par Yahoo" in t and t.count("https://g.fr/") == recherche_web.MAX_RESULTATS and "https://g.fr/0" in recherche_web.trouvees and recherche_web.RAPPEL in t
    sans_cle.write_text("TAVILY_API_KEY=cle-t\n", encoding="utf-8")
    monkeypatch.setattr(recherche_web, "chercher_tavily", lambda q, cle: [{"titre": "T", "adresse": "https://t.fr", "extrait": cle[:3]}])
    assert "par Tavily" in recherche_web.chercher_web("prix cuivre")

    def refuse(*a):
        raise recherche_web.Erreur("refus", 401)

    monkeypatch.setattr(recherche_web, "chercher_tavily", refuse)
    assert "par Yahoo" in recherche_web.chercher_web("prix cuivre")


@pytest.mark.parametrize("vide", [True, False])
def test_repli_sur_wikipedia_annonce(sans_cle, monkeypatch, vide):
    def gratuite(q):
        if vide:
            return []
        raise recherche_gratuite.Indisponible("x")

    monkeypatch.setattr(recherche_gratuite, "chercher", gratuite)
    t = recherche_web.chercher_web("prix cuivre")
    assert "Wikipédia seulement" in t and "n'a rien donné" in t and "https://fr.wikipedia.org/wiki/W" in t


# ---------------------------------------------------------------- voix


@pytest.mark.parametrize(
    "ecrit,dit",
    [
        ("Total : 1 257,60 € HT.", "Total : mille deux cent cinquante-sept euros soixante hors taxes."),
        ("500,00 € par jour", "cinq cents euros par jour"),
        ("123 456,00 € TTC", "cent vingt-trois mille quatre cent cinquante-six euros toutes taxes comprises"),
        ("Câble R2V 3G2,5 mm²", "Câble R deux V trois G deux virgule cinq millimètres carrés"),
        ("le 01/12/2026 à 9h30", "le premier décembre deux mille vingt-six à neuf heures trente"),
        ("de 8h à 17h", "de huit heures à dix-sept heures"),
        ("12,05 % et -3 °C", "douze virgule zéro cinq pour cent et moins trois degrés"),
        ("**Gras** `code` https://a.fr/x [1]", "Gras code [un]"),
        ("71 prises 16 A, 230 V", "soixante et onze prises seize ampères, deux cent trente volts"),
        ("01 00 20 30 40", "zéro un zéro zéro vingt trente quarante"),
        ("NF C 15-100", "NF C quinze-cent"),
    ],
)
def test_texte_a_dire(ecrit, dit):
    assert voix.preparer(ecrit) == dit


@pytest.mark.parametrize("n,mots", [(0, "zéro"), (17, "dix-sept"), (21, "vingt et un"), (80, "quatre-vingts"), (81, "quatre-vingt-un"), (95, "quatre-vingt-quinze"), (200, "deux cents"), (1000, "mille"), (2001, "deux mille un"), (1_000_000, "un million"), (3_200_000, "trois millions deux cent mille")])
def test_nombres_en_lettres(n, mots):
    assert voix.en_lettres(n) == mots


@pytest.mark.skipif(not voix.installe(), reason="voix absente")
def test_voix_reelle():
    b = voix.dire("Bonjour, ceci est un essai.")
    assert b[:4] == b"RIFF" and b[8:12] == b"WAVE" and len(b) > 30_000
    with pytest.raises(voix.Erreur, match="Rien"):
        voix.dire("``` code ```")


def test_voix_seulement_depuis_la_fenetre(monkeypatch):
    import http.client
    import threading

    s = passerelle.Serveur(("127.0.0.1", 0), passerelle.H)
    port = s.server_address[1]
    monkeypatch.setattr(passerelle, "PORT", port)
    monkeypatch.setattr(voix, "dire", lambda t: b"RIFF" + t.encode())
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def poster(corps=json.dumps({"texte": "oui"}), **entetes):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request("POST", "/voix", corps, {"Content-Type": "application/json", **entetes})
        r = c.getresponse()
        return r.status, r.read()

    try:
        assert poster(Origin="http://127.0.0.1:%d" % port) == (200, b"RIFFoui")
        assert poster()[0] == 403 and poster(Origin="https://exemple.fr")[0] == 403
        for corps in ("pas du json", "[]", "{}", '{"texte": 3}'):
            assert poster(corps, Origin="http://127.0.0.1:%d" % port)[0] == 400
    finally:
        s.shutdown()
        s.server_close()


def test_bouton_absent_sans_voix(monkeypatch):
    page = b'<html><head><title>Strata</title></head><nav class="st-tabs"></nav><main></main></body></html>'
    monkeypatch.setattr(voix, "installe", lambda: False)
    assert b"voix.js" not in passerelle.habiller(page)
    monkeypatch.setattr(voix, "installe", lambda: True)
    assert b"voix.js" in passerelle.habiller(page)


def test_etat_des_modules(monkeypatch, tmp_path):
    monkeypatch.setattr(recherche_web, "FICHIER_CLE", tmp_path / ".env")
    for present, etats in ((True, ("pret", "pret")), (False, ("limite", "eteint"))):
        monkeypatch.setattr(recherche_gratuite, "installe", lambda p=present: p)
        monkeypatch.setattr(voix, "installe", lambda p=present: p)
        L = {o["nom"]: o for o in [*connexions._internet(), *connexions._pc(False)]}
        assert (L["Recherche"]["etat"], L["Lecture à voix haute"]["etat"]) == etats


# ---------------------------------------------------------------- installation de la voix


@pytest.fixture
def depot(tmp_path, monkeypatch):
    """Serveur local qui sert de petits fichiers à la place de la voix, avec reprise, et coupe une fois la première réponse."""
    import hashlib
    import http.server
    import io
    import threading
    import zipfile

    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("dossier/pocket-tts.exe", b"programme")
        z.writestr("dossier/LICENSE", b"MIT")
    contenus = {"model.safetensors": b"m" * 300_000, "estelle.safetensors": b"e" * 100, "tokenizer.json": b"{}", "programme.zip": b.getvalue()}
    demandes, coupes = [], ["model.safetensors"]

    class Page(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            nom = self.path[1:]
            debut = int(self.headers["Range"][6:].rstrip("-"))
            demandes.append((nom, debut))
            octets = contenus[nom][debut:]
            self.send_response(206)
            self.send_header("Content-Length", str(len(octets)))
            self.end_headers()
            if nom in coupes:
                coupes.remove(nom)
                octets = octets[:100_000]
            self.wfile.write(octets)

    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def source(nom):
        return {"adresse": "http://127.0.0.1:%d/%s" % (s.server_address[1], nom), "octets": len(contenus[nom]), "sha256": hashlib.sha256(contenus[nom]).hexdigest()}

    d = tmp_path / "voix"
    monkeypatch.setattr(voix, "DOSSIER", d)
    monkeypatch.setattr(voix, "PROGRAMME", d / "pocket-tts.exe")
    monkeypatch.setattr(voix, "REGLAGE", d / "francais.yaml")
    monkeypatch.setattr(voix, "SOURCES", {n: source(n) for n in voix.FICHIERS})
    monkeypatch.setattr(voix, "ARCHIVE", source("programme.zip"))
    monkeypatch.setattr(telechargement, "ATTENTE", 0.01)
    monkeypatch.setattr(passerelle.R, "journal", lambda *a: None)
    monkeypatch.setitem(passerelle.R.moteur, "etat", "pret")
    passerelle.R.stop.clear()
    passerelle.R.tache.clear()
    passerelle.R.tache.update(etat="libre", fait=0)
    yield types.SimpleNamespace(dossier=d, demandes=demandes, contenus=contenus)
    passerelle.R.tache.clear()
    passerelle.R.tache.update(etat="libre")
    s.shutdown()
    s.server_close()


def attendre_tache():
    for _ in range(300):
        if passerelle.R.tache["etat"] != "cours":
            return dict(passerelle.R.tache)
        time.sleep(0.02)
    raise AssertionError("tâche sans fin")


def test_installation_de_la_voix_reprend_apres_une_coupure(depot):
    assert passerelle.R.api("POST", "/reglages/voix", b"{}")[0] == 200
    t = attendre_tache()
    assert t["etat"] == "fini" and t["recharger"] and voix.installe()
    assert [d for n, d in depot.demandes if n == "model.safetensors"] == [0, 100_000]
    assert sorted(f.name for f in depot.dossier.iterdir()) == ["LICENSE", "estelle.safetensors", "francais.yaml", "model.safetensors", "pocket-tts.exe", "tokenizer.json"]
    assert (depot.dossier / "model.safetensors").read_bytes() == depot.contenus["model.safetensors"]
    assert passerelle.R.api("POST", "/reglages/voix", b"{}")[0] == 409


def test_voix_abimee_refusee(depot):
    depot.contenus["model.safetensors"] = b"x" * 300_000
    assert passerelle.R.api("POST", "/reglages/voix", b"{}")[0] == 200
    assert attendre_tache()["etat"] == "erreur" and not voix.installe() and not list(depot.dossier.iterdir())


def test_voix_sans_place(depot, monkeypatch):
    monkeypatch.setattr(voix.shutil, "disk_usage", lambda d: types.SimpleNamespace(free=10))
    passerelle.R.api("POST", "/reglages/voix", b"{}")
    assert "Pas assez de place" in attendre_tache()["detail"] and not depot.demandes


def test_adresses_de_la_voix_figees():
    assert "/v4.0.1/" in voix.ARCHIVE["adresse"] and all("/resolve/0fc18535ef60b43603130f82832a2b6dbbe6b04b/" in s["adresse"] for s in voix.SOURCES.values())
    assert set(voix.SOURCES) == set(voix.FICHIERS) and (config.APP / "voix_francais.yaml").is_file()


def test_connecteur_lance_isole_comme_par_le_moteur(tmp_path):
    message = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}).encode() + b"\n" + json.dumps({"id": 2, "method": "tools/call", "params": {"name": "chercher_web", "arguments": {"requete": ""}}}).encode() + b"\n"
    p = subprocess.run([sys.executable, "-I", "-X", "utf8", str(config.APP / "recherche_web.py"), str(tmp_path / ".env")], input=message, capture_output=True, timeout=30)
    r = [json.loads(x) for x in p.stdout.splitlines()]
    assert [o["name"] for o in r[0]["result"]["tools"]] == ["chercher_web", "lire_page", "meteo"] and "vide" in r[1]["result"]["content"][0]["text"]


def test_page_jamais_gardee_en_memoire_par_le_navigateur(monkeypatch):
    """Sinon le bouton « Écouter » manquerait encore après l'installation de la voix."""
    import http.client
    import http.server
    import threading

    class Moteur(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Last-Modified", "Fri, 25 Dec 2026 03:16:00 GMT")
            self.send_header("Cache-Control", "max-age=60")
            self.end_headers()
            self.wfile.write(b"<head></head><body></body>")

    moteur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Moteur)
    page = http.server.ThreadingHTTPServer(("127.0.0.1", 0), passerelle.H)
    for s in (moteur, page):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setattr(passerelle, "MOTEUR", moteur.server_address[1])
    monkeypatch.setattr(passerelle, "PORT", page.server_address[1])
    monkeypatch.setattr(passerelle, "journal", lambda *a: None)
    monkeypatch.setitem(passerelle.R.moteur, "etat", "pret")
    try:
        c = http.client.HTTPConnection("127.0.0.1", page.server_address[1], timeout=10)
        c.request("GET", "/")
        r = c.getresponse()
        assert r.status == 200 and r.headers.get_all("Cache-Control") == ["no-store"] and not r.getheader("Last-Modified")
    finally:
        for s in (moteur, page):
            s.shutdown()
            s.server_close()
