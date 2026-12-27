"""Météo par Open-Meteo (gratuit, sans clé, données CC BY 4.0). Seul le nom de la ville, puis sa position, sortent du PC.

Outil du connecteur recherche_web.py, utilisable seulement quand le bouton Internet est allumé.
"""

import datetime
import re
import unicodedata
import urllib.parse

import recherche_web

VILLES = "https://geocoding-api.open-meteo.com/v1/search"
PREVISIONS = "https://api.open-meteo.com/v1/forecast"
JOURS_DEFAUT, JOURS_MAX = 3, 14
PAS_HEURES, HEURES_DETAILLEES = 3, 24
MAX_VILLE = 80
SEMAINE = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
CIEL = {
    0: "ciel dégagé", 1: "plutôt dégagé", 2: "partiellement nuageux", 3: "couvert", 45: "brouillard", 48: "brouillard givrant",
    51: "bruine légère", 53: "bruine", 55: "forte bruine", 56: "bruine verglaçante", 57: "forte bruine verglaçante",
    61: "pluie faible", 63: "pluie", 65: "forte pluie", 66: "pluie verglaçante", 67: "forte pluie verglaçante",
    71: "neige faible", 73: "neige", 75: "forte neige", 77: "neige en grains", 80: "averses faibles", 81: "averses",
    82: "fortes averses", 85: "averses de neige", 86: "fortes averses de neige", 95: "orage", 96: "orage avec grêle", 99: "orage avec forte grêle",
}  # fmt: skip


def _simple(texte):
    sans_accent = unicodedata.normalize("NFD", str(texte or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", sans_accent).strip()


def _nombre(valeur, unite="", decimales=0):
    return "?" if valeur is None else ("%.*f" % (decimales, valeur)).replace(".", ",") + unite


def _ciel(code):
    return CIEL.get(code, "temps inconnu")


def _jour(texte):
    d = datetime.date.fromisoformat(texte[:10])
    return "%s %s" % (SEMAINE[d.weekday()], d.strftime("%d/%m"))


def _lieu(v):
    return ", ".join(dict.fromkeys(str(v[k]) for k in ("name", "admin2", "admin1", "country") if v.get(k)))


def trouver_ville(demande):
    """« Ville » ou « Ville, région ou pays » : la précision départage les homonymes."""
    nom, _, precision = (x.strip() for x in demande.partition(","))
    p = urllib.parse.urlencode({"name": nom, "count": 10, "language": "fr", "format": "json"})
    trouvees = [v for v in recherche_web.interroger(VILLES + "?" + p).get("results") or [] if v.get("latitude") is not None]
    if precision:
        trouvees = [v for v in trouvees if _simple(precision) in _simple(_lieu(v)) or _simple(precision) == _simple(v.get("country_code"))]
    if not trouvees:
        raise recherche_web.Erreur("Ville introuvable. Demande à l'utilisateur de préciser le nom.")
    memes = [v for v in trouvees[1:] if _simple(v.get("name")) == _simple(trouvees[0].get("name"))]
    return trouvees[0], memes


def _par_ligne(bloc):
    cles = list(bloc)
    return [dict(zip(cles, valeurs)) for valeurs in zip(*(bloc[c] for c in cles))]


def meteo(ville, jours=JOURS_DEFAUT):
    ville = re.sub(r"\s+", " ", str(ville or "")).strip()[:MAX_VILLE]
    if len(ville) < 2:
        raise recherche_web.Erreur("Il manque le nom de la ville.")
    try:
        jours = min(JOURS_MAX, max(1, int(jours)))
    except (TypeError, ValueError):
        jours = JOURS_DEFAUT
    v, homonymes = trouver_ville(ville)
    p = {
        "latitude": v["latitude"], "longitude": v["longitude"], "timezone": "auto", "forecast_days": max(2, jours),
        "current": "temperature_2m,apparent_temperature,weather_code,precipitation,wind_speed_10m,wind_gusts_10m",
        "hourly": "temperature_2m,weather_code,precipitation_probability,wind_gusts_10m",
        "daily": "weather_code,temperature_2m_min,temperature_2m_max,precipitation_sum,precipitation_probability_max,wind_gusts_10m_max,sunrise,sunset",
    }  # fmt: skip
    r = recherche_web.interroger(PREVISIONS + "?" + urllib.parse.urlencode(p, safe=","))
    try:
        return _rediger(v, homonymes, r, jours)
    except (KeyError, TypeError, ValueError):
        raise recherche_web.Erreur("Le service météo a mal répondu.") from None


def _rediger(v, homonymes, r, jours):
    c = r["current"]
    heure = c["time"]
    lignes = [
        "Météo pour %s. Source : Open-Meteo (open-meteo.com). Heures locales." % _lieu(v),
        "Maintenant (%s, %s) : %s, %s, ressenti %s, vent %s, rafales %s, pluie %s."
        % (
            _jour(heure), heure[11:16], _ciel(c["weather_code"]), _nombre(c["temperature_2m"], " °C"), _nombre(c["apparent_temperature"], " °C"),
            _nombre(c["wind_speed_10m"], " km/h"), _nombre(c["wind_gusts_10m"], " km/h"), _nombre(c["precipitation"], " mm", 1),
        ),
        "Prochaines heures :",
    ]  # fmt: skip
    a_venir = [h for h in _par_ligne(r["hourly"]) if h["time"] > heure][:HEURES_DETAILLEES]
    for h in a_venir[::PAS_HEURES]:
        lignes.append(
            "- %s %s : %s, %s, risque de pluie %s, rafales %s"
            % (
                _jour(h["time"]), h["time"][11:16], _ciel(h["weather_code"]), _nombre(h["temperature_2m"], " °C"),
                _nombre(h["precipitation_probability"], " %"), _nombre(h["wind_gusts_10m"], " km/h"),
            )
        )  # fmt: skip
    lignes.append("Par jour :")
    for j in _par_ligne(r["daily"])[:jours]:
        lignes.append(
            "- %s : %s, %s à %s, pluie %s (risque %s), rafales %s, soleil %s à %s"
            % (
                _jour(j["time"]), _ciel(j["weather_code"]), _nombre(j["temperature_2m_min"]), _nombre(j["temperature_2m_max"], " °C"),
                _nombre(j["precipitation_sum"], " mm", 1), _nombre(j["precipitation_probability_max"], " %"),
                _nombre(j["wind_gusts_10m_max"], " km/h"), str(j["sunrise"])[11:16], str(j["sunset"])[11:16],
            )
        )  # fmt: skip
    if homonymes:
        lignes.append("Autres lieux du même nom : %s." % " ; ".join(_lieu(x) for x in homonymes[:4]))
    return "\n".join(lignes)
