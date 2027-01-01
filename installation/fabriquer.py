"""Fabrique l'installateur unique : Python, Malo-IA et le terminal Strata. L'IA et le moteur sont téléchargés chez l'utilisateur.

    python installation/fabriquer.py --terminal D:\\Malo-IA\\terminal\\current --travail D:\\fabrication --roues D:\\roues --version 0.2.0

Python est copié depuis l'installation officielle qui exécute ce script (3.13), avec les seuls modules nécessaires.
"""

import argparse
import hashlib
import importlib.metadata
import io
import pathlib
import re
import shutil
import subprocess
import sys
import zipfile

DEPOT = pathlib.Path(__file__).resolve().parent.parent
ISCC = pathlib.Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe")
MODULES = ("pywebview", "psutil", "lxml")
# Recherche gratuite : versions contrôlées, prises dans leurs fichiers d'origine et non dans le Python qui fabrique.
ROUES = {
    "ddgs-9.16.1-py3-none-any.whl": "9ac0b3c19d865a9bfbf7bc7cc8090bd43d1e7adfb083a017bbece360a22e21b6",
    "primp-2.0.3-cp310-abi3-win_amd64.whl": "5559eb070f31bbff3766bf52f26c048d569e33fd2de016024ccc6d79d0c3e508",
}
HORS_PYTHON = {"site-packages", "test", "idlelib", "ensurepip", "turtledemo", "venv", "__pycache__", "lib2to3"}
HORS_DEPOT = {"tests", "installation", "docs", ".gitignore"}
TEXTES = {".py", ".pyw", ".json", ".txt", ".md", ".js", ".css", ".html", ".cmd", ".toml", ".cfg", ".ini", "._pth"}
# Sans fichier ._pth, Python lirait aussi les modules et variables d'un autre Python du PC.
CHEMINS = "Lib\nDLLs\n.\nLib\\site-packages\n..\\app\n"


def sans(*motifs):
    return shutil.ignore_patterns("__pycache__", "*.pyc", "*.pdb", *motifs)


def modules(noms):
    vus, file = {}, list(noms)
    while file:
        n = file.pop()
        cle = n.lower().replace("_", "-")
        if cle in vus:
            continue
        try:
            d = importlib.metadata.distribution(n)
        except importlib.metadata.PackageNotFoundError:
            if n in noms:
                raise
            continue
        vus[cle] = d
        file += [re.split(r"[ ;<>=!~\[(]", r)[0] for r in d.requires or [] if "extra ==" not in r and not re.search(r"darwin|openbsd|linux", r)]
    return vus.values()


def roues(dossier, cible):
    for nom, sha256 in ROUES.items():
        f = next(dossier.rglob(nom), None)
        if not f or hashlib.sha256(f.read_bytes()).hexdigest() != sha256:
            raise SystemExit("Fichier absent ou différent : %s (à prendre sur pypi.org)" % nom)
        with zipfile.ZipFile(f) as z:
            if any(".data/" in n for n in z.namelist()):
                raise SystemExit("Contenu inattendu dans " + nom)
            z.extractall(cible)
    print("Recherche :", ", ".join(ROUES))


def python(cible):
    base = pathlib.Path(sys.base_prefix)
    if sys.version_info[:2] != (3, 13) or "Python Software Foundation" not in signataire(base / "python.exe"):
        raise SystemExit("Il faut lancer ce script avec le Python 3.13 officiel de python.org.")
    cible.mkdir(parents=True)
    for f in ("python.exe", "pythonw.exe", "python3.dll", "python313.dll", "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt"):
        shutil.copy2(base / f, cible / f)
    shutil.copytree(base / "DLLs", cible / "DLLs", ignore=sans("_test*", "_ctypes_test*"))
    shutil.copytree(base / "Lib", cible / "Lib", ignore=lambda d, n: HORS_PYTHON & set(n) if pathlib.Path(d) == base / "Lib" else sans()(d, n))
    shutil.copytree(base / "tcl", cible / "tcl", ignore=sans("*.lib", "*.sh", "nmake", "demos", "tzdata"))
    (cible / "python313._pth").write_text(CHEMINS, encoding="ascii")
    noms = []
    for d in modules(MODULES):
        noms.append("%s %s" % (d.metadata["Name"], d.version))
        for f in d.files:
            if ".." in f.parts or "__pycache__" in f.parts or f.name in ("RECORD", "direct_url.json", "INSTALLER", "REQUESTED"):
                continue
            z = cible / "Lib" / "site-packages" / f
            z.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(d.locate_file(f), z)
    print("Modules :", ", ".join(sorted(noms)))


def signataire(f):
    c = "(Get-AuthenticodeSignature -LiteralPath '%s') | %%{ \"$($_.Status) $($_.SignerCertificate.Subject)\" }" % f
    s = subprocess.run(["powershell", "-NoProfile", "-Command", c], capture_output=True, text=True).stdout
    return s if s.startswith("Valid") else ""


def non_signes(dossier):
    """Fichiers programmes sans signature valable : le Microsoft Store n'en accepte aucun."""
    c = "Get-ChildItem -LiteralPath '%s' -Recurse -File | Where-Object { $_.Extension -in '.exe','.dll','.pyd' -and (Get-AuthenticodeSignature -LiteralPath $_.FullName).Status -ne 'Valid' } | ForEach-Object FullName" % dossier
    return subprocess.run(["powershell", "-NoProfile", "-Command", c], capture_output=True, text=True, check=True).stdout.splitlines()


