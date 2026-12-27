"""Téléchargement d'un gros fichier : reprise après une coupure, puis contrôle de l'empreinte."""

import hashlib
import shutil
import urllib.request
import zipfile

import reglages as R

ESSAIS_SANS_PROGRES = 4
ATTENTE = 3  # secondes entre deux essais


def _suite(adresse, partiel, octets):
    """Reçoit la suite du fichier. Une coupure lève OSError ; ce qui est reçu reste sur le disque."""
    deja = partiel.stat().st_size if partiel.exists() else 0
    q = urllib.request.Request(adresse, headers={"User-Agent": "Malo-IA", "Range": "bytes=%d-" % deja})
    with urllib.request.urlopen(q, timeout=60) as r:
        reprise = r.status == 206
        R.tache["fait"] = deja if reprise else 0
        with open(partiel, "ab" if reprise else "wb") as f:
            while bloc := r.read(2**20):
                f.write(bloc)
                R.avancer(len(bloc))
    if partiel.stat().st_size < octets:
        raise OSError("connection closed before the end")


def controler(fichier, sha256, nom):
    R.tache.update(detail="Vérification %s" % nom, fait=0, total=fichier.stat().st_size)
    h = hashlib.sha256()
    with open(fichier, "rb") as f:
        while bloc := f.read(2**22):
            h.update(bloc)
            R.avancer(len(bloc))
    return h.hexdigest() == sha256


def recuperer(source, partiel, nom):
    """« source » : adresse, octets, sha256. Le fichier « partiel » est complet et contrôlé au retour."""
    partiel.parent.mkdir(parents=True, exist_ok=True)
    octets = source["octets"]
    if partiel.exists() and partiel.stat().st_size > octets:
        partiel.unlink()
    rates = 0
    while (avant := partiel.stat().st_size if partiel.exists() else 0) < octets:
        R.tache.update(detail="Téléchargement %s" % nom, fait=avant, total=octets)
        try:
            _suite(source["adresse"], partiel, octets)
        except OSError as e:
            rates = 0 if partiel.exists() and partiel.stat().st_size > avant else rates + 1
            if rates >= ESSAIS_SANS_PROGRES or getattr(e, "code", 0) in (403, 404, 410):
                raise R.echec("could not be downloaded: %s" % e) from None
            if R.stop.wait(ATTENTE):
                raise R.Arrete() from None
    if not controler(partiel, source["sha256"], nom):
        partiel.unlink()
        raise R.echec("hash mismatch")


def deballer(archive, dossier, nom, voulu=lambda n: n):
    """Remplace « dossier » par le contenu de l'archive. « voulu » donne le nom à écrire pour un membre, ou rien pour l'ignorer."""
    neuf = dossier.with_name(dossier.name + ".neuf")
    if neuf.exists():
        shutil.rmtree(neuf)
    with zipfile.ZipFile(archive) as z:
        membres = [(m, voulu(m.filename)) for m in z.infolist() if not m.is_dir()]
        membres = [(m, n) for m, n in membres if n]
        R.tache.update(detail="Installation %s" % nom, fait=0, total=sum(m.file_size for m, _ in membres))
        for m, n in membres:
            m.filename = n
            z.extract(m, neuf)
            R.avancer(m.file_size)
    if not neuf.is_dir():
        raise R.Refus("L'archive téléchargée n'a pas le contenu attendu.")
    if dossier.exists():
        shutil.rmtree(dossier)
    neuf.rename(dossier)
