"""Navigateur piloté par l'IA : Playwright et son Firefox, dans une fenêtre visible, sans profil ni mot de passe enregistré.

Firefox et pas Chrome : Chrome interroge sans arrêt les appareils USB et fait redémarrer certains petits écrans.
Tout le trafic passe par un filtre local : une page, une redirection ou un script n'atteint ni ce PC ni le réseau de la maison.
Les accords de l'utilisateur sont demandés par outils.py, avant chaque nouveau site, chaque clic et chaque saisie.
"""

import importlib.util
import ipaddress
import os
import pathlib
import queue
import re
import select
import socket
import socketserver
import threading
import urllib.parse

REPOS = 300  # secondes sans action avant de fermer Firefox et de rendre sa mémoire
DELAI_ACTION = 60
DELAI_PAGE = 25_000
MAX_TEXTE = 4500
MAX_ELEMENTS = 45
MAX_NOM = 70
MAX_SAISIE = 1000
SENSIBLE = re.compile(r"mot de passe|password|passwd|passcode|\bpin\b|card|\bcarte|cvv|cvc|crypto|iban|cc-|sécurité sociale|one-time|otp", re.I)
ENGAGEANT = re.compile(r"pay(?!s\b)|achet|command|buy|order|checkout|valider|confirm|envoy|send|submit|supprim|delete|souscri|abonn|subscribe|accept|sign|inscri|publi|post", re.I)
PREFERENCES = {
    "network.proxy.allow_hijacking_localhost": True,  # même les adresses de ce PC passent par le filtre, qui les refuse
    "media.peerconnection.enabled": False,
    "geo.enabled": False,
    "dom.webnotifications.enabled": False,
}
INVENTAIRE = """max => {
  const nom = e => (e.getAttribute('aria-label') || (e.labels && e.labels[0] && e.labels[0].innerText) || e.placeholder || e.innerText || e.title || e.alt
    || (e.type === 'submit' || e.type === 'button' ? e.value : '') || e.name || '').replace(/\\s+/g, ' ').trim();
  const visible = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 3 && r.height > 3 && s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0.05; };
  const champs = [], boutons = [], liens = [], vus = new Set();
  for (const e of document.querySelectorAll('input:not([type=hidden]),textarea,select,[contenteditable=true],button,[role=button],a[href]')) {
    if (!visible(e) || e.disabled) continue;
    const t = e.tagName, bouton = t === 'BUTTON' || e.getAttribute('role') === 'button' || (t === 'INPUT' && /^(submit|button|image|reset|checkbox|radio)$/.test(e.type));
    const n = nom(e); if (t === 'A' && (!n || vus.has(n))) continue; if (t === 'A') vus.add(n);
    (bouton ? boutons : t === 'A' ? liens : champs).push(e);
  }
  const L = [...champs.slice(0, 15), ...boutons.slice(0, 15), ...liens].slice(0, max);
  return {L, infos: () => L.map(e => ({nom: nom(e), genre: champs.includes(e) ? 'champ' : boutons.includes(e) ? 'bouton' : 'lien',
    indices: [e.type, e.name, e.id, e.autocomplete].filter(x => typeof x === 'string').join(' '), formulaire: !!(e.form && e.type !== 'button')}))};
}"""


class Erreur(Exception):
    """Message destiné à l'IA."""


def installe():
    dossier = pathlib.Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or pathlib.Path.home() / "AppData" / "Local" / "ms-playwright")
    return importlib.util.find_spec("playwright") is not None and any(dossier.glob("firefox-*"))


# ---------------------------------------------------------------- filtre réseau


def adresse_publique(hote, port):
    if port not in (80, 443):
        raise OSError("port refusé")
    ips = [x[4][0] for x in socket.getaddrinfo(hote, port, type=socket.SOCK_STREAM)]
    if not ips or not all(ipaddress.ip_address(i.split("%")[0]).is_global for i in ips):
        raise OSError("adresse privée")
    return ips[0]  # se connecter à l'adresse vérifiée : le nom ne peut pas changer entre-temps


