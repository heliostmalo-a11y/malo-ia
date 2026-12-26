import hashlib
import http.client
import io
import json
import pathlib
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import moteur_ollama as M  # noqa: E402
import premiere_fois as P  # noqa: E402
import reglages as R  # noqa: E402

FIN = {"done": True, "done_reason": "stop", "prompt_eval_count": 12, "eval_count": 3, "eval_duration": 10**8, "prompt_eval_duration": 10**7}


class FauxOllama(BaseHTTPRequestHandler):
    recus, reponses = [], []

    def log_message(s, *a):
        pass

    def do_POST(s):
        corps = json.loads(s.rfile.read(int(s.headers["Content-Length"])))
        s.recus.append(corps)
        r = s.reponses.pop(0)
        code, lignes = (400, [{"error": r}]) if isinstance(r, str) else (200, r)
        s.send_response(code)
        s.end_headers()
        for x in lignes:
            s.wfile.write(json.dumps(x).encode() + b"\n")


@pytest.fixture
def ollama(monkeypatch):
    s = ThreadingHTTPServer(("127.0.0.1", 0), FauxOllama)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    FauxOllama.recus, FauxOllama.reponses = [], []
    monkeypatch.setattr(M, "port", s.server_port)
    monkeypatch.setattr(M, "contexte", 8192)
    monkeypatch.setattr(M, "capacites", ["completion", "vision", "tools"])
    monkeypatch.setattr(M, "totaux", dict.fromkeys(("requests", "prompt_tokens", "output_tokens", "prompt_ms", "decode_ms"), 0))
    monkeypatch.setattr(M, "demandes", [])
    monkeypatch.setattr(M, "direct", {"etat": "idle"})
    yield FauxOllama
    s.shutdown()
    s.server_close()


def texte(suite):
    return "".join(v for g, v in suite if g == "texte")


def dire(*mots):
    return [{"message": {"content": m}} for m in mots] + [dict(FIN, message={"content": ""})]


def question(*contenus):
    return [{"role": ("user", "assistant")[i % 2], "content": c} for i, c in enumerate(contenus)]


def test_messages_traduits_avec_image_et_outil():
    m = M.traduire([
        {"role": "user", "content": [{"type": "text", "text": "Quoi ?"}, {"type": "image_url", "image_url": {"url": "data:image/png;base64,QUJD"}}, {"type": "image_url", "image_url": {"url": "http://ailleurs/x.png"}}]},
        {"role": "assistant", "content": ""},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "a", "function": {"name": "chercher_web", "arguments": '{"requete": "x"}'}}]},
        {"role": "tool", "tool_call_id": "a", "content": "trouvé"},
    ])  # fmt: skip
    assert m[0] == {"role": "user", "content": "Quoi ?", "images": ["QUJD"]} and len(m) == 3
    assert m[1]["tool_calls"][0]["function"]["arguments"] == {"requete": "x"} and m[2]["tool_name"] == "chercher_web"


def test_reponse_simple(ollama):
    ollama.reponses[:] = [dire("Bon", "jour")]
    suite = list(M.repondre({"messages": question("Salut"), "temperature": 0, "max_tokens": 50}))
    assert texte(suite) == "Bonjour" and suite[-1][1]["finish_reason"] == "stop" and suite[-1][1]["usage"]["completion_tokens"] == 3
    envoi = ollama.recus[0]
    assert envoi["options"] == {"num_ctx": 8192, "temperature": 0, "num_predict": 50} and envoi["truncate"] is False
    assert "think" not in envoi and "tools" not in envoi  # l'IA ne sait pas réfléchir ; Internet n'est pas demandé
    assert M.totaux["requests"] == 1 and round(M.demandes[0]["decode_tok_s"]) == 30


def test_debut_retire_quand_la_conversation_est_trop_longue(ollama):
    ollama.reponses[:] = [dire("Oui")]
    s = texte(M.repondre({"messages": question("début " + "a" * 15000, "vu", "b" * 9000, "vu", "Alors ?")}))
    assert s == "Oui" + M.DEBUT_COUPE and [m["content"][:6] for m in ollama.recus[0]["messages"]] == ["bbbbbb", "vu", "Alors "]


def test_moteur_qui_refuse_la_longueur(ollama):
    refus = "request (9017 tokens) exceeds the available context size (8192 tokens), try increasing it"
    ollama.reponses[:] = [refus, dire("Oui")]
    assert texte(M.repondre({"messages": question("a", "b", "c")})) == "Oui" + M.DEBUT_COUPE
    ollama.reponses[:] = [refus]
    with pytest.raises(M.Panne, match="trop long"):
        list(M.repondre({"messages": question("a")}))


