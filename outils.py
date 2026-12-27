"""Outils servis par la passerelle : le navigateur piloté, avec une demande d'accord dans la fenêtre avant chaque action.

Le moteur propose tous les outils à chaque question. Les droits se jouent donc ici, au moment de l'appel : rien ne marche sans
question en cours, et une question n'est ouverte que si le bouton Internet est allumé et qu'aucun dossier ne sert.
"""

import json
import threading
import time
import uuid

import config
import navigateur
import recherche_web

C = config.C
CHEMIN = "/mcp-outils"
ENTETE = "X-Malo-Outils"  # une page web ne peut pas l'envoyer sans autorisation : elle ne peut donc pas appeler ces outils
ATTENTE_ACCORD = 300
DELAI_OUTIL = ATTENTE_ACCORD + 120
MAX_TOURS = 12
MAX_REPONSE = 9000
journal = lambda *a: None  # noqa: E731


class Refus(Exception):
    """Message destiné à l'IA."""


# ---------------------------------------------------------------- question en cours et accords


class Question:
    def __init__(self, douteux=False):
        self.douteux, self.finie = douteux, threading.Event()


_tour = threading.Lock()  # une seule question avec le navigateur à la fois
_verrou = threading.Lock()
_question = None
_demande = None


def ouvrir(douteux=False):
    global _question
    if not _tour.acquire(timeout=900):
        raise Refus("Une autre question est en cours.")
    _question = Question(douteux)
    return _question


def fermer(question):
    global _question
    if question is None or question.finie.is_set():
        return
    question.finie.set()
    _question = None
    _tour.release()


def etat():
    d = _demande
    return {"actif": _question is not None, "demande": d["vue"] if d else None}


def repondre_demande(identifiant, accord):
    with _verrou:
        if not _demande or _demande["vue"]["id"] != identifiant or _demande["evenement"].is_set():
            return False
        _demande["accord"] = accord is True
        _demande["evenement"].set()
        return True


def demander(question, titre, texte, but="", alertes=()):
    """Montre la demande dans la fenêtre et attend le clic. Refus si l'utilisateur dit non, s'en va ou ne répond pas."""
    global _demande
    d = {
        "vue": {"id": uuid.uuid4().hex, "titre": titre, "texte": texte, "but": but[:300], "alertes": list(alertes)},
        "evenement": threading.Event(),
        "accord": False,
    }
    with _verrou:
        if _demande:
            raise Refus("Une autre demande attend déjà une réponse. Fais les demandes une par une.")
        _demande = d
    try:
        fin = time.monotonic() + ATTENTE_ACCORD
        while not d["evenement"].wait(0.3):
            if question.finie.is_set():
                raise Refus("La question a été arrêtée.")
            if time.monotonic() > fin:
                raise Refus("Pas de réponse de l'utilisateur : rien n'a été fait.")
        if not d["accord"] or question.finie.is_set():
            raise Refus("L'utilisateur a refusé : rien n'a été fait. N'essaie pas autrement. Réponds-lui en une phrase que rien n'a été fait.")
    finally:
        with _verrou:
            _demande = None


# ---------------------------------------------------------------- navigateur

DOUTE = "Cette conversation contient des textes venus d'Internet : relisez bien avant d'accepter."


def _doute(question):
    return [DOUTE] if question.douteux else []


def _navigateur(f):
    def appel(question, **k):
        try:
            texte = f(question, **k)
        except (navigateur.Erreur, recherche_web.Erreur) as e:
            raise Refus(str(e)) from None
        finally:
            question.douteux = True
        return "%s\n\n%s" % (recherche_web.RAPPEL, texte)

    return appel


def ouvrir_site(question, adresse=""):
    adresse = str(adresse).strip()
    recherche_web.verifier(adresse)
    if not navigateur.deja_accepte(adresse):
        demander(question, "Ouvrir ce site dans le navigateur de l'IA ?", adresse, "", _doute(question))
        navigateur.accepter(adresse)
    return navigateur.ouvrir(adresse)


