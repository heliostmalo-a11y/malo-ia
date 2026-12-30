"""Configuration : valeurs générales, remplacées par le fichier config.json placé à côté du dossier « app »."""

import json
import pathlib

VERSION = "0.7.11"  # affichée dans la fenêtre, et vérifiée par installation/fabriquer.py
APP = pathlib.Path(__file__).resolve().parent
RACINE = APP.parent
FICHIER = RACINE / "config.json"
DEFAUT = {
    "nom": "Malo-IA",
    # Dossier qui contient terminal, components, models et packs. Vide : le dossier parent de « app ».
    "dossier": "",
    # Nom du dossier créé à la racine d'un autre disque quand un modèle y est déplacé.
    "dossier_autres_disques": "Malo-IA-modeles",
    "port_moteur": 8791,
    "port_page": 8792,
    # Service de recherche dans des documents, facultatif.
    "rag": {"actif": False, "service": "http://127.0.0.1:8790", "racine": ""},
    # Affiche le bouton de recherche Internet, éteint à chaque ouverture.
    "internet": {"propose": True},
    # Navigateur piloté par l'IA (Playwright et son Firefox, installés à part), seulement avec Internet allumé.
    "navigateur": {"propose": False},
    # Bouton « Coder » : case « Accepter tout seul » cochée tant que l'utilisateur n'a pas choisi.
    "coder": {"accepter": False},
    # Arrête Ollama pendant l'usage pour libérer la carte graphique, puis le relance.
    # « modele » est l'IA de la petite version rapide ; « modeles », le dossier où elle est rangée (vide : celui de Malo-IA).
    "ollama": {"suspendre": False, "programme": "", "modele": "qwen3-vl:4b-instruct", "modeles": ""},
    # Plage pendant laquelle la carte graphique est promise à un autre programme.
    "nuit": {"actif": False, "debut": "21:45", "fin": "07:00", "rappel": "21:55", "limite": "22:00", "usage": "un autre programme"},
}


def charger(fichier=FICHIER):
    config = json.loads(json.dumps(DEFAUT))
    if fichier.exists():
        for cle, valeur in json.loads(fichier.read_text(encoding="utf-8-sig")).items():
            if cle not in DEFAUT:
                raise ValueError("config.json : réglage inconnu « %s »" % cle)
            if isinstance(DEFAUT[cle], dict):
                inconnus = set(valeur) - set(DEFAUT[cle])
                if inconnus:
                    raise ValueError("config.json : réglage inconnu « %s.%s »" % (cle, sorted(inconnus)[0]))
                config[cle].update(valeur)
            else:
                config[cle] = valeur
    return config


C = charger()
NOM = C["nom"]
BASE = pathlib.Path(C["dossier"]) if C["dossier"] else RACINE
ETAT = BASE / "etat"
MODULES = BASE / "modules"  # composants téléchargés à la demande : la voix
# Évènements Windows échangés avec la fenêtre.
SIGNAL_OUVRIR = "Malo_IA_ouvrir"
SIGNAL_FERMER = "Malo_IA_fermer"
SIGNAL_CACHEE = "Malo_IA_cachee"  # existe tant que la fenêtre est cachée, IA gardée prête


def minutes(heure):
    h, m = heure.split(":")
    return int(h) * 60 + int(m)
