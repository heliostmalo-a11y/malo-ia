"""Lecture à voix haute, sur ce PC et sans Internet.

Pocket TTS (Kyutai) : programme sous licence MIT, modèle français CC-BY-4.0, voix « Estelle » CC0. Téléchargé dans modules/voix quand
l'utilisateur le demande dans les réglages.
Le programme est lancé pour chaque passage, puis se ferme : rien ne reste en mémoire et la carte graphique n'est pas utilisée.
"""

import os
import re
import shutil
import subprocess
import tempfile
import threading

import config

DOSSIER = config.MODULES / "voix"
PROGRAMME = DOSSIER / "pocket-tts.exe"
REGLAGE = DOSSIER / "francais.yaml"
FICHIERS = ("model.safetensors", "tokenizer.json", "estelle.safetensors")
MODELE = "https://huggingface.co/kyutai/pocket-tts-without-voice-cloning/resolve/0fc18535ef60b43603130f82832a2b6dbbe6b04b/languages/french/"
SOURCES = {
    "model.safetensors": {"adresse": MODELE + "model.safetensors", "octets": 219_029_196, "sha256": "56366cfed6c25bfcd3bf4c61e66e06efaf52e78a5d06e1dcade1c588495bc699"},
    "estelle.safetensors": {"adresse": MODELE + "embeddings/estelle.safetensors", "octets": 7_571_256, "sha256": "d9efd55657f74ba9483caec23f9fd1d155e121b058feef86af3760d54ea8aa15"},
    "tokenizer.json": {"adresse": MODELE + "tokenizer.json", "octets": 246_403, "sha256": "6211acffe9cb95172f71f0051f18e26ea305b2b32ea00b331ee976551c70887f"},
}
# La version 3.3.0 est publiée sous l'étiquette v4.0.1 ; sous v4.0.0, le même nom désigne un autre fichier.
ARCHIVE = {
    "adresse": "https://github.com/kyutai-labs/pocket-tts/releases/download/v4.0.1/pocket-tts-3.3.0-x86_64-pc-windows-msvc.zip",
    "octets": 7_914_990,
    "sha256": "98753041f2e65744b989776f87bccb93f1f574a08afe1890c5427ec94cd6309c",
}
A_TELECHARGER = ARCHIVE["octets"] + sum(s["octets"] for s in SOURCES.values())
PLACE = 600_000_000  # archive, programme déballé, modèle et un peu de marge
MAX_TEXTE = 1200
DELAI = 60
SANS_RESEAU = "http://127.0.0.1:9"  # adresse morte : le programme ne peut rien télécharger ni envoyer
_verrou = threading.Lock()  # un seul passage à la fois, pour laisser le processeur à l'IA

UNITES = "zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize".split()
DIZAINES = {2: "vingt", 3: "trente", 4: "quarante", 5: "cinquante", 6: "soixante", 8: "quatre-vingt"}
ECHELLES = ((10**9, "milliard"), (10**6, "million"), (1000, "mille"))
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
NOMBRE = r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?!\d)|\d+"
SYMBOLES = (
    (r"€\s*HT\b|\bEUR\s*HT\b", " euros hors taxes "), (r"€\s*TTC\b", " euros toutes taxes comprises "), (r"€", " euros "), (r"(?<=\d)\s*%", " pour cent "),
    (r"\s*mm²", " millimètres carrés "), (r"(?<=\d)\s*m²", " mètres carrés "), (r"(?<=\d)\s*m³", " mètres cubes "), (r"(?<=\d)\s*mm\b", " millimètres "), (r"(?<=\d)\s*cm\b", " centimètres "),
    (r"(?<=\d)\s*ml\b", " mètres linéaires "), (r"(?<=\d)\s*km\b", " kilomètres "), (r"(?<=\d)\s*m\b", " mètres "), (r"(?<=\d)\s*kW\b", " kilowatts "), (r"(?<=\d)\s*kVA\b", " kavéa "),
    (r"(?<=\d)\s*V\b", " volts "), (r"(?<=\d)\s*A\b", " ampères "), (r"(?<=\d)\s*W\b", " watts "), (r"°\s*C\b", " degrés "), (r"\bn°\s*", " numéro "), (r"\bN°\s*", " numéro "),
    (r"\s*[×✕]\s*", " fois "), (r"\s=\s", " égale "), (r"\s*→\s*", ", "), (r"&", " et "), (r"(?<=\d)\s*/\s*(?=\d)", " sur "),
)  # fmt: skip