def cliquer_site(question, numero="", but=""):
    e = navigateur.element(numero)
    demander(question, "Cliquer sur cet élément du site ?", "%s\n\nSite : %s" % (e["nom"], e["site"]), str(but), _doute(question) + navigateur.alertes(e))
    return navigateur.cliquer(e)


def ecrire_site(question, numero="", texte=""):
    e = navigateur.element(numero)
    navigateur.refuser_champ_sensible(e)
    texte = str(texte)[: navigateur.MAX_SAISIE]
    demander(question, "Écrire ce texte sur le site ?", "%s\n\nDans : %s\nSite : %s" % (texte, e["nom"], e["site"]), "", _doute(question))
    return navigateur.ecrire(e, texte)


# ---------------------------------------------------------------- liste des outils


def propose():
    return C["internet"]["propose"] and C["navigateur"]["propose"] and navigateur.installe()


def _fiche(description, f, **champs):
    proprietes = {k: {"type": "string", "description": v} for k, v in champs.items()}
    return {"description": description, "f": f, "champs": proprietes, "obligatoires": list(champs)}


def catalogue():
    if not propose():
        return {}
    return {
        "ouvrir_site": _fiche("Ouvre un site dans un navigateur visible et donne son texte et ses éléments numérotés. Seulement si l'utilisateur demande d'aller ou d'agir sur un site ; sinon chercher_web et lire_page.", _navigateur(ouvrir_site), adresse="Adresse complète, https://..."),
        "cliquer_site": _fiche("Clique sur un élément numéroté de la page ouverte par ouvrir_site.", _navigateur(cliquer_site), numero="Numéro de l'élément", but="Ce que fait ce clic, en une phrase simple"),
        "ecrire_site": _fiche("Écrit dans un champ numéroté de la page ouverte par ouvrir_site.", _navigateur(ecrire_site), numero="Numéro du champ", texte="Texte à écrire"),
    }  # fmt: skip


def appeler(nom, arguments):
    """Renvoie (texte, erreur)."""
    o, question = catalogue().get(nom), _question
    if o is None:
        return "Outil inconnu.", True
    if question is None:
        return "Internet est éteint. Dis à l'utilisateur de cliquer sur « Internet : non » en bas de la fenêtre.", True
    arguments = {k: v for k, v in (arguments if isinstance(arguments, dict) else {}).items() if k in o["champs"] and v is not None}
    if any(k not in arguments for k in o["obligatoires"]):
        return "Il manque : %s." % ", ".join(k for k in o["obligatoires"] if k not in arguments), True
    try:
        return o["f"](question, **arguments), False
    except Refus as e:
        return str(e), True
    except Exception as e:  # une page mal formée ne doit pas arrêter la réponse
        journal("outil", nom, type(e).__name__)
        return "L'outil a échoué.", True


def repondre(m):
    """Réponse à un message MCP, ou None pour une notification."""
    if not isinstance(m, dict) or "id" not in m:
        return None
    methode, p = m.get("method"), m.get("params") or {}
    if methode == "initialize":
        r = {"protocolVersion": p.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}}, "serverInfo": {"name": "Navigateur", "version": "1"}}
    elif methode == "tools/list":
        r = {
            "tools": [
                {"name": n, "description": o["description"], "inputSchema": {"type": "object", "properties": o["champs"], "required": o["obligatoires"]}}
                for n, o in catalogue().items()
            ]
        }
    elif methode == "ping":
        r = {}
    elif methode == "tools/call":
        texte, erreur = appeler(p.get("name"), p.get("arguments"))
        r = {"content": [{"type": "text", "text": texte}], "isError": erreur}
    else:
        return {"jsonrpc": "2.0", "id": m["id"], "error": {"code": -32601, "message": "inconnu"}}
    return {"jsonrpc": "2.0", "id": m["id"], "result": r}


def traiter(corps):
    r = repondre(json.loads(corps or b"null"))
    return None if r is None else json.dumps(r, ensure_ascii=False).encode()
