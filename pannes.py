"""Traduit un échec de Strata en trois lignes : ce qui ne va pas, pourquoi, que faire."""

import pathlib
import re

# Pilote le plus ancien accepté par un moteur Strata sous Windows (paquet CUDA 12, liste signée du 26/12/2026).
PILOTE_MINIMAL = "576.02"
PAGE_PILOTE = "https://www.nvidia.com/fr-fr/drivers/"
PAGE_AIDE = "https://github.com/heliostmalo-a11y/malo-ia/issues"


def nombres(version):
    return [int(x) for x in re.findall(r"\d+", str(version or ""))]


def pilote_ancien(version, minimum=PILOTE_MINIMAL):
    """Faux si la version est inconnue : on ne bloque pas sans savoir."""
    return bool(nombres(version)) and nombres(version) < nombres(minimum)


def trois(probleme, pourquoi, faire):
    return "%s\nPourquoi : %s\nQue faire : %s" % (probleme, pourquoi, faire)


def pilote(version, minimum=PILOTE_MINIMAL):
    return trois(
        "Le pilote de la carte NVIDIA est trop ancien (version %s)." % version,
        "le moteur de l'IA a besoin de la version %s ou d'une plus récente." % minimum,
        "cliquez sur « Mettre à jour le pilote », installez le dernier pilote pour votre carte, redémarrez le PC, puis rouvrez ce programme.",
    )


def expliquer(texte, carte=None):
    t = str(texte or "")
    b = t.lower()
    version = (carte or {}).get("pilote")
    p = re.search(r"needs NVIDIA driver ([\d.]+\d) or newer, this PC has ([\d.]+\d)", t)
    if p:
        return pilote(p[2], p[1])
    # Strata dit seulement « no engine for this computer », même quand le pilote est seul en cause.
    if "no engine for" in b and "this computer" in b:
        if pilote_ancien(version):
            return pilote(version)
        return trois(
            "Il n'existe pas de moteur pour ce PC.",
            "la carte %s (pilote %s) n'est pas prise en charge par le moteur de cette IA." % ((carte or {}).get("nom", "graphique"), version or "inconnu"),
            "mettez d'abord le pilote NVIDIA à jour, puis réessayez. Si le message revient, cette carte ne convient pas.",
        )
    if "did not start correctly" in b or "could not be started" in b:
        return trois(
            "Le moteur de l'IA est téléchargé, mais il ne démarre pas.",
            "le plus souvent, l'antivirus l'a bloqué ou un fichier est abîmé.",
            "regardez l'historique de votre antivirus, puis réessayez. Si le message revient, cliquez sur « Copier le détail » et envoyez-le.",
        )
    if "security check" in b or "hash" in b or "signature" in b:
        return trois("Un fichier téléchargé est abîmé.", "il ne correspond pas à l'original, il n'a donc pas été utilisé.", "réessayez : il sera téléchargé de nouveau.")
    if "space" in b and ("not enough" in b or "no space" in b or "free" in b):
        return trois("Il n'y a plus assez de place sur le disque.", "l'IA et son moteur ne tiennent pas dans la place libre.", "libérez de la place, puis réessayez. Le téléchargement reprendra.")
    if any(m in b for m in ("could not be downloaded", "timed out", "timeout", "connection", "getaddrinfo", "network", "offline", "http error", "ssl")):
        return trois(
            "Le téléchargement a échoué.",
            "la connexion Internet a été coupée, ou un antivirus, un VPN ou un pare-feu la bloque.",
            "vérifiez la connexion, puis réessayez. Ce qui est déjà téléchargé est gardé.",
        )
    return trois(
        "L'installation de l'IA s'est arrêtée.",
        "cause non reconnue. Message du moteur : « %s »" % (t.strip()[:260] or "aucun"),
        "réessayez une fois. Si le message revient, cliquez sur « Copier le détail » et envoyez-le.",
    )


def detail(texte, carte, ram, modele):
    """Texte à envoyer pour demander de l'aide, sans le nom de l'utilisateur."""
    c = carte or {}
    brut = str(texte or "aucun").replace(str(pathlib.Path.home()), "~")
    return "Malo-IA : échec d'installation\nIA : %s\nCarte : %s, pilote %s, %.0f Go\nMémoire : %.0f Go\nMessage : %s" % (
        modele, c.get("nom", "aucune"), c.get("pilote", "inconnu"), c.get("total", 0) / 2**30, ram, brut,
    )  # fmt: skip
