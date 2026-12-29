"""Outils de l'IA et leur état, pour l'onglet Réglages. Aucune clé ni aucun mot de passe ne sort d'ici : seulement « présente » ou non."""

import json
import os
import pathlib
import shutil
import subprocess
import urllib.request

import config
import navigateur
import recherche_gratuite
import recherche_web
import voix

C = config.C
PRET, LIMITE, A_FAIRE, ETEINT = "pret", "limite", "a_faire", "eteint"
DELAI = 3
MODELE_CLES = """# Clés de Malo-IA. Collez chaque clé après le signe =, puis enregistrez. Ne donnez ce fichier à personne.
# Lecture des pages difficiles et des PDF : https://www.firecrawl.dev/app/api-keys
FIRECRAWL_API_KEY=
"""


def _outil(groupe, nom, etat, resume, detail):
    return {"groupe": groupe, "nom": nom, "etat": etat, "resume": resume, "detail": detail}


def _pluriel(n, mot):
    return "%d %s%s" % (n, mot, "s" if n > 1 else "")


def _dossiers():
    try:
        noms = [p.name for p in pathlib.Path(C["rag"]["racine"]).iterdir() if (p / "meta.json").exists() and not p.name.startswith("_")]
    except OSError:
        return _outil("Vos documents", "Dossiers de documents (RAG)", A_FAIRE, "Inaccessible", "Le disque ou le dossier des documents préparés n'est pas accessible.")
    usage = "%s. Choisissez-en un à la place de « Sans dossier », sous la question." % _pluriel(len(noms), "dossier")
    try:
        with urllib.request.urlopen(C["rag"]["service"] + "/chantiers", timeout=DELAI) as r:
            json.load(r)
    except (OSError, ValueError):
        return _outil("Vos documents", "Dossiers de documents (RAG)", LIMITE, "Limité", usage + " Le service de recherche par le sens ne répond pas : seuls les mots exacts sont cherchés.")
    return _outil("Vos documents", "Dossiers de documents (RAG)", PRET, "Prêt", usage)


def _internet():
    cles = recherche_web.lire_env()
    cle, gratuite = bool(cles.get(recherche_web.CLE)), recherche_gratuite.installe()
    lecture = bool(cles.get(recherche_web.CLE_FIRECRAWL))
    yield _outil(
        "Internet", "Recherche", PRET if cle or gratuite else LIMITE, "Tavily" if cle else "Prêt" if gratuite else "Limité",
        "Tout le web. La clé est présente ; elle se vérifie à la première recherche." if cle
        else "Tout le web, gratuit et sans clé. Les mots cherchés partent chez Yahoo ; s'il ne répond pas, l'IA cherche dans Wikipédia et le dit." if gratuite
        else "Wikipédia seulement. Pour chercher sur tout le web, installez le module ddgs : voir le mode d'emploi.",
    )  # fmt: skip
    yield _outil(
        "Internet", "Lecture des pages", PRET, "Firecrawl" if lecture else "Prêt",
        "Pages difficiles et PDF compris. La clé se vérifie à la première lecture." if lecture
        else "Lecture directe, sans les PDF. Pour les pages difficiles et les PDF, ajoutez FIRECRAWL_API_KEY dans le fichier des clés.",
    )  # fmt: skip
    yield _outil("Internet", "Météo", PRET, "Prêt", "Demandez « quel temps demain à… ». Sans clé.")
    if not navigateur.installe():
        yield _outil("Internet", "Navigateur piloté", ETEINT, "Non installé", "Ouvre un site et clique avec votre accord. Playwright s'installe à part : voir le mode d'emploi.")
    elif not C["navigateur"]["propose"]:
        yield _outil("Internet", "Navigateur piloté", ETEINT, "Éteint", "Pour l'allumer : navigateur, propose: true dans config.json.")
    else:
        yield _outil("Internet", "Navigateur piloté", PRET, "Prêt", "Demandez « va sur le site… ». Votre accord est demandé avant chaque nouveau site, clic et saisie.")


def _pc(images):
    yield _outil("Sur ce PC", "Lecture des images", PRET if images else ETEINT, "Prêt" if images else "Éteint", "Joignez une image avec le trombone." if images else "S'allume dans Réglages courants, si l'IA choisie sait lire les images.")
    if voix.installe():
        yield _outil("Sur ce PC", "Lecture à voix haute", PRET, "Prêt", "Cliquez sur le haut-parleur sous une réponse. La voix est produite sur ce PC, sans Internet.")
    else:
        taille = "%.0f Mo" % (voix.A_TELECHARGER / 1e6)
        o = _outil("Sur ce PC", "Lecture à voix haute", ETEINT, "Non installé", "Une voix française lit les réponses, sur ce PC et sans Internet. À télécharger une seule fois : %s." % taille)
        yield {**o, "action": {"texte": "Installer la voix (%s)" % taille, "adresse": "voix"}}
    agent = shutil.which("malo") and shutil.which("claude")
    yield _outil("Sur ce PC", "Agent « malo »", PRET if agent else ETEINT, "Prêt" if agent else "Non installé", "Crée et modifie les fichiers d'un dossier : bouton « Coder » sous la question, ou malo dans PowerShell depuis ce dossier. Pas avec la petite IA rapide." if agent else "Demande Claude Code et la commande malo : voir le mode d'emploi.")


def lister(images):
    L = []
    if C["rag"]["actif"] and C["rag"]["racine"]:
        L.append(_dossiers())
    if C["internet"]["propose"]:
        L += _internet()
    L += _pc(images)
    return L


def ouvrir_cles():
    """Ouvre le fichier des clés dans le Bloc-notes, après l'avoir créé s'il manque. Un fichier existant n'est pas modifié."""
    f = recherche_web.FICHIER_CLE
    try:
        with f.open("x", encoding="utf-8") as s:
            s.write(MODELE_CLES)
    except FileExistsError:
        pass
    subprocess.Popen([str(pathlib.Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "notepad.exe"), str(f)])
