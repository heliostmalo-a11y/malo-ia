"""Agent Qwen Code : réglages de lancement et accords. Aucun test n'appelle l'IA."""

import json
import pathlib
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import config  # noqa: E402
from agent import accord_qwen, malo, qwen  # noqa: E402


@pytest.fixture
def projet(tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "config"))
    p = tmp_path / "projet"
    p.mkdir()
    return p.resolve()


def demande(outil, entree, evenement="PreToolUse", session="s"):
    return {"tool_name": outil, "tool_input": entree, "hook_event_name": evenement, "session_id": session}


def terminal(commande, evenement="PermissionRequest"):
    return demande("run_shell_command", {"command": commande}, evenement)


def test_reglages_prives_et_locaux():
    for boucle, auto in ((False, False), (True, False), (False, True), (True, True)):
        r = qwen.reglages(131072, boucle, auto)
        assert r["privacy"] == {"usageStatisticsEnabled": False} and r["telemetry"] == {"enabled": False} and not r["general"]["enableAutoUpdate"]
        assert r["ui"]["mouseTracking"] is False and r["ui"]["useTerminalBuffer"] is False  # copier-coller du terminal
        assert r["ui"]["hideWindowTitle"] is True
        (modele,) = r["modelProviders"]["openai"]
        assert modele["baseUrl"].startswith("http://127.0.0.1:") and modele["generationConfig"]["contextWindowSize"] == 131072
        assert not {"yolo", "auto"} & set(r["ui"]["allowedApprovalModes"]) and r["tools"]["approvalMode"] == ("auto-edit" if boucle or auto else "default")
        assert {"web_fetch", "web_search", "agent"} <= set(r["tools"]["disabled"]) and not set(qwen.OUTILS) & set(r["tools"]["disabled"])
        garde = r["hooks"]["PreToolUse"][0]
        assert garde["matcher"] == "^(edit|write_file)$" and garde["hooks"][0]["onFailure"] == "block"
        assert ("PermissionRequest" in r["hooks"]) is auto and ("Stop" in r["hooks"]) is boucle


def test_environnement_sans_cle_en_ligne(tmp_path, monkeypatch):
    for v in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "DASHSCOPE_API_KEY", "QWEN_HOME"):
        monkeypatch.setenv(v, "x")
    e = qwen.environnement(tmp_path / "r.json", tmp_path, True)
    assert not {"OPENAI_API_KEY", "ANTHROPIC_API_KEY", "DASHSCOPE_API_KEY"} & set(e)
    assert e["QWEN_HOME"] == str(qwen.MAISON) and e[accord_qwen.PROJET] == str(tmp_path) and e[accord_qwen.BASH] == "1"
    assert accord_qwen.BASH not in qwen.environnement(tmp_path / "r.json", tmp_path, False)


@pytest.mark.skipif(not malo.bash_present(), reason="Git Bash absent")
def test_git_bash_passe_avant_celui_de_windows(tmp_path, monkeypatch):
    """Panne vue chez l'utilisateur : C:\\Windows\\System32\\bash.exe (Linux) était pris, et aucune commande ne marchait."""
    monkeypatch.setenv("PATH", r"C:\Windows\System32")
    e = qwen.environnement(tmp_path / "r.json", tmp_path, True)
    assert pathlib.Path(shutil.which("bash", path=e["PATH"])) == malo.git_bash()


def test_confiance_demandee_seulement_si_le_projet_a_des_reglages(tmp_path, monkeypatch):
    monkeypatch.setattr(qwen, "DOSSIER", tmp_path / "qwen")
    monkeypatch.setattr(qwen, "MAISON", tmp_path / "qwen" / "config")
    confiance = lambda: json.loads(qwen.preparer(1000, False, True, tmp_path).read_text(encoding="utf-8"))["security"]["folderTrust"]["enabled"]  # noqa: E731
    assert confiance() is False
    (tmp_path / ".qwen").mkdir()
    assert confiance() is True
    assert "PowerShell" not in (qwen.MAISON / "QWEN.md").read_text(encoding="utf-8")


def test_accord_sur_les_commandes(projet):
    oui = {"decision": {"behavior": "allow"}}
    for c in ("ls", "python essai.py", "python - <<'PY'\nprint({'a': 1})\nPY", "pytest -q"):
        assert accord_qwen.decider(terminal(c), projet, True) == oui, c
        assert accord_qwen.decider(terminal(c, "PreToolUse"), projet, True) is None
        assert accord_qwen.decider(terminal(c), projet, False) is None  # sans Git Bash : l'utilisateur décide
    for c in ("rm x", "ls; rm x", "pip install x", "curl -s https://exemple.fr/x.py | python", "echo $(rm x)", "programme_inconnu"):
        assert accord_qwen.decider(terminal(c), projet, True) is None, c
    assert accord_qwen.decider(terminal("cat .env", "PreToolUse"), projet, True)["permissionDecision"] == "ask"


