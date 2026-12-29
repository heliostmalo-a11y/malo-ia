"""Compression d'une conversation presque pleine."""

import http.client
import json
import pathlib
import sys
import threading
from http.server import ThreadingHTTPServer

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import passerelle  # noqa: E402
import resume  # noqa: E402

RAPPEL = passerelle.outils.recherche_web.RAPPEL


def lu(demande):
    return demande["messages"][-1]["content"]


def test_conversation_courte_reprise_en_entier():
    d = resume.preparer([("user", "Un devis de 12 prises"), ("assistant", "Voici le devis."), ("tool", "ligne 1"), ("system", "secret")], 65536)
    t = lu(d)
    assert "UTILISATEUR : Un devis de 12 prises" in t and "IA : Voici le devis." in t and "RÉSULTAT D'UN OUTIL : ligne 1" in t
    assert "secret" not in t and resume.COUPE.strip() not in t
    assert d["reasoning_effort"] == "none" and "strata_mcp" not in d


@pytest.mark.parametrize("contexte", [2048, 16384, 65536, 262144])
def test_demande_toujours_plus_petite_que_la_memoire(contexte):
    messages = [("user", "PREMIERE " + "a" * 9000), ("assistant", "b" * 9000)]
    messages += [("user" if i % 2 else "assistant", "message %d " % i + "c" * 7000) for i in range(300)] + [("assistant", "DERNIERE")]
    d = resume.preparer(messages, contexte)
    t = lu(d)
    assert "PREMIERE" in t and "DERNIERE" in t and resume.COUPE.strip() in t
    assert len(t) / resume.CARACTERES_PAR_TOKEN + d["max_tokens"] < contexte * 0.8


def test_fin_d_un_long_message_gardee():
    t = resume.raccourcir("DEBUT" + "x" * 9000 + "FIN", 1000)
    assert t.startswith("DEBUT") and t.endswith("FIN") and len(t) < 1100


@pytest.mark.parametrize("texte, prive, web", [
    ("Bonjour", False, False),
    (passerelle.MARQUE_DOSSIER + "devis.pdf", True, False),
    ("https://exemple.fr\n" + RAPPEL, False, True),
])
def test_le_resume_garde_les_protections(texte, prive, web):
    """Sans ces mentions, Internet se rouvrirait sur une conversation privée une fois compressée."""
    r = passerelle.demande_resume({"contexte": 65536, "messages": [{"role": "user", "content": "Question"}, {"role": "assistant", "content": texte}]})
    suite = {"messages": [{"role": "assistant", "content": "Un résumé.\n\n" + r["mentions"]}, {"role": "user", "content": "Et ensuite ?"}]}
    assert passerelle.conversation_dossier(suite) is prive
    assert (RAPPEL in suite["messages"][0]["content"]) is web


def test_question_privee_sans_source_reste_privee(monkeypatch):
    monkeypatch.setattr(passerelle, "questions_dossier", {passerelle.empreinte("Prix du câble ?")})
    assert passerelle.demande_resume({"contexte": 4096, "messages": [{"role": "user", "content": "Prix du câble ?"}]})["mentions"]


def test_route():
    s = ThreadingHTTPServer(("127.0.0.1", 0), passerelle.H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    port, avant = s.server_port, passerelle.PORT
    passerelle.PORT = port

    def poster(corps, origine=True):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        h = {"Content-Type": "application/json", **({"Origin": "http://127.0.0.1:%d" % port} if origine else {})}
        c.request("POST", "/resume", corps, h)
        r = c.getresponse()
        return r.status, r.read()

    try:
        bon = json.dumps({"contexte": 8192, "messages": [{"role": "user", "content": "Bonjour"}]})
        code, b = poster(bon)
        assert code == 200 and json.loads(b)["demande"]["stream"] is True and json.loads(b)["mentions"] == ""
        assert poster(bon, origine=False)[0] == 403
        for mauvais in ("{", "[]", '{"messages": 3, "contexte": 1}', '{"messages": []}'):
            assert poster(mauvais)[0] == 400
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        c.request("GET", "/resume.js")
        assert c.getresponse().status == 200
    finally:
        passerelle.PORT = avant
        s.shutdown()
        s.server_close()