def test_reponse_coupee_annoncee(ollama):
    ollama.reponses[:] = [[{"message": {"content": "Il était"}}, dict(FIN, done_reason="length")]]
    suite = list(M.repondre({"messages": question("Raconte")}))
    assert texte(suite).endswith(M.REPONSE_COUPEE) and suite[-1][1]["finish_reason"] == "length"


def test_internet_seulement_si_permis_et_limite(ollama, monkeypatch):
    appel = {"message": {"content": "", "tool_calls": [{"function": {"name": "chercher_web", "arguments": {"requete": "prix"}}}]}}
    monkeypatch.setitem(M.recherche().FONCTIONS, "chercher_web", (lambda q: "résultat " + q, "requete"))
    ollama.reponses[:] = [[appel, FIN], dire("Voilà")]
    suite = list(M.repondre({"messages": question("Prix ?"), "strata_mcp": True}))
    outils = [v for g, v in suite if g == "outil"]
    assert [o["event"] for o in outils] == ["call", "result"] and outils[1]["text"] == "résultat prix" and outils[1]["ok"]
    assert ollama.recus[1]["messages"][-1] == {"role": "tool", "tool_name": "chercher_web", "content": "résultat prix"}
    ollama.recus.clear()
    ollama.reponses[:] = [[appel, FIN]] * M.TOURS_INTERNET + [dire("Fin")]
    assert texte(M.repondre({"messages": question("Prix ?"), "strata_mcp": True})) == "Fin" and "tools" not in ollama.recus[-1]
    assert M.executer("effacer", {}, 10) == ("Outil inconnu.", False)


def test_internet_ne_remplit_pas_la_conversation(ollama, monkeypatch):
    appel = {"message": {"content": "", "tool_calls": [{"function": {"name": "lire_page", "arguments": {"adresse": "x"}}}]}}
    monkeypatch.setitem(M.recherche().FONCTIONS, "lire_page", (lambda a: "p" * 9000, "adresse"))
    ollama.reponses[:] = [[appel, FIN], [appel, FIN], dire("Fin")]
    monkeypatch.setattr(M, "part_carte", 0.8)
    s = texte(M.repondre({"messages": question("Prix ?"), "strata_mcp": True}))
    assert s == "Fin" + M.HORS_CARTE % 80 and "tools" not in ollama.recus[-1]
    assert M.longueur(ollama.recus[-1]["messages"]) <= M.contexte * M.PART_QUESTION


