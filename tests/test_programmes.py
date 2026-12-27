import pathlib
import subprocess
import sys
import time

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import programmes  # noqa: E402

FENETRE = "import tkinter as t, sys\nr = t.Tk()\nr.title('Essai Malo')\nif 'tetu' in sys.argv:\n    r.protocol('WM_DELETE_WINDOW', lambda: None)\nr.mainloop()\n"


@pytest.fixture
def ouvrir(tmp_path, monkeypatch):
    monkeypatch.setattr(programmes, "SEUIL", 0)
    monkeypatch.setattr(programmes, "_les_miens", lambda: set())
    P = []

    def f(nom, *options):
        s = tmp_path / nom
        s.write_text(FENETRE, encoding="utf-8")
        p = subprocess.Popen([sys.executable, str(s), *options])
        P.append(p)
        for _ in range(60):
            L = [x for x in programmes.lister({p.pid: 7}) if x["cle"].endswith("|" + nom)]
            if L and L[0]["fenetre"]:
                return p, L[0]
            time.sleep(0.1)
        raise AssertionError("fenêtre d'essai absente")

    yield f
    for p in P:
        p.kill()


def test_fermer_un_programme_sans_toucher_aux_autres(ouvrir):
    a, la = ouvrir("essai_a.py")
    b, lb = ouvrir("essai_b.py")
    assert la["ram"] > 0 and la["vram"] == 7 and la["nom"].endswith(" : essai_a.py")
    assert programmes.fermer(la["cle"]) == {"ferme": True}
    assert a.poll() is not None and b.poll() is None


def test_programme_qui_reste_ouvert_puis_arret_force(ouvrir):
    p, l = ouvrir("essai_c.py", "tetu")
    assert programmes.fermer(l["cle"]) == {"ferme": False} and p.poll() is None
    assert programmes.fermer(l["cle"], True) == {"ferme": True} and p.wait(5) is not None


def test_windows_et_inconnus_refuses():
    assert not [x for x in programmes.groupes() if x.startswith(programmes.WINDOWS)]
    with pytest.raises(programmes.Refus):
        programmes.fermer("c:\\absent.exe", True)


def test_mesure_de_la_carte():
    lignes = ["pid_12_luid_0x0_0x1_phys_0|100", "pid_12_luid_0x0_0x2_phys_0|5", "autre|3", "", "pid_x_|4"]
    assert programmes.carte_par_pid(lignes) == {12: 105}