class Erreur(Exception):
    """Message montré à l'utilisateur."""


def installe():
    return PROGRAMME.is_file() and REGLAGE.is_file() and all((DOSSIER / f).is_file() for f in FICHIERS)


def installer():
    """Télécharge et contrôle la voix. Lancé comme tâche longue par les réglages ; une coupure se reprend où elle s'est arrêtée."""
    import reglages as R
    import telechargement

    DOSSIER.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(DOSSIER).free < PLACE:
        raise R.Refus("Pas assez de place sur le disque de Malo-IA : prévoir 600 Mo.")
    for nom, source in SOURCES.items():
        if not (DOSSIER / nom).is_file():
            partiel = DOSSIER / (nom + ".part")
            telechargement.recuperer(source, partiel, "de la voix")
            os.replace(partiel, DOSSIER / nom)
    if not PROGRAMME.is_file():
        archive, neuf = DOSSIER / "programme.zip", DOSSIER / "programme"
        telechargement.recuperer(ARCHIVE, archive, "du programme de voix")
        telechargement.deballer(archive, neuf, "du programme de voix", lambda n: n.rsplit("/", 1)[-1])
        for f in neuf.iterdir():
            os.replace(f, DOSSIER / f.name)
        neuf.rmdir()
        archive.unlink()
    shutil.copyfile(config.APP / "voix_francais.yaml", REGLAGE)
    if not installe():
        raise R.Refus("L'installation de la voix est incomplète. Relancez-la.")
    R.tache["recharger"] = True  # le bouton « Écouter » est ajouté au chargement de la page


def _petit(n):
    if n < 17:
        return UNITES[n]
    if n < 20:
        return "dix-" + UNITES[n - 10]
    d, u = divmod(n, 10)
    if d in (7, 9):
        d, u = d - 1, u + 10
    if not u:
        return DIZAINES[d] + ("s" if d == 8 else "")
    return DIZAINES[d] + (" et " if u in (1, 11) and d != 8 else "-") + _petit(u)


def en_lettres(n):
    """Nombre entier en toutes lettres : la voix lit mal les longs nombres écrits en chiffres."""
    if n < 100:
        return _petit(n)
    if n < 1000:
        c, r = divmod(n, 100)
        return ("" if c == 1 else UNITES[c] + " ") + "cent" + ("s" if c > 1 and not r else "") + (" " + _petit(r) if r else "")
    for valeur, nom in ECHELLES:
        if n >= valeur:
            q, r = divmod(n, valeur)
            tete = nom if nom == "mille" and q == 1 else (re.sub(r"(cent|vingt)s$", r"\1", en_lettres(q)) if nom == "mille" else en_lettres(q)) + " " + nom + ("s" if q > 1 and nom != "mille" else "")
            return tete + (" " + en_lettres(r) if r else "")


def _nombre(m):
    entier, decimales = re.sub(r"\D", "", m[1]), m[2]
    if len(entier) > 12 or (len(entier) > 1 and entier[0] == "0"):  # téléphone, code, référence : chiffre par chiffre ou par deux
        return " ".join(en_lettres(int(entier[i : i + 2])) if entier[i] != "0" else " ".join(UNITES[int(c)] for c in entier[i : i + 2]) for i in range(0, len(entier), 2))
    t = en_lettres(int(entier))
    if decimales:
        d = decimales[1:]
        t += " virgule " + " ".join(["zéro"] * (len(d) - len(d.lstrip("0")))) + (" " if d.startswith("0") and d.strip("0") else "") + (en_lettres(int(d)) if d.strip("0") else "")
    return t