def verifier(contenu, interdits):
    """Rien de personnel ne doit partir : ni chemins du PC de fabrication, ni données de Malo-IA."""
    for n in ("config.json", ".env", "etat", "fenetre", "models", "packs"):
        if (contenu / n).exists() or (contenu / "app" / n).exists():
            raise SystemExit("Contenu interdit : " + n)
    motifs = [m.encode(e) for m in interdits for e in ("utf-8", "utf-16-le")]
    for f in contenu.rglob("*"):
        if f.is_file() and any(m in f.read_bytes() for m in motifs):
            raise SystemExit("Donnée personnelle dans " + str(f))


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--terminal", type=pathlib.Path, required=True)
    a.add_argument("--travail", type=pathlib.Path, required=True)
    a.add_argument("--roues", type=pathlib.Path, required=True, help="dossier des fichiers .whl de la recherche gratuite")
    a.add_argument("--version", required=True)
    a.add_argument("--interdit", action="append", default=[], help="texte qui ne doit figurer nulle part (nom, chemin…)")
    a.add_argument("--store", action="store_true", help="échoue si un programme, installateur compris, n'est pas signé")
    a.add_argument("--essai", action="store_true", help="autre nom et autre identifiant, pour essayer à côté d'une version installée")
    a = a.parse_args()
    if subprocess.run(["git", "-C", str(DEPOT), "status", "--porcelain"], capture_output=True, text=True).stdout and not a.essai:
        raise SystemExit("Le dépôt contient des changements non enregistrés.")

    if 'VERSION = "%s"' % a.version not in (DEPOT / "config.py").read_text(encoding="utf-8"):
        raise SystemExit("La version demandée n'est pas celle de config.py, affichée dans la fenêtre.")

    contenu = a.travail / "contenu"
    if contenu.exists():
        shutil.rmtree(contenu)
    python(contenu / "python")
    roues(a.roues, contenu / "python" / "Lib" / "site-packages")
    archive = subprocess.run(["git", "-C", str(DEPOT), "archive", "--format=zip", "HEAD"], capture_output=True, check=True).stdout
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        for n in z.namelist():
            if n.split("/")[0] not in HORS_DEPOT:
                z.extract(n, contenu / "app")
    shutil.copytree(a.terminal.resolve(), contenu / "terminal" / "current", ignore=sans())
    (contenu / "commande").mkdir()
    shutil.copy2(DEPOT / "installation" / "malo.cmd", contenu / "commande" / ("malo-essai.cmd" if a.essai else "malo.cmd"))
    entete = "%s %s\n\nCe programme installe Malo-IA, Python et le terminal Strata. L'IA est téléchargée ensuite, avec sa propre licence.\n\nMalo-IA : usage non commercial seulement (licence PolyForm Noncommercial 1.0.0, texte anglais ci-dessous). Strata et les autres composants gardent leur propre licence.\n\n" % ("Malo-IA", a.version)
    # Marque UTF-8 : sans elle, l'installateur lirait les accents de travers.
    (contenu / "LICENCES.txt").write_text(
        entete + (DEPOT / "LICENSE").read_text(encoding="utf-8") + "\n\n" + (DEPOT / "NOTICE.md").read_text(encoding="utf-8")
        + "\n\nPython : licence PSF, dans python\\LICENSE.txt. Les autres modules gardent leur licence dans python\\Lib\\site-packages.\n",
        encoding="utf-8-sig",
    )  # fmt: skip
    verifier(contenu, a.interdit)
    essai = "import tkinter, webview, clr, psutil, sys, config, reglages, lxml.html, ddgs, primp, recherche_gratuite; tkinter.Tcl(); recherche_gratuite._moteur(); assert ddgs.__version__ == '9.16.1'; print(sys.version.split()[0], 'fenêtre et modules prêts')"
    subprocess.run([str(contenu / "python" / "python.exe"), "-B", "-X", "utf8", "-c", essai], check=True, cwd=contenu)

    options = ["/DContenu=%s" % contenu, "/DSortie=%s" % a.travail, "/DVersion=" + a.version]
    if a.essai:
        options += ["/DEssai", "/DNom=Malo-IA-essai", "/DIdent={{7C1D9A52-0F7B-4C35-8E55-ESSAI0000001}"]
    subprocess.run([str(ISCC), "/Qp", *options, str(DEPOT / "installation" / "malo-ia.iss")], check=True)
    exe = a.travail / ("Malo-IA%s-Installation.exe" % ("-essai" if a.essai else ""))
    print(exe, "%.0f Mo" % (exe.stat().st_size / 1e6), "SHA-256", hashlib.sha256(exe.read_bytes()).hexdigest())
    if a.store:
        manquants = non_signes(contenu) + ([] if signataire(exe) else [str(exe)])
        if manquants:
            raise SystemExit("Refusé pour le Store : %d fichiers sans signature, dont %s" % (len(manquants), manquants[-1]))


if __name__ == "__main__":
    main()
