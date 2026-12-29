"""Programmes Python collés dans la commande : acceptés seulement sous des formes que Bash ne peut pas détourner."""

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
])
def test_acceptes(tmp_path, commande):
    assert accord.accepter(commande.replace("{p}", tmp_path.as_posix()), tmp_path)
    if tmp_path.drive:
        assert accord.accepter(commande.replace("{p}", "/" + tmp_path.as_posix().replace(":", "", 1)), tmp_path)


@pytest.mark.parametrize("commande", [
    "python - <<PY" + CORPS, "python - <<'PY'" + CORPS + "\nrm -rf x", "python - <<'PY'\nprint(1)\nPY\nrm x\nPY", "python - <<'PY' > ../x" + CORPS,
    "python - <<'PY' | sh" + CORPS, "python - <<'PY'; rm x" + CORPS, "cd .. && python - <<'PY'" + CORPS, "cd \"C:/Windows\" && python - <<'PY'" + CORPS,
    "python -c \"print('$(rm x)')\"", "python -c \"print('`rm x`')\"", "python -c \"1\" && rm x", "python -c \"1\"; rm x", "python -c '1' > ../x", "python -c \"1\"\nrm x",
    "python -c \"a\\\"\" ; rm x \"\"", "MALO_DOSSIER=C:/ python - <<'PY'" + CORPS, "python -I - <<'PY'" + CORPS, "python -E -c \"1\"", "node - <<'PY'" + CORPS, "rm x", "",
])
def test_refuses(tmp_path, commande):
    assert not accord.accepter(commande, tmp_path)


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