def test_page_complete(ollama, monkeypatch, tmp_path):
    (tmp_path / "bin").mkdir()
    web = tmp_path / "serve" / "web"
    web.mkdir(parents=True)
    (web / "index.html").write_text("<html><head></head></html>", encoding="utf-8")
    (tmp_path / "secret.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(R, "STRATA", str(tmp_path / "bin" / "strata.cmd"))
    monkeypatch.setattr(M, "serveur", type("Vivant", (), {"poll": lambda s: None})())
    monkeypatch.setitem(M.totaux, "since", 1)
    s = M.Serveur(("127.0.0.1", 0), M.Page)
    monkeypatch.setitem(M.config.C, "port_moteur", s.server_port)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def demander(methode, chemin, corps=None, **entetes):
        c = http.client.HTTPConnection("127.0.0.1", s.server_port, timeout=5)
        c.request(methode, chemin, json.dumps(corps) if corps is not None else None, entetes)
        r = c.getresponse()
        return r.status, r.read().decode()

    try:
        assert M.STYLE.decode() in demander("GET", "/")[1]
        assert demander("GET", "/web/../../secret.json")[0] == 404 and demander("GET", "/web/%2e%2e/secret.json")[0] == 404
        assert demander("GET", "/health", Origin="http://ailleurs.fr")[0] == 403 and demander("GET", "/health", Host="ailleurs.fr")[0] == 403
        assert json.loads(demander("GET", "/health")[1])["images"] is True
        m = json.loads(demander("GET", "/metrics")[1])
        assert m["live"]["state"] in ("idle", "unloaded") and m["engine"]["max_context"] == 8192
        ollama.reponses[:] = [dire("Oui")]
        lignes = demander("POST", "/v1/chat/completions", {"messages": question("a"), "stream": True})[1].strip().split("\n\n")
        assert lignes[-1] == "data: [DONE]" and '"finish_reason": "stop"' in lignes[-2] and '"content": "Oui"' in lignes[1]
        ollama.reponses[:] = [dire("Oui")]
        assert json.loads(demander("POST", "/v1/chat/completions", {"messages": question("a")})[1])["choices"][0]["message"]["content"] == "Oui"
        ollama.reponses[:] = ["modèle absent"]
        code, corps = demander("POST", "/v1/chat/completions", {"messages": question("a"), "stream": True})
        assert code == 503 and "modèle absent" in corps and M.direct["etat"] == "idle"
        assert demander("POST", "/v1/messages", {})[0] == 404
    finally:
        s.shutdown()
        s.server_close()


def archive():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("ollama.exe", b"x" * 5000)
        z.writestr("lib/ollama/a.dll", b"y" * 5000)
    return b.getvalue()


@pytest.mark.parametrize("deja, bonne", [(0, True), (40, True), (0, False)])
def test_programme_telecharge_repris_et_controle(tmp_path, monkeypatch, deja, bonne):
    octets = archive()

    class Depot(BaseHTTPRequestHandler):
        def log_message(s, *a):
            pass

        def do_GET(s):
            debut = int(s.headers["Range"].split("=")[1].rstrip("-"))
            s.send_response(206)
            s.end_headers()
            s.wfile.write(octets[debut:])

    s = ThreadingHTTPServer(("127.0.0.1", 0), Depot)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setattr(M, "DOSSIER", tmp_path)
    monkeypatch.setattr(M, "PROGRAMME", tmp_path / "programme")
    monkeypatch.setattr(M, "ARCHIVE", {"adresse": "http://127.0.0.1:%d/" % s.server_port, "octets": len(octets), "sha256": hashlib.sha256(octets).hexdigest() if bonne else "0"})
    (tmp_path / "ollama.zip").write_bytes(octets[:deja])
    R.stop.clear()
    R.tache.update(fait=0)
    try:
        if bonne:
            M.telecharger_programme()
            assert (tmp_path / "programme" / "lib" / "ollama" / "a.dll").is_file()
        else:
            with pytest.raises(R.Refus, match="abîmé"):
                M.telecharger_programme()
            assert not (tmp_path / "programme").exists()
        assert not (tmp_path / "ollama.zip").exists()
    finally:
        s.shutdown()
        s.server_close()


def test_reglages_de_la_petite_ia_rapide(monkeypatch, tmp_path):
    monkeypatch.setattr(R, "FICHIER", tmp_path / "reglages.json")
    fiche = dict(M.fiche(), installe=True)
    monkeypatch.setattr(R, "catalogue", lambda refaire=False: [fiche])
    monkeypatch.setattr(R, "disques", lambda refaire=False: [])
    r = R.valider(P.reglages_de_depart(P.RAPIDE, 0))
    assert (r["famille"], r["contexte"], r["extraits"]) == ("ollama", "8k", 6)
    with pytest.raises(R.Refus):
        R.valider(dict(r, contexte="64k"))
    with pytest.raises(R.Refus, match="6 extraits"):
        R.valider(dict(r, extraits=16))
    assert R.valider(dict(r, extraits=12, contexte="16k"))["extraits"] == 12
    assert R.pieces(fiche) == [] and P.fichiers_du_modele(tmp_path, P.RAPIDE) == []


def test_un_seul_moteur_a_la_fois(monkeypatch):
    from test_malo_ia import malo_ia

    faits = []
    monkeypatch.setattr(malo_ia, "log", lambda *a: None)
    monkeypatch.setattr(malo_ia, "strata", lambda *a, **k: faits.append(a[:2]) or type("R", (), {"returncode": 0})())
    monkeypatch.setattr(M, "arreter", lambda: "ollama actif" in faits)
    monkeypatch.setattr(M, "demarrer", lambda r: faits.append("ollama actif") or type("R", (), {"returncode": 0})())
    malo_ia.arreter_moteur()
    assert malo_ia.demarrer(dict(R.DEFAUT, famille="ollama")).returncode == 0 and malo_ia.arreter_moteur() == 0
    assert faits == [("launch", "--stop"), "ollama actif"]


def test_port_encore_pris_puis_libre(monkeypatch):
    occupant = M.Serveur(("127.0.0.1", 0), M.Page)
    monkeypatch.setitem(M.config.C, "port_moteur", occupant.server_port)
    with pytest.raises(OSError):
        M.ouvrir_page(delai=0)
    threading.Timer(0.3, occupant.server_close).start()
    M.ouvrir_page(delai=5).server_close()