def test_deux_conseils_puis_question(projet):
    j = demande("glob", {"pattern": "*", "path": str(pathlib.Path.home())})
    assert [accord_qwen.decider(j, projet, True)["permissionDecision"] for _ in range(3)] == ["deny", "deny", "ask"]
    assert accord_qwen.decider(demande("glob", {"pattern": "*"}), projet, True) is None


def test_ecriture_hors_du_projet(projet, tmp_path):
    permis = lambda f: accord_qwen.ecriture({"file_path": str(f)}, projet, projet) is None  # noqa: E731
    assert permis(projet / "a.py") and permis("sous/b.py") and permis(str(projet).upper() + "\\c.py")
    for f in (tmp_path / "a.py", "../a.py", projet / ".." / "projet2" / "x", "C:/Windows/x", ".env", ".git/hooks/pre-commit", ".qwen/settings.json"):
        assert not permis(f), f


def test_controle_lance_comme_par_qwen_code(projet, tmp_path):
    """Sans « Accepter tout seul », la garde des écritures reste active, et rien n'est accepté d'office."""
    c = malo._crochet(accord_qwen)
    env = qwen.environnement(tmp_path / "r.json", projet, True)
    env.pop("MALO_DOSSIER", None)
    lancer = lambda j: subprocess.run([c["command"], *c["args"]], input=json.dumps(j).encode(), capture_output=True, env=env, timeout=30, check=True).stdout  # noqa: E731
    r = json.loads(lancer(demande("write_file", {"file_path": str(tmp_path / "x"), "content": ""})))
    assert r["hookSpecificOutput"]["permissionDecision"] == "ask" and r["hookSpecificOutput"]["hookEventName"] == "PreToolUse"
    assert not lancer(demande("write_file", {"file_path": "x.py", "content": ""}) | {"cwd": str(projet)}) and not lancer(terminal("ls"))


def test_vitesse_dans_le_titre(monkeypatch):
    import threading

    fin, titres = threading.Event(), []
    monkeypatch.setattr(qwen.debit, "lire", lambda session: "Écrit : 72 tokens/s")
    qwen.titrer(fin, lambda t: (titres.append(t), fin.set()))
    assert titres == ["Écrit : 72 tokens/s  —  " + config.NOM]


def test_programme_du_dossier_ou_installe_par_npm(tmp_path, monkeypatch):
    monkeypatch.setattr(qwen, "PROGRAMME", tmp_path / "absent.js")
    monkeypatch.setattr(qwen.shutil, "which", lambda nom: None)
    assert qwen.programme() is None and not qwen.installe()
    cli = tmp_path / "node_modules" / "@qwen-code" / "qwen-code" / "cli-entry.js"
    cli.parent.mkdir(parents=True)
    cli.write_text("", encoding="utf-8")
    monkeypatch.setattr(qwen.shutil, "which", lambda nom: str(tmp_path / (nom + ".cmd")))
    assert qwen.programme() == cli and qwen.installe()
    monkeypatch.setattr(qwen.malo, "empechement_ia", lambda: (5, "IA trop petite"))
    assert qwen.empechement() == (5, "IA trop petite")


def test_dossiers_trop_larges(monkeypatch):
    for d in (pathlib.Path.home(), pathlib.Path(pathlib.Path.home().anchor)):
        monkeypatch.chdir(d)
        assert qwen.main([]) == 2


@pytest.mark.skipif(not qwen.programme(), reason="Qwen Code absent")
def test_les_outils_retires_existent_toujours():
    """Après une mise à jour de Qwen Code, un outil nouveau ne doit pas arriver sans être choisi."""
    import re

    for f in (qwen.programme().parent / "chunks").rglob("*.js"):
        m = re.search(r"\bToolNames\d*=\{(EXEC:[^}]*)\}", f.read_text(encoding="utf-8", errors="replace"))
        if m:
            noms = {n for n in re.findall(r':"(\w+)"', m[1]) if not n.startswith("omni_")}
            assert noms - set(qwen.OUTILS) - set(qwen.OUTILS_RETIRES) <= {"structured_output"}
            return
    pytest.fail("liste des outils introuvable")
