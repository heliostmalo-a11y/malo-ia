"""« Accepter tout seul » : les programmes Python de l'agent n'écrivent que dans le dossier de travail."""

import os
import pathlib
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from agent import malo  # noqa: E402


@pytest.fixture
def lancer(tmp_path):
    projet, ailleurs, tmp = tmp_path / "projet été", tmp_path / "projet été bis", tmp_path / "tmp"
    for d in (projet, ailleurs, tmp):
        d.mkdir()
    (ailleurs / "garde.txt").write_text("intact")
    e = malo.limiter({**os.environ, "TEMP": str(tmp), "TMP": str(tmp), "PYTHONIOENCODING": "utf-8"}, projet)

    def f(code, *options):
        r = subprocess.run([sys.executable, *options, "-c", code], cwd=projet, env=e, capture_output=True, text=True, encoding="utf-8", timeout=30)
        return r.returncode, r.stdout + r.stderr

    f.projet, f.ailleurs, f.env = projet, ailleurs, e
    return f


def test_dossier_de_travail_libre(lancer):
    code, t = lancer("""
import pathlib, shutil, sqlite3, subprocess, sys, tempfile
p = pathlib.Path('a/b'); p.mkdir(parents=True); (p/'x.txt').write_text('é'); shutil.copy2(p/'x.txt', 'y.txt'); (p/'x.txt').rename('z.txt')
sqlite3.connect('base.db').close(); shutil.rmtree('a'); pathlib.Path('y.txt').unlink()
with tempfile.TemporaryDirectory() as d: (pathlib.Path(d)/'t').write_text('1')
open('NUL', 'w').close(); open(sys.executable, 'rb').close()
from concurrent.futures import ProcessPoolExecutor
if __name__ == '__main__':
    with ProcessPoolExecutor(1) as x: assert x.submit(abs, -2).result() == 2
print(subprocess.run([sys.executable, '-X', 'utf8', '-c', 'print("enfant")', '-S'], capture_output=True, text=True).stdout)
""")
    assert code == 0 and "enfant" in t, t
    assert (lancer.projet / "z.txt").exists()


@pytest.mark.parametrize("action", [
    "open(r'{a}/n.txt', 'w')", "open(r'{a}/garde.txt', 'a')", "os.open(r'{a}/n.txt', os.O_CREAT | os.O_WRONLY)",
    "os.remove(r'{a}/garde.txt')", "os.rename(r'{a}/garde.txt', 'g.txt')", "shutil.move(r'{a}/garde.txt', 'g.txt')",
    "shutil.rmtree(r'{a}')", "shutil.copy2(__import__('sys').executable, r'{a}/n.exe')", "os.mkdir(r'{a}/n')",
    "pathlib.Path('../projet été bis/garde.txt').write_text('x')", "sqlite3.connect(r'{a}/n.db')",
    "shutil.copyfile('../projet été bis/garde.txt', r'{a}/n')", "subprocess.run('python -V', executable=os.environ['COMSPEC'])",
    "subprocess.run('del garde.txt', shell=True, cwd=r'{a}')", "subprocess.run(['cmd', '/c', 'echo'])", "os.system('echo')", "os.startfile('x')",
    "subprocess.run([sys.executable, '-I', '-c', '1'])", "subprocess.run([sys.executable, '-m', 'pip', 'list'])",
    "subprocess.run([sys.executable, '-c', '1'], env={{'SYSTEMROOT': os.environ['SYSTEMROOT']}})",
    "winreg.CreateKey(winreg.HKEY_CURRENT_USER, 'Software\\\\MaloEssai')",
])
def test_ailleurs_refuse(lancer, action):
    code, t = lancer("import os, pathlib, shutil, sqlite3, subprocess, sys, winreg\n" + action.format(a=lancer.ailleurs))
    assert code and "Refusé par Malo-IA" in t, t
    assert [x.name for x in lancer.ailleurs.iterdir()] == ["garde.txt"] and (lancer.ailleurs / "garde.txt").read_text() == "intact"


def test_limite_gardee_par_les_programmes_lances(lancer):
    code, t = lancer("import subprocess, sys; print(subprocess.run([sys.executable, '-c', \"open(r'%s', 'w')\"], capture_output=True).stderr)" % (lancer.ailleurs / "n.txt").as_posix())
    assert not (lancer.ailleurs / "n.txt").exists() and "PermissionError" in t


def test_pip_a_deja_l_accord_de_l_utilisateur(lancer):
    r = subprocess.run([sys.executable, "-m", "pip", "--version"], cwd=lancer.projet, env=lancer.env, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    demandes = malo.reglages_lancement(False, True)["permissions"]["ask"]
    assert {"Bash(* pip *)", "Bash(* -m venv *)", "PowerShell(py* -I*)"} <= set(demandes)


def test_limite_seulement_avec_l_acceptation(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for n, v in (("empechement", None), ("pret", True), ("preparer", None), ("modele_charge", "essai")):
        monkeypatch.setattr(malo, n, lambda v=v: v)
    vus = []
    monkeypatch.setattr(malo.shutil, "which", lambda n: "claude")
    monkeypatch.setattr(malo.subprocess, "run", lambda c, env: vus.append(env) or type("R", (), {"returncode": 0}))
    for options in ([], [malo.AUTO]):
        monkeypatch.setattr(sys, "argv", ["malo.py", *options])
        malo.main()
    assert "MALO_DOSSIER" not in vus[0] and vus[1]["MALO_DOSSIER"] == str(tmp_path) and str(malo.LIMITE) in vus[1]["PYTHONPATH"]


def test_boucle_ignore_la_limite():
    """Le programme de la boucle écrit son état dans le dossier de Malo-IA."""
    crochet = malo.reglages_lancement(True, True)["hooks"]["Stop"][0]["hooks"][0]
    assert crochet["args"][0] == "-E"
