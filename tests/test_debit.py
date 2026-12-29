"""Ligne du bas de la fenêtre de l'agent."""

import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from agent import debit, malo  # noqa: E402


def test_vitesse_en_direct_puis_derniere_reponse():
    faites = [{"time": 2, "decode_tok_s": 103.4}, {"time": 1, "decode_tok_s": 70}, {"time": 3, "decode_tok_s": None}]
    assert debit.ligne({"live": {"state": "generating", "tok_s": 91.7}, "requests": faites}, {}) == "Écrit : 92 tokens/s"
    assert debit.ligne({"live": {"state": "idle"}, "requests": faites}, {"context_window": {"used_percentage": 45}}) == "Dernière réponse : 103 tokens/s  ·  Conversation remplie à 45 %"
    assert debit.ligne({"live": {"state": "reading", "prompt_read": 500, "prompt_total": 1000}}, {}) == "Lit la conversation : 50 %"
    assert debit.ligne({"live": {"state": "generating"}}, {"context_window": None}) == "En attente"


def test_ligne_toujours_affichee():
    ligne = malo.reglages_lancement(False, False)["statusLine"]
    assert ligne["type"] == "command" and "\\" not in ligne["command"]
    r = subprocess.run([sys.executable, "-E", "-X", "utf8", debit.__file__], input=b"pas du json", capture_output=True, timeout=20)
    assert r.returncode == 0 and r.stdout