class Filtre(socketserver.StreamRequestHandler):
    timeout = 60

    def handle(self):
        try:
            methode, cible, version = self.rfile.readline(65536).decode("latin-1").split()
            entetes = []
            while (ligne := self.rfile.readline(65536)) not in (b"\r\n", b"\n", b""):
                entetes.append(ligne)
            u = urllib.parse.urlsplit("//" + cible if methode == "CONNECT" else cible)
            port = u.port or 80
            distant = socket.create_connection((adresse_publique(u.hostname, port), port), timeout=15)
        except (OSError, ValueError):
            try:
                self.wfile.write(b"HTTP/1.1 403 Refuse\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            except OSError:
                pass
            return
        with distant:
            try:
                if methode == "CONNECT":
                    self.wfile.write(b"HTTP/1.1 200 OK\r\n\r\n")
                else:
                    chemin = urllib.parse.urlunsplit(("", "", u.path or "/", u.query, ""))
                    garde = [x for x in entetes if not x.lower().startswith((b"proxy-", b"connection:", b"keep-alive:"))]
                    distant.sendall(("%s %s %s\r\n" % (methode, chemin, version)).encode("latin-1") + b"".join(garde) + b"Connection: close\r\n\r\n")
                self.relayer(distant)
            except OSError:
                pass

    def relayer(self, distant):
        client = self.connection
        reste = self.rfile.peek() if select.select([client], [], [], 0)[0] else b""
        if reste:
            distant.sendall(self.rfile.read1(len(reste)))
        while True:
            prets = select.select([client, distant], [], [], 120)[0]
            if not prets:
                return
            for s in prets:
                octets = s.recv(65536)
                if not octets:
                    return
                (distant if s is client else client).sendall(octets)


class Serveur(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def handle_error(self, *a):
        pass


# ---------------------------------------------------------------- Firefox, dans son propre fil


_taches = queue.Queue()
_verrou = threading.Lock()
_fil = None
_acceptes = set()
_page = {"elements": [], "liste": None, "vue": 0}


def _hote(adresse):
    return (urllib.parse.urlsplit(adresse).hostname or "").lower()


def deja_accepte(adresse):
    return _hote(adresse) in _acceptes


def accepter(adresse):
    _acceptes.add(_hote(adresse))


def _boucle():
    global _fil
    from playwright.sync_api import Error, sync_playwright

    filtre = Serveur(("127.0.0.1", 0), Filtre)
    threading.Thread(target=filtre.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            mandataire = {"server": "http://127.0.0.1:%d" % filtre.server_address[1]}
            firefox = p.firefox.launch(headless=False, proxy=mandataire, firefox_user_prefs=PREFERENCES)
            contexte = firefox.new_context(accept_downloads=False, locale="fr-FR", no_viewport=True)
            contexte.set_default_timeout(DELAI_PAGE)
            contexte.new_page()
            repos = 0.0
            while firefox.is_connected() and contexte.pages:
                try:
                    f, reponse = _taches.get(timeout=0.5)
                except queue.Empty:
                    repos += 0.5
                    if repos >= REPOS:
                        break
                    contexte.pages[-1].wait_for_timeout(20)  # laisse Playwright suivre ce que fait l'utilisateur
                    continue
                repos = 0.0
                try:
                    reponse.put((f(contexte), None))
                except Erreur as e:
                    reponse.put((None, str(e)))
                except Error as e:
                    delai = "Timeout" in type(e).__name__
                    reponse.put((None, "Le site met trop de temps à répondre." if delai else "Le site ne s'ouvre pas ou l'action est impossible."))
            firefox.close()
    except Error:
        pass  # fenêtre fermée par l'utilisateur
    finally:
        filtre.shutdown()
        filtre.server_close()
        with _verrou:
            _fil = None
            _acceptes.clear()
            _page.update(elements=[], liste=None)
            while not _taches.empty():
                _taches.get_nowait()[1].put((None, "Le navigateur a été fermé."))


def _faire(f, demarrer=False):
    global _fil
    reponse = queue.Queue()
    with _verrou:
        if _fil is None:
            if not demarrer:
                raise Erreur("Le navigateur est fermé. Ouvre d'abord le site avec ouvrir_site.")
            _fil = threading.Thread(target=_boucle, daemon=True)
            _fil.start()
        _taches.put((f, reponse))
    try:
        resultat, erreur = reponse.get(timeout=DELAI_ACTION)
    except queue.Empty:
        raise Erreur("Le navigateur ne répond pas.") from None
    if erreur:
        raise Erreur(erreur)
    return resultat


def _decrire(contexte):
    page = contexte.pages[-1]
    try:
        page.wait_for_load_state("networkidle", timeout=4000)
    except Exception:  # beaucoup de sites ne se taisent jamais : on lit ce qui est affiché
        pass
    liste = page.evaluate_handle(INVENTAIRE, MAX_ELEMENTS)
    infos = liste.evaluate("x => x.infos()")
    site = _hote(page.url)
    _page["vue"] += 1
    _page["liste"] = liste
    _page["elements"] = [dict(e, nom=e["nom"][:MAX_NOM] or "(sans nom)", rang=i, site=site, vue=_page["vue"]) for i, e in enumerate(infos)]
    texte = re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", page.evaluate("() => document.body ? document.body.innerText : ''"))).strip()
    lignes = "\n".join("[%d] %s : %s" % (e["rang"] + 1, e["genre"], e["nom"]) for e in _page["elements"])
    coupe = "\n[suite coupée]" if len(texte) > MAX_TEXTE else ""
    return "Page : %s\n%s\n\n%s%s\n\nÉléments :\n%s" % (page.title()[:150], page.url[:300], texte[:MAX_TEXTE], coupe, lignes or "(aucun)")


def ouvrir(adresse):
    def f(contexte):
        contexte.pages[-1].goto(adresse, wait_until="domcontentloaded")
        return _decrire(contexte)

    return _faire(f, demarrer=True)


def element(numero):
    try:
        n = int(str(numero).strip(" []"))
        if n < 1:
            raise IndexError
        return _page["elements"][n - 1]
    except (ValueError, IndexError):
        raise Erreur("Ce numéro n'existe pas sur la page ouverte.") from None


def alertes(e):
    engage = e["formulaire"] or ENGAGEANT.search(e["nom"])
    return ["Ce clic peut valider, envoyer, accepter ou acheter quelque chose."] if e["genre"] != "champ" and engage else []


def refuser_champ_sensible(e):
    if e["genre"] != "champ":
        raise Erreur("Cet élément n'est pas un champ.")
    if SENSIBLE.search(e["nom"] + " " + e["indices"]):
        raise Erreur("Champ de mot de passe, de code ou de paiement : dis à l'utilisateur de le remplir lui-même dans la fenêtre du navigateur.")


def _agir(e, action):
    def f(contexte):
        # L'accord porte sur ce que l'utilisateur a vu : si la page a changé pendant l'attente, on ne touche à rien.
        if e["vue"] != _page["vue"] or _hote(contexte.pages[-1].url) != e["site"]:
            raise Erreur("La page a changé. Rouvre-la avec ouvrir_site.")
        maintenant = _page["liste"].evaluate("x => x.infos()")[e["rang"]]
        if (maintenant["nom"][:MAX_NOM] or "(sans nom)") != e["nom"] or maintenant["indices"] != e["indices"]:
            raise Erreur("La page a changé. Rouvre-la avec ouvrir_site.")
        action(_page["liste"].evaluate_handle("(x, i) => x.L[i]", e["rang"]).as_element())
        contexte.pages[-1].wait_for_timeout(700)
        return _decrire(contexte)

    return _faire(f)


def cliquer(e):
    return _agir(e, lambda x: x.click(timeout=8000))


def ecrire(e, texte):
    def action(x):
        if x.evaluate("e => e.tagName") == "SELECT":
            x.select_option(label=texte, timeout=8000)
        else:
            x.fill(texte, timeout=8000)

    return _agir(e, action)
