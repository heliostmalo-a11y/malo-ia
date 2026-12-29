"""Boucle de l'agent : elle relance tant qu'il reste des étapes, et s'arrête toujours."""

import json
import os
import pathlib
import subprocess
import sys
import time

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from agent import boucle, malo  # noqa: E402


def lister(projet, *etapes):
    (projet / boucle.LISTE).write_text("# À faire\n\n" + "\n".join("- [%s] %s" % e for e in etapes), encoding="utf-8")


def ecrire(projet, nom, decalage=5):
    f = projet / nom
    f.write_text("x", encoding="utf-8")
    os.utime(f, (time.time() + decalage,) * 2)


def test_relance_jusqu_a_la_derniere_etape_puis_verifie_une_fois(tmp_path):
    e = boucle.demande(tmp_path, "Crée un logiciel")
    lister(tmp_path, ("x", "écrire"), (" ", "essayer"))
    relancer, message = boucle.arret(tmp_path, e)
    assert relancer and "1 étape" in message and "« essayer »" in message
    lister(tmp_path, ("x", "écrire"), ("X", "essayer"))
    relancer, message = boucle.arret(tmp_path, e)
    assert relancer and "Dernière vérification" in message
    assert boucle.arret(tmp_path, e) == (False, "Boucle terminée : 2 étapes cochées.")


def test_la_verification_peut_ajouter_du_travail_mais_pas_sans_fin(tmp_path):
    e = boucle.demande(tmp_path, "Crée un logiciel")
    tours = 0
    for i in range(100):  # un agent qui trouve toujours quelque chose à ajouter
        lister(tmp_path, *[("x", "étape %d" % k) for k in range(i + 1)], *([(" ", "encore")] if i % 2 else []))
        if not boucle.arret(tmp_path, e)[0]:
            break
        tours += 1
    assert 2 < tours <= boucle.MAX_RELANCES


def test_arret_sans_progres_et_au_bout_des_relances(tmp_path):
    lister(tmp_path, (" ", "impossible"))
    e = boucle.demande(tmp_path, "continue")
    R = [boucle.arret(tmp_path, e) for _ in range(boucle.MAX_SANS_PROGRES + 1)]
    assert [r for r, _ in R] == [True] * boucle.MAX_SANS_PROGRES + [False] and "plus de progrès" in R[-1][1]
    e, n = boucle.demande(tmp_path, "continue"), 0
    while boucle.arret(tmp_path, e)[0]:
        n += 1
        lister(tmp_path, (" ", "tour %d" % n))
    assert n == boucle.MAX_RELANCES


def test_question_a_l_utilisateur_met_en_pause(tmp_path):
    e = boucle.demande(tmp_path, "Crée un logiciel")
    lister(tmp_path, (" ", "écrire"), ("?", "Quelle couleur ?"))
    relancer, message = boucle.arret(tmp_path, e)
    assert not relancer and "Quelle couleur ?" in message


@pytest.mark.parametrize("texte", ["explique-moi ce fichier", "à quoi sert dans ce carnet la commande terminer ?", "arrête, on continue demain", "stop"])
def test_liste_en_cours_mais_simple_question_ou_arret(tmp_path, texte):
    lister(tmp_path, (" ", "reste"))
    assert boucle.arret(tmp_path, boucle.demande(tmp_path, texte)) == (False, "")


def test_fichiers_ecrits_sans_liste_rappel_une_seule_fois(tmp_path):
    e = boucle.demande(tmp_path, "Crée un logiciel")
    assert boucle.arret(tmp_path, dict(e)) == (False, "")
    ecrire(tmp_path, "app.py")
    relancer, message = boucle.arret(tmp_path, e)
    assert relancer and boucle.LISTE in message
    assert boucle.arret(tmp_path, e) == (False, "")


def test_programme_appele_comme_par_claude_code(tmp_path):
    projet, etats = tmp_path / "Projet été", tmp_path / "etats"
    projet.mkdir()
    crochet = malo.reglages_lancement(True, False)["hooks"]["Stop"][0]["hooks"][0]

    def appeler(evenement, **plus):
        j = {"session_id": "abc-1", "cwd": str(projet), "hook_event_name": evenement, **plus}
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        p = subprocess.run([crochet["command"], *crochet["args"][:-1], str(etats)], input=json.dumps(j, ensure_ascii=False).encode(), capture_output=True, env=env, timeout=20)
        assert p.returncode == 0, p.stderr
        return json.loads(p.stdout) if p.stdout else None

    assert appeler("Stop") is None  # aucune demande connue
    assert appeler("UserPromptSubmit", prompt="Crée un logiciel d'été") is None
    lister(projet, (" ", "écrire l'été"))
    r = appeler("Stop")
    assert r["decision"] == "block" and "écrire l'été" in r["reason"]
    lister(projet, ("?", "Quel nom ?"))
    assert "Quel nom ?" in appeler("Stop")["systemMessage"]


def test_boucle_seulement_sur_demande_et_suppressions_soumises():
    sans, avec = malo.commande("claude", ["-p", "x"]), malo.commande("claude", ["-p", "x"], en_boucle=True)
    assert "permissions" not in json.loads(sans[sans.index("--settings") + 1]) and sans[sans.index("--permission-mode") + 1] == "manual"
    assert avec[avec.index("--permission-mode") + 1] == "acceptEdits" and avec[-2:] == ["-p", "x"]
    r = json.loads(avec[avec.index("--settings") + 1])
    assert {"Bash(rm *)", "PowerShell(Remove-Item *)"} <= set(r["permissions"]["ask"]) and "allow" not in r["permissions"]
    assert set(r["hooks"]) == {"UserPromptSubmit", "Stop"} and boucle.LISTE in avec[avec.index("--append-system-prompt") + 1]


def test_acceptation_limitee_et_seulement_sur_demande():
    c = malo.commande("claude", ["-p", "x"], auto=True)
    r = json.loads(c[c.index("--settings") + 1])
    assert c[c.index("--permission-mode") + 1] == "acceptEdits" and set(r["hooks"]) == {"PreToolUse"} and boucle.LISTE not in c[c.index("--append-system-prompt") + 1]
    permis, soumis = r["permissions"]["allow"], r["permissions"]["ask"]
    assert {x.split("(")[1] for x in permis} == {"python *)", "py *)", "pytest *)"}  # jamais « tout accepter », et rien qui échappe à la limite du dossier
    assert {"Bash(rm *)", "PowerShell(Remove-Item *)", "Bash(* pip *)", "PowerShell(* pip *)"} <= set(soumis)


def test_options_de_malo_retirees_avant_claude(monkeypatch, tmp_path):
    vus = []
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["malo.py", malo.BOUCLE, malo.AUTO, "-p", "x"])
    monkeypatch.setattr(malo, "empechement", lambda: None)
    monkeypatch.setattr(malo, "pret", lambda: True)
    monkeypatch.setattr(malo, "preparer", lambda: None)
    monkeypatch.setattr(malo, "modele_charge", lambda: "essai")
    monkeypatch.setattr(malo.shutil, "which", lambda n: "claude")
    monkeypatch.setattr(malo.subprocess, "run", lambda c, **k: vus.append(c) or type("R", (), {"returncode": 0}))
    assert malo.main() == 0 and malo.BOUCLE not in vus[0] and malo.AUTO not in vus[0] and vus[0][-2:] == ["-p", "x"]
    r = json.loads(vus[0][vus[0].index("--settings") + 1])
    assert "hooks" in r and "allow" in r["permissions"]
