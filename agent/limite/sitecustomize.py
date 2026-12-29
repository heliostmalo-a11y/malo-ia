"""Garde les programmes Python lancés par l'agent dans le dossier de travail (« Accepter tout seul »).

Chargé tout seul par Python au démarrage, car malo.py place ce dossier dans PYTHONPATH. Écrire, déplacer ou effacer ailleurs
est refusé. C'est une protection contre une erreur, pas contre un programme conçu pour la contourner.
"""

import os
import re
import sys
import tempfile

ECRITURE = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
# Évènement de Python -> position des chemins modifiés.
CHEMINS = {
    "os.remove": (0,), "os.rmdir": (0,), "os.mkdir": (0,), "os.truncate": (0,), "os.chmod": (0,), "os.utime": (0,),
    "os.rename": (0, 1), "os.link": (1,), "os.symlink": (1,), "_winapi.CreateJunction": (1,), "_winapi.CopyFile2": (1,),
    "shutil.rmtree": (0,), "shutil.move": (0, 1), "shutil.copyfile": (1,), "shutil.unpack_archive": (1,), "sqlite3.connect": (0,),
}
REGISTRE = {"winreg.CreateKey", "winreg.DeleteKey", "winreg.DeleteValue", "winreg.SetValue", "winreg.SaveKey", "winreg.LoadKey"}
PERIPHERIQUES = {"nul", "con", "conin$", "conout$", ":memory:", ""}
INSTALLATEURS = ("pip", "ensurepip", "venv")  # soumis à l'accord de l'utilisateur par malo.py
CONSEIL = " Lance plutôt la commande toi-même : l'utilisateur pourra l'accepter."


def _reel(chemin):
    return os.path.normcase(os.path.realpath(chemin))


def _decouper(ligne):
    return [m.strip('"') for m in re.findall(r'(?:"[^"]*"|[^\s"])+', ligne)]


def _python_limite(mots):
    if os.path.basename(mots[0]).lower().removesuffix(".exe") not in ("python", "pythonw", "py"):
        return False
    options = iter(mots[1:])
    for o in options:
        if not o.startswith("-") or o in ("-", "-c"):
            break
        if o == "-m":
            return next(options, "") not in INSTALLATEURS
        if o in ("-X", "-W"):
            next(options, None)
        elif not o.startswith(("--", "-X", "-W")) and set(o) & set("IES"):
            return False
    return True


def _controle(racines):
    def permis(chemin):
        if chemin is None or isinstance(chemin, int):  # fichier déjà ouvert, donc déjà contrôlé
            return True
        t = os.fsdecode(chemin)
        if t.lower() in PERIPHERIQUES or t.lower().startswith("\\\\.\\"):
            return True
        r = _reel(t)
        return any(r == x or r.startswith(x.rstrip("\\") + "\\") for x in racines)

    def exiger(chemin):
        if not permis(chemin):
            raise PermissionError("Refusé par Malo-IA : %s est hors du dossier de travail %s." % (os.fsdecode(chemin), racines[0]))

    def programme(args, env=None):
        """Un autre programme échapperait à la limite. Python la garde, sauf s'il installe quelque chose ou ignore PYTHONPATH."""
        mots = _decouper(args) if isinstance(args, str) else [os.fsdecode(x) for x in args or ()]
        if not mots or not _python_limite(mots) or (env is not None and "MALO_DOSSIER" not in env):
            raise PermissionError("Refusé par Malo-IA : ce programme ne peut pas lancer « %s »." % " ".join(mots)[:120] + CONSEIL)

    def surveiller(evenement, args):
        if evenement == "open":
            chemin, mode, drapeaux = args
            if (isinstance(mode, str) and set(mode) & set("wax+")) or (isinstance(drapeaux, int) and drapeaux & ECRITURE):
                exiger(chemin)
        elif evenement in CHEMINS:
            for i in CHEMINS[evenement]:
                exiger(args[i])
        elif evenement == "subprocess.Popen":
            programme(args[1], args[3])
        elif evenement == "_winapi.CreateProcess" and args[0]:  # Python n'y donne pas la ligne de commande, seulement le programme
            programme([args[0]])
        elif evenement in ("os.system", "os.startfile", "os.startfile/2"):
            raise PermissionError("Refusé par Malo-IA : ce programme ne peut pas ouvrir « %s »." % str(args[0])[:120] + CONSEIL)
        elif evenement in REGISTRE:
            raise PermissionError("Refusé par Malo-IA : le registre de Windows ne peut pas être modifié.")

    return surveiller


def _installation():
    """L'utilisateur a déjà donné son accord (malo.py) : l'installation doit pouvoir écrire dans Python."""
    a = getattr(sys, "orig_argv", [])  # absent avant Python 3.10 : la limite reste alors active
    if a[1:2] == ["-m"]:
        return a[2:3] != [] and a[2] in INSTALLATEURS
    scripts = _reel(os.path.join(sys.prefix, "Scripts")) + "\\pip"
    return len(a) > 1 and _reel(a[1]).startswith(scripts)  # pip.exe, seulement celui de Python


if os.environ.get("MALO_DOSSIER") and not _installation():
    sys.addaudithook(_controle([_reel(os.environ["MALO_DOSSIER"]), _reel(tempfile.gettempdir())]))