def _reference(m):
    """« R2V », « 3G2,5 », « iC60N » : lettres et nombres séparés, pour que « 2V » ne devienne pas « deux volts »."""
    return " " + re.sub(r"(\d+)([.,]\d+)?", lambda x: " %s " % _nombre(x), m[0]).strip() + " "


def _date(m):
    j, mois = int(m[1]), int(m[2])
    return "%s %s %s" % ("premier" if j == 1 else j, MOIS[mois - 1], m[3]) if 1 <= mois <= 12 and 1 <= j <= 31 else m[0]


def preparer(texte):
    """Texte à prononcer : sans mise en forme, avec les nombres et les unités en toutes lettres."""
    t = re.sub(r"```.*?(```|$)", " ", str(texte), flags=re.S)
    t = re.sub(r"https?://\S+", " ", t)
    t = re.sub(r"[*_`#>|~]+", " ", t)
    t = re.sub(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", _date, t)
    t = re.sub(r"\b([01]?\d|2[0-3])\s?[hH]\s?([0-5]\d)?\b", lambda m: "%d heures %s" % (int(m[1]), int(m[2] or 0) or ""), t)
    t = re.sub(r"\b(?:\d+G\d+(?:[.,]\d+)?|[A-Za-z]+\d+[A-Za-z]+\d*)\b", _reference, t)
    t = re.sub("(%s),(\\d\\d)\\s*€" % NOMBRE, r"\1 € \2", t)  # « 1 257,60 € » se dit « 1 257 euros 60 »
    t = re.sub(r"€ (\d\d)\s*(HT|TTC)\b", lambda m: "€ %s %s" % (m[1] if m[1] != "00" else "", {"HT": "hors taxes", "TTC": "toutes taxes comprises"}[m[2]]), t).replace("€ 00", "€")
    for motif, mot in SYMBOLES:
        t = re.sub(motif, mot, t)
    t = re.sub(r"(?<![\d,.\w])-(?=\d)", " moins ", t)
    t = re.sub("(%s)([.,]\\d+)?" % NOMBRE, _nombre, t)
    t = re.sub(r"\s+([.,])", r"\1", t)
    return re.sub(r"\s+", " ", t).strip()


def dire(texte):
    """Fichier son (WAV) du texte."""
    if not installe():
        raise Erreur("La voix n'est pas installée.")
    t = preparer(str(texte)[:MAX_TEXTE])
    if not re.search(r"\w", t):
        raise Erreur("Rien à lire.")
    env = {**os.environ, "HF_HUB_OFFLINE": "1", "HTTP_PROXY": SANS_RESEAU, "HTTPS_PROXY": SANS_RESEAU, "ALL_PROXY": SANS_RESEAU}
    with _verrou, tempfile.TemporaryDirectory(prefix="malo-voix-") as d:
        son = os.path.join(d, "voix.wav")
        try:
            # Chemins relatifs au dossier de la voix : un accent dans le chemin ou un déplacement ne gêne pas.
            p = subprocess.run(
                [str(PROGRAMME), "generate", "--quiet", "--config", REGLAGE.name, "--voice", "estelle.safetensors", "--output-path", son, "--text=" + t],
                cwd=DOSSIER, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=DELAI, creationflags=subprocess.CREATE_NO_WINDOW,
            )  # fmt: skip
            with open(son, "rb") as f:
                octets = f.read()
        except (OSError, subprocess.TimeoutExpired):
            raise Erreur("La voix n'a pas répondu.") from None
    if p.returncode or len(octets) < 1000:
        raise Erreur("La voix n'a pas fonctionné.")
    return octets
