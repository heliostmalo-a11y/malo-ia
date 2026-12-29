"""« Accepter tout seul » dit oui aux commandes sans risque du projet, et se tait au moindre doute."""

import json
import os
import pathlib
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from agent import accord, malo  # noqa: E402

CORPS = "\nx = {\"a\": 'b $HOME `c`'}\nprint(x)\nPY"


@pytest.mark.parametrize("commande", [
    "python - <<'PY'" + CORPS, "cd \"{p}\" && python - <<'PY' 2>&1 | tail -12" + CORPS, "cd {p}/src && py -X utf8 - <<\"PY\" | head -n 5" + CORPS + "\n",
    "python -c \"print({'a': 1})\"", "cd \"{p}\" && python -c 'print({\"a\": \"$x\"})' 2>&1", "python -c \"\nfor a in {'b'}:\n    print('\\n')\n\"",
    "cd \"{p}\" && ls -a && echo \"--- recherche ---\" && find . -iname \"*lisez*\" -o -iname \"*.md\" | head -20", "cd \"{p}\" && ls && grep -n \"a\\|Pas de\" LISEZMOI.md",
    "cat src/a.py 2>/dev/null; wc -l *.py", "cd src && cat ../a.py", "mkdir -p a/b && touch a/b/c.txt", "python - <<'PY' 2>&1 | tail -5" + CORPS + "\nls -la", "pytest -q 2>&1 | tail -4",
    "curl -sS --max-time 25 \"https://api.exemple.fr/search?q=a&page=1\" | python -c \"import sys\"", "curl -s https://exemple.fr -o /dev/null -w \"%{http_code}\\n\"",
])
def test_acceptes(tmp_path, commande):
    assert accord.accepter(commande.replace("{p}", tmp_path.as_posix()), tmp_path)
    if tmp_path.drive and "{p}" in commande:
        assert accord.accepter(commande.replace("{p}", "/" + tmp_path.as_posix().replace(":", "", 1)), tmp_path)


@pytest.mark.parametrize("commande", [
    "python - <<PY" + CORPS, "python - <<'PY'" + CORPS + "\nrm -rf x", "python - <<'PY'\nprint(1)\nPY\nrm x\nPY", "python - <<'PY' > ../x" + CORPS,
    "python - <<'PY' | sh" + CORPS, "python - <<'PY'; rm x" + CORPS, "cd .. && python - <<'PY'" + CORPS, "cd \"C:/Windows\" && python - <<'PY'" + CORPS,
    "python -c \"print('$(rm x)')\"", "python -c \"print('`rm x`')\"", "python -c \"1\" && rm x", "python -c \"1\"; rm x", "python -c '1' > ../x", "python -c \"1\"\nrm x",
    "python -c \"a\\\"\" ; rm x \"\"", "MALO_DOSSIER=C:/ python - <<'PY'" + CORPS, "python -I - <<'PY'" + CORPS, "python -E -c \"1\"", "python \"-I\" x.py", "python -m pip install x", "python -m venv x", "ls && pip install x",
    "ls ..", "cat ../x", "cat C:/Windows/win.ini", "ls /c/Windows", "ls ~", "ls \"..\"/x", "cd src && cat ../../x", "cd / && ls", "cd - && ls", "cat $HOME/x", "grep -f../x a", "cat a > b", "echo a >> b", "ls & rm x",
    "find . -delete", "find . -name x -exec rm {} +", "find . -fprint x", "sort -o a b", "sort -uoa b", "cat .env", "cat ./.e*nv .*", "grep x sous/.env.local", "ls (a)", "a=1 ls", "for f in a; do rm x; done", "ls && rm x", "ls\nrm x", "ls ;; rm x",
    "python - <<'PY' \"a\nPY\" | rm x" + CORPS, "ls <<'PY'" + CORPS, "python x.py <<'PY'" + CORPS, "ls\r\nrm x", "git push", "sed -i s/a/b/ x", "mv a b", "cp a b",
    "curl -d @a https://exemple.fr", "curl -T a https://exemple.fr", "curl https://exemple.fr -o x", "curl -O https://exemple.fr/x", "curl http://127.0.0.1:8792/", "curl https://127.0.0.1/", "curl https://u:p@exemple.fr", "curl -w @a https://exemple.fr", "curl -K a https://exemple.fr", "curl file:///c:/x", "node - <<'PY'" + CORPS, "rm x", "",
])
def test_refuses(tmp_path, commande):
    assert not accord.accepter(commande, tmp_path)


def test_secret_du_projet_protege(tmp_path):
    (tmp_path / "sous").mkdir()
    (tmp_path / "sous" / ".env").write_text("CLE=1")
    assert not accord.accepter("grep -r CLE .", tmp_path) and not accord.accepter("cat sous/*", tmp_path)
    assert accord.accepter("cd sous && ls -a", tmp_path)


def test_reponse_seulement_avec_la_limite(tmp_path):
    def appeler(outil="Bash", **env):
        e = {k: v for k, v in os.environ.items() if k != "MALO_DOSSIER"}
        entree = json.dumps({"tool_name": outil, "tool_input": {"command": "python -c \"print({'é'})\""}}).encode()
        r = subprocess.run([sys.executable, "-E", "-X", "utf8", accord.__file__], input=entree, env={**e, **env}, capture_output=True, timeout=20)
        assert r.returncode == 0, r.stderr
        return r.stdout

    assert json.loads(appeler(MALO_DOSSIER=str(tmp_path)))["hookSpecificOutput"]["permissionDecision"] == "allow"
    assert not appeler() and not appeler("PowerShell", MALO_DOSSIER=str(tmp_path))


def test_branche_seulement_avec_l_acceptation():
    assert "hooks" not in malo.reglages_lancement(False, False)
    assert set(malo.reglages_lancement(False, True)["hooks"]) == {"PreToolUse"}
    assert set(malo.reglages_lancement(True, True)["hooks"]) == {"PreToolUse", "UserPromptSubmit", "Stop"}
    assert set(malo.reglages_lancement(True, False)["hooks"]) == {"UserPromptSubmit", "Stop"}
