"""Recherche sur tout le web sans clé, avec ddgs (MIT, https://github.com/deedy5/ddgs), installé à part.

Seul le moteur Yahoo de ddgs est interrogé : essayés le 27/12/2026, DuckDuckGo, Startpage et Mojeek demandaient un
« captcha » et Brave refusait. Malo-IA ne contourne pas ces contrôles : sans réponse, recherche_web.py passe à Wikipédia.
Yahoo sert deux mises en page ; ddgs 9.16.1 n'en lit qu'une, l'autre est lue ici.
"""

import importlib.util

DELAI = 10
PUBLICITES = ("bing.com/aclick", "/aclk?", "googleadservices.com", "doubleclick.net")


class Indisponible(Exception):
    """Pas de réponse utilisable : réseau, refus ou page inconnue."""


def installe():
    return bool(importlib.util.find_spec("ddgs") and importlib.util.find_spec("lxml"))


def _texte(morceaux):
    return " ".join("".join(morceaux).split())


def lire_seconde_page(arbre, resultat):
    """Résultats de la mise en page que ddgs ne connaît pas."""
    L = []
    titres = arbre.xpath('//div[contains(@class,"grp-talgo ")]//div[contains(@class,"compTitle")][h3/a/@href]')
    for i, t in enumerate(titres):
        a = t.xpath("h3/a")[0]
        r = resultat()
        r.href = a.get("href")
        r.title = _texte(a.xpath('text()|*[not(contains(@class,"p-abs"))]//text()'))  # sans le nom du site, écrit au-dessus
        extrait = t.xpath('following::div[contains(@class,"compText")][1]')
        if extrait and (i + 1 == len(titres) or titres[i + 1] not in extrait[0].xpath("preceding::div")):
            r.body = _texte(extrait[0].itertext())
        L.append(r)
    return L


def _moteur():
    from ddgs.engines.yahoo import Yahoo

    class YahooComplet(Yahoo):
        def extract_results(self, html_text):
            return super().extract_results(html_text) or lire_seconde_page(self.extract_tree(html_text), self.result_type)

    return YahooComplet(timeout=DELAI)


def chercher(requete):
    """Liste de {titre, adresse, extrait}, sans publicité ni doublon."""
    try:
        bruts = _moteur().search(requete, region="fr-fr")
    except Exception as e:  # ddgs et son client web lèvent des erreurs de toutes sortes
        raise Indisponible(type(e).__name__) from None
    if bruts is None:
        raise Indisponible("refus")
    L, vues = [], set()
    for x in bruts:
        if x.href.startswith(("http://", "https://")) and "search.yahoo.com/" not in x.href and not any(p in x.href for p in PUBLICITES) and x.href not in vues:
            vues.add(x.href)
            L.append({"titre": x.title, "adresse": x.href, "extrait": x.body})
    return L
