"""Bouton « Coder » : ouvre l'agent « malo » dans une fenêtre à part, limité au dossier choisi par l'utilisateur.

La page n'envoie qu'un dossier et un nom : jamais une commande ni une option.
"""

import ctypes
import json
import os
import pathlib
import re
import subprocess
import sys
import threading

import config
from agent import malo, qwen

RECENTS = config.ETAT / "projets.json"
MAX_RECENTS = 5
MAX_NOM = 60
DOSSIER_DOCUMENTS = 5  # CSIDL_PERSONAL : suit OneDrive ou un dossier Documents déplacé
NOMS_RESERVES = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.I)
_verrou = threading.Lock()


class Erreur(Exception):
    """Message destiné à l'utilisateur."""


def dossier_propose():
    t = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, DOSSIER_DOCUMENTS, None, 0, t)
    return pathlib.Path(t.value or pathlib.Path.home() / "Documents") / ("Projets " + config.NOM)


def recents():
    try:
        L = json.loads(RECENTS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [d for d in L if isinstance(d, str) and os.path.isdir(d)][:MAX_RECENTS] if isinstance(L, list) else []


def _retenir(dossier):
    L = [dossier, *(d for d in recents() if d.lower() != dossier.lower())][:MAX_RECENTS]
    RECENTS.parent.mkdir(parents=True, exist_ok=True)
    t = RECENTS.with_suffix(".tmp")
    t.write_text(json.dumps(L, ensure_ascii=False), encoding="utf-8")
    os.replace(t, RECENTS)


def agent():
    """Qwen Code s'il est installé, sinon Claude Code."""
    return qwen if qwen.installe() else malo


def etat():
    a = agent()
    refus = a.empechement()
    L = recents()
    return {"programme": "Qwen Code" if a is qwen else "Claude Code", "dossier": str(dossier_propose()), "recents": L, "suites": [d for d in L if a.conversations(d)], "refus": refus[1] if refus else "", "accepter": config.C["coder"]["accepter"]}


def _nom(texte):
    n = str(texte or "").strip()
    if len(n) > MAX_NOM:
        raise Erreur("Nom trop long : %d caractères au plus." % MAX_NOM)
    if n and (re.search(r'[<>:"/\\|?*\x00-\x1f]', n) or n.endswith(".") or NOMS_RESERVES.fullmatch(n)):
        raise Erreur("Ce nom ne peut pas servir de dossier. Utilisez des lettres, des chiffres et des espaces.")
    return n


def _dossier(texte, nom):
    """L'agent peut modifier tout ce que contient ce dossier : ni disque entier, ni dossier personnel, ni Windows."""
    t = str(texte or "").strip().strip('"')
    if not t:
        raise Erreur("Choisissez un dossier.")
    if "\0" in t or t.startswith(("\\\\", "//")) or not pathlib.Path(t).is_absolute():
        raise Erreur("Choisissez un dossier de ce PC.")
    racine = pathlib.Path(t).resolve()
    if not racine.is_dir() and not (nom and racine == dossier_propose().resolve()):
        raise Erreur("Dossier introuvable.")
    p = (racine / nom).resolve()
    maison = pathlib.Path.home().resolve()
    if p == pathlib.Path(p.anchor) or p == maison or p in maison.parents:
        raise Erreur("Dossier trop large. Donnez un nom au projet, ou choisissez un dossier plus précis.")
    interdits = [os.environ.get(v) for v in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "APPDATA", "LOCALAPPDATA")]
    if any(p.is_relative_to(pathlib.Path(d).resolve()) for d in interdits if d) or p.is_relative_to(config.BASE.resolve()):
        raise Erreur("Ce dossier appartient à Windows ou à un programme. Choisissez-en un autre.")
    if p.exists() and not p.is_dir():
        raise Erreur("Un fichier porte déjà ce nom.")
    return p


def lancer(dossier, boucle=False, auto=False, suite=False, script="malo.py"):
    options = [o for o, voulu in ((malo.BOUCLE, boucle), (malo.AUTO, auto), (malo.SUITE, suite)) if voulu]
    python = pathlib.Path(sys.executable).with_name("python.exe")
    subprocess.Popen(
        [str(python), "-X", "utf8", str(config.APP / "agent" / script), malo.FENETRE, *options],
        cwd=dossier,
        creationflags=subprocess.CREATE_NEW_CONSOLE,
    )


def ouvrir(dossier, nom="", boucle=False, auto=False, suite=False):
    """Crée le dossier si un nom est donné, puis y ouvre l'agent. Renvoie son adresse."""
    p = _dossier(dossier, _nom(nom))
    a = agent()
    refus = a.empechement()
    if refus:
        raise Erreur(refus[1])
    with _verrou:
        try:
            p.mkdir(parents=True, exist_ok=True)
            lancer(p, boucle, auto, suite and bool(a.conversations(p)), "qwen.py" if a is qwen else "malo.py")
        except OSError as e:
            raise Erreur("Impossible d'ouvrir ce dossier : %s" % (e.strerror or e)) from None
        _retenir(str(p))
    return str(p)
