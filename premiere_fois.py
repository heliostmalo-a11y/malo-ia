"""Première ouverture : contrôle du PC, puis téléchargement de l'IA. Une installation interrompue reprend où elle s'était arrêtée."""

import json
import pathlib
import re
import subprocess
import threading
import time
import tkinter as tk
import webbrowser
import winreg
from tkinter import filedialog, messagebox, ttk

import psutil

import config
import moteur_ollama
import moteur_savante
import pannes
import reglages as R

COMPLET, LEGER, PETIT = "IQ3_XXS", "Q2_0", "SQ-10"
RAPIDE, SAVANTE = moteur_ollama.MODELE, moteur_savante.MODELE
LICENCE_QWEN = ("Qwen Community License 1.0", "https://huggingface.co/Qwen/Qwen3.8-Flash-Next")
LICENCE_APACHE = ("Apache 2.0", "https://huggingface.co/thinkingmachines/Inkling-2-Mini")
LICENCE_RAPIDE = ("Apache 2.0", "https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct")
VRAM_PETIT_ENTIER = 12  # à partir de là, la petite IA de 26 milliards tient presque entière sur la carte
# Par ordre de préférence. ram et vram : minimum en Gio, tel que Windows le donne (un PC « 16 Go » en montre 15 environ).
IAS = {
    COMPLET: {"famille": "qwen", "nom": "Grande IA", "ram": 58, "vram": 15, "licence": LICENCE_QWEN},
    LEGER: {"famille": "qwen", "nom": "Grande IA allégée, moins précise", "ram": 30, "vram": 7, "licence": LICENCE_QWEN},
    RAPIDE: {"famille": moteur_ollama.FAMILLE, "nom": "Petite IA rapide, la moins savante", "ram": 14.5, "vram": 5.5, "licence": LICENCE_RAPIDE},
    SAVANTE: {"famille": moteur_savante.FAMILLE, "nom": "Petite IA savante, ne lit pas les images", "ram": 14.5, "vram": 5.5, "licence": LICENCE_APACHE},
    PETIT: {"famille": "inkling-2-mini", "nom": "Petite IA savante, version précise, plus lente", "ram": 14.5, "vram": 7.5, "licence": LICENCE_APACHE},
}
WEBVIEW2 = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
GO = 1e9
JOUR = 86400  # au-delà, la vitesse mesurée ne veut encore rien dire
FOND, TEXTE, DISCRET = "#1e1f22", "#ffffff", "#a8adb4"
COULEURS = {"ok": "#3ddc97", "attention": "#ffc53d", "bloquant": "#ff6b6b"}
SIGNES = {"ok": "✓", "attention": "!", "bloquant": "✕"}
ETAPES = (
    ("engine ", "Moteur Strata installé"),
    ("downloading engine", "Téléchargement du moteur Strata"),
    ("reading the signed", "Recherche du moteur Strata"),
    ("unpacking", "Installation du moteur Strata"),
    ("checking the package", "Vérification du moteur Strata"),
    ("test-starting", "Essai du moteur Strata"),
    ("switching", "Installation du moteur Strata"),
    ("checking", "Vérification du PC"),
    ("your choices", "Vérification du PC"),
    ("the inkling-2-mini engine", "Téléchargement du moteur"),
    ("inkling-2-mini", "Téléchargement de l'IA"),
    ("dflash2", "Téléchargement de l'accélérateur"),
    ("tokenizer", "Derniers fichiers"),
    ("python packages", "Outils du moteur"),
    ("the strata engine", "Téléchargement du moteur Strata"),
    ("downloading", "Téléchargement de l'IA"),
    ("preparing", "Préparation de l'IA pour ce PC (parfois quelques minutes)"),
    ("writing", "Derniers réglages"),
)


OUI, NON = 6, 7  # réponses des boîtes de Windows
REFUS_RAPIDE = config.ETAT / "ia_rapide_refusee"
PROPOSITION = (
    "L'IA actuelle est trop grosse pour votre carte graphique : elle écrit lentement.\n\n"
    "Deux IA sont prévues pour cette carte : une rapide, et une plus savante. Téléchargement : 5 ou 10 Go.\n\n"
    "Choisir une de ces deux IA ? L'ancienne reste installée : vous pourrez y revenir dans les Réglages."
)


def necessaire():
    try:
        return not any(x["installe"] for x in R.catalogue()) and not any(x["installe"] for x in R.catalogue(True))
    except Exception as e:
        R.journal("premiere ouverture : liste illisible", repr(e)[:200])
        return False


def rapide_a_proposer(regl, ram, carte):
    """Vrai si ce PC garde la petite IA lente alors que l'IA rapide est conseillée pour sa carte, et qu'elle n'a pas été refusée."""
    if regl["famille"] != IAS[PETIT]["famille"] or not carte or REFUS_RAPIDE.exists():
        return False
    return modele_conseille(ram, carte["total"] / 2**30) == RAPIDE


def proposer_rapide(demander):
    """Propose l'IA rapide à l'ouverture. « demander » affiche une question et rend 6 (oui), 7 (non) ou autre chose sans réponse."""
    try:
        if not rapide_a_proposer(R.lire(), psutil.virtual_memory().total / 2**30, R.carte()):
            return
        reponse = demander(PROPOSITION)
        if reponse == NON:
            REFUS_RAPIDE.touch()
        if reponse != OUI:
            return
        if not ouvrir((RAPIDE, SAVANTE)):
            R.journal("ia rapide : installation non terminee, l'ancienne IA est gardee")
    except Exception as e:  # la proposition ne doit jamais empêcher d'ouvrir l'IA déjà installée
        R.journal("ia rapide : proposition impossible", repr(e)[:200])


def modeles_possibles(ram, vram):
    return [m for m, x in IAS.items() if ram >= x["ram"] and vram >= x["vram"]]


def modele_conseille(ram, vram):
    """Nom du modèle conseillé pour ce PC, ou None s'il est trop juste. Tailles en Gio."""
    possibles = modeles_possibles(ram, vram)
    if possibles[:1] == [RAPIDE] and vram >= VRAM_PETIT_ENTIER:
        return PETIT
    return next(iter(possibles), None)


def place_necessaire(modele):
    return modele["telechargement"] * GO * (1.75 if modele["famille"] in R.FLASH else 1.6)


def webview2_present():
    for racine, base in (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node"),
        (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE"),
        (winreg.HKEY_CURRENT_USER, "Software"),
    ):
        try:
            with winreg.OpenKey(racine, base + "\\" + WEBVIEW2) as k:
                if winreg.QueryValueEx(k, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            continue
    return False


def controler(dossier, ram, carte, disque, webview2):
    """Liste de (niveau, texte). « bloquant » empêche l'installation."""
    c = []
    if not str(dossier).isascii():
        c.append(("bloquant", "Le dossier %s contient un accent : le moteur ne le lirait pas. Réinstallez dans un dossier sans accent." % dossier))
    if not webview2:
        c.append(("bloquant", "WebView2 est absent. Installez « WebView2 Runtime » depuis le site de Microsoft, puis relancez."))
    vram = carte["total"] / 2**30 if carte else 0
    if not carte:
        c.append(("bloquant", "Aucune carte graphique NVIDIA trouvée. Si vous en avez une, installez son pilote, puis relancez."))
    else:
        assez = vram >= IAS[RAPIDE]["vram"]
        c.append(("ok" if assez else "bloquant", "Carte graphique : %s, %.0f Go%s" % (carte["nom"], vram, "" if assez else " ; il en faut au moins 6")))
        if pannes.pilote_ancien(carte.get("pilote")):
            c.append(("bloquant", pannes.pilote(carte["pilote"])))
    assez = ram >= IAS[RAPIDE]["ram"]
    c.append(("ok" if assez else "bloquant", "Mémoire du PC : %.0f Go%s" % (ram, "" if assez else " ; il en faut au moins 16")))
    conseil = modele_conseille(ram, vram)
    if conseil == LEGER:
        c.append(("attention", "Ce PC est plus juste que celui des essais (64 Go, carte de 16 Go) : la version allégée est conseillée. Elle n'a pas été essayée."))
    elif conseil in (PETIT, RAPIDE, SAVANTE):
        c.append(("attention", "Ce PC est trop juste pour la grande IA : une petite IA est proposée. Fermez les autres logiciels pendant son usage."))
    if not disque or not disque["eligible"]:
        c.append(("bloquant", "Le disque choisi ne convient pas : il faut un disque interne au format NTFS."))
    return c


def etape_francais(texte):
    t = str(texte or "")
    for debut, fr in ETAPES:
        if t.lower().startswith(debut):
            return fr
    if t.lower().startswith("verifying "):
        return "Vérification de " + t[10:]
    return t


def moteur_present():
    return any((config.BASE / "components" / "engine").glob("*/strata.exe"))


def accelerateur_present():
    return any((config.BASE / "dflash2").glob("*.pack"))


def strata_suivi(*arguments):
    """Lance une commande Strata et reporte sa progression. Lève R.Refus si elle échoue, R.Arrete si l'utilisateur interrompt."""
    p = subprocess.Popen(
        ["cmd", "/c", R.STRATA, *arguments, "--output", "jsonl"],
        env=R.ENV, creationflags=R.NW, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
    )  # fmt: skip

    def veille():
        while p.poll() is None:
            if R.stop.wait(0.5):
                try:
                    for e in [*psutil.Process(p.pid).children(recursive=True), p]:
                        e.kill()
                except psutil.Error:
                    pass
                return

    threading.Thread(target=veille, daemon=True).start()
    dernier = ""
    for ligne in p.stdout:
        try:
            j = json.loads(ligne)
        except ValueError:
            dernier = ligne.strip() or dernier
            continue
        if j.get("event") == "progress":
            R.tache.update(fait=j.get("done") or j.get("done_bytes") or 0, total=j.get("total") or j.get("total_bytes") or 0)
        elif j.get("message"):
            dernier = R.raison(j)
            R.tache.update(detail=str(j["message"])[:120], fait=0, total=0)
    code = p.wait()
    if R.stop.is_set():
        raise R.Arrete()
    if code:
        R.journal("premiere ouverture", arguments[0], code, dernier[:300])
        raise R.echec(dernier)


def installer_moteur():
    if not moteur_present():
        strata_suivi("update", "--yes", "--no-control")
        if not moteur_present():
            raise R.echec("no engine for this computer")


def installer_accelerateur(modele):
    # Facultatif : sans lui, l'IA répond juste, mais plus lentement.
    if accelerateur_present():
        return
    try:
        strata_suivi("drafting", "fetch", "--data-dir", str(config.BASE), "--family", IAS[modele]["famille"], "--model", modele, "--mode", "dflash2")
    except R.Refus as e:
        R.journal("accelerateur absent", str(e))


def fichiers_du_modele(dossier, modele):
    """Les fichiers complets du modèle trouvés dans un dossier (trois niveaux au plus), ou une liste vide s'il en manque."""
    if modele == RAPIDE:
        return []
    if modele == PETIT:
        for niveau in ("", "*/", "*/*/", "*/*/*/"):
            for p in pathlib.Path(dossier).glob(niveau + "Inkling-2-Mini-%s.strata" % modele):
                return [p, *(q for q in (p.with_name("dflash2.safetensors"), p.with_name("tokenizer.json")) if q.exists())]
        return []
    if modele == SAVANTE:
        return next(([p] for n in ("", "*/", "*/*/", "*/*/*/") for p in pathlib.Path(dossier).glob(n + moteur_savante.POIDS.name)), [])
    motif = re.compile(r"(.*%s)-(\d{5})-of-(\d{5})\.gguf$" % re.escape(modele), re.I)
    series = {}
    for niveau in ("", "*/", "*/*/", "*/*/*/"):
        for p in pathlib.Path(dossier).glob(niveau + "*.gguf"):
            m = motif.match(p.name)
            if m:
                series.setdefault((p.parent, m[1], int(m[3])), {})[int(m[2])] = p
    for (_, _, total), trouves in series.items():
        if set(trouves) == set(range(1, total + 1)):
            return [trouves[i] for i in sorted(trouves)]
    return []


def copier_fichiers(sources, cible):
    # Strata contrôle ensuite l'empreinte de chaque fichier : une copie abîmée est refusée et téléchargée de nouveau.
    cible = pathlib.Path(cible)
    cible.mkdir(parents=True, exist_ok=True)
    R.tache.update(total=sum(p.stat().st_size for p in sources), fait=0)
    for p in sources:
        fin = cible / p.name
        taille = p.stat().st_size
        if fin.exists() and fin.stat().st_size == taille:
            R.tache["fait"] += taille
            continue
        R.tache["detail"] = "Copie de " + p.name
        part = cible / (p.name + ".copie")
        try:
            with open(p, "rb") as a, open(part, "wb") as b:
                while bloc := a.read(16 * 2**20):
                    if R.stop.is_set():
                        raise R.Arrete()
                    b.write(bloc)
                    R.tache["fait"] += len(bloc)
            part.replace(fin)
        finally:
            part.unlink(missing_ok=True)


def reglages_de_depart(m, ram_modele):
    r = dict(R.lire(), famille=IAS[m]["famille"], modele=m, brouillon="auto" if accelerateur_present() else "off")
    if m == LEGER:
        r.update(experts="auto", alerte_ram=max(10, min(60, round(ram_modele) + 3)))
    elif m == RAPIDE:
        # Six extraits au plus : au-delà, ils rempliraient à eux seuls la mémoire de la conversation.
        r.update(contexte="8k", extraits=6, experts="auto", alerte_ram=4)
    elif m == SAVANTE:
        r.update(contexte="16k", extraits=12, experts="auto", brouillon="off", images="off", reserve_vram=0, avance="", alerte_ram=7)
    elif m == PETIT:
        # DFlash2 imposé : en automatique, Strata mesure d'abord son intérêt pendant plusieurs minutes. Il le donne 4 fois plus rapide sur petite carte.
        r.update(experts="auto", contexte="32k", brouillon="dflash2", alerte_ram=9)
    return r


def duree(s):
    return "%d h %02d" % (s // 3600, s % 3600 // 60) if s >= 3600 else "%d min" % max(1, s // 60)


class Fenetre:
    def __init__(s, proposees=None):
        s.proposees = proposees or tuple(IAS)
        s.fini = s.occupe = False
        s.suite = []
        s.mesures = []
        s.r = r = tk.Tk()
        r.title("Installation de " + config.NOM)
        r.configure(bg=FOND, padx=28, pady=22)
        r.resizable(False, False)
        try:
            r.iconbitmap(str(config.APP / "malo_ia.ico"))
        except tk.TclError:
            pass
        s.texte("Bienvenue dans " + config.NOM, 18, gras=True).pack(anchor="w")
        s.texte("Il reste à télécharger l'IA. Vous pouvez interrompre et reprendre plus tard.", 10, DISCRET).pack(anchor="w", pady=(2, 14))
        s.liste = tk.Frame(r, bg=FOND)
        s.liste.pack(anchor="w", fill="x")
        s.choix = tk.StringVar(r)
        s.zone = tk.Frame(r, bg=FOND)
        s.zone.pack(anchor="w", fill="x", pady=(12, 0))
        s.accepte = tk.BooleanVar(r)
        s.bas = tk.Frame(r, bg=FOND)
        s.bas.pack(fill="x", pady=(14, 0))
        s.barre = ttk.Progressbar(s.bas, length=600, maximum=1000)
        s.info = s.texte("", 10, DISCRET, s.bas)
        s.boutons = tk.Frame(r, bg=FOND)
        s.boutons.pack(fill="x", pady=(16, 0))
        r.protocol("WM_DELETE_WINDOW", s.fermer)
        s.message("Contrôle du PC…")
        r.after(100, lambda: threading.Thread(target=s.examiner, daemon=True).start())

    def texte(s, t, taille=10, couleur=TEXTE, parent=None, gras=False):
        return tk.Label(
            parent or s.r, text=t, fg=couleur, bg=FOND, justify="left", wraplength=600, font=("Segoe UI", taille, "bold" if gras else "normal")
        )

    def message(s, t, niveau=None):
        s.info.config(text=t, fg=COULEURS.get(niveau, DISCRET))
        s.info.pack(anchor="w", pady=(6, 0))

    def bouton(s, t, f, principal=False):
        b = tk.Button(
            s.boutons, text=t, command=f, relief="flat", padx=16, pady=7, font=("Segoe UI", 10, "bold" if principal else "normal"),
            bg="#ffc53d" if principal else "#33353a", fg="#1a2340" if principal else TEXTE, activebackground="#ffd36b" if principal else "#44464c",
        )  # fmt: skip
        b.pack(side="right" if principal else "left", padx=(0, 8))
        return b

    def vider(s, cadre):
        for w in cadre.winfo_children():
            w.destroy()

    # Tkinter n'accepte que son propre fil : les fils de travail déposent ici ce qu'il faut afficher.
    def examiner(s):
        try:
            disque = next((d for d in R.disques(True) if d["lettre"] == R.LOCAL.upper()), None)
            ram, carte = psutil.virtual_memory().total / 2**30, R.carte()
            controles = controler(config.BASE, ram, carte, disque, webview2_present())
            vram = carte["total"] / 2**30 if carte else 0
            connus = {(x["famille"], x["modele"]): x for x in R.catalogue() if x["dossier"]}
            modeles = [connus[IAS[m]["famille"], m] for m in modeles_possibles(ram, vram) if (IAS[m]["famille"], m) in connus and m in s.proposees]
            s.examen = (controles, modeles, modele_conseille(ram, vram), disque)
        except Exception as e:
            R.journal("controle du PC", repr(e)[:300])
            s.examen = ([("bloquant", "Le contrôle du PC a échoué : %s" % str(e)[:160])], [], None, None)

    def montrer_examen(s):
        controles, modeles, conseil, s.disque = s.examen
        s.info.pack_forget()
        s.vider(s.liste)
        for niveau, t in controles:
            l = tk.Frame(s.liste, bg=FOND)
            l.pack(anchor="w", pady=2)
            s.texte(SIGNES[niveau], 11, COULEURS[niveau], l, True).pack(side="left", anchor="n", padx=(0, 8))
            s.texte(t, 10, parent=l).pack(side="left")
        if any(n == "bloquant" for n, _ in controles) or not modeles:
            s.message("L'installation est arrêtée : réglez d'abord le point marqué en rouge.", "bloquant")
            s.vider(s.boutons)
            s.bouton("Fermer", s.fermer)
            s.bouton("Vérifier de nouveau", s.reexaminer, True)
            if any(t.startswith("Le pilote") for _, t in controles):
                s.bouton_pilote()
            return
        s.modeles = {x["modele"]: x for x in modeles}
        s.choix.set(conseil if conseil in s.modeles else next(iter(s.modeles)))
        for m, x in s.modeles.items():
            place = "déjà installée" if x["installe"] else "%.0f Go à télécharger, %.0f Go de place" % (x["telechargement"], place_necessaire(x) / GO)
            t = "%s : %s%s" % (IAS[m]["nom"], place, " (conseillée)" if m == conseil else "")
            tk.Radiobutton(
                s.zone, text=t, value=m, variable=s.choix, command=s.changer_choix, bg=FOND, fg=TEXTE, selectcolor=FOND, activebackground=FOND,
                activeforeground=TEXTE, font=("Segoe UI", 10),
            ).pack(anchor="w")  # fmt: skip
        s.texte("Place libre sur %s : %.0f Go" % (R.LOCAL.upper(), s.disque["libre"] / GO), 9, DISCRET, s.zone).pack(anchor="w", padx=24)
        l = tk.Frame(s.zone, bg=FOND)
        l.pack(anchor="w", pady=(10, 0))
        s.case = tk.Checkbutton(
            l, variable=s.accepte, bg=FOND, fg=TEXTE, selectcolor=FOND, activebackground=FOND, activeforeground=TEXTE, font=("Segoe UI", 10),
        )  # fmt: skip
        s.case.pack(side="left")
        s.montrer_licence()
        lien = s.texte("La lire", 10, "#7db7ff", l)
        lien.config(cursor="hand2")
        lien.bind("<Button-1>", lambda e: webbrowser.open(IAS[s.choix.get()]["licence"][1]))
        lien.pack(side="left", padx=6)
        s.boutons_depart()

    def reexaminer(s):
        s.vider(s.boutons)
        s.message("Contrôle du PC…")
        R.oublier_carte()
        del s.examen, s.montre
        threading.Thread(target=s.examiner, daemon=True).start()

    def bouton_pilote(s):
        s.bouton("Mettre à jour le pilote", lambda: webbrowser.open(pannes.PAGE_PILOTE), True)

    def copier_detail(s):
        s.r.clipboard_clear()
        s.r.clipboard_append(pannes.detail(R.derniere_erreur, R.carte(), psutil.virtual_memory().total / 2**30, s.choix.get()))
        s.copier.config(text="Détail copié")

    def montrer_licence(s):
        # Une acceptation vaut pour une seule licence.
        nom = IAS[s.choix.get()]["licence"][0]
        if getattr(s, "licence", nom) != nom:
            s.accepte.set(False)
        s.licence = nom
        s.case.config(text="J'accepte la licence de l'IA (%s)." % nom)

    def installee(s):
        return s.modeles[s.choix.get()]["installe"]

    def changer_choix(s):
        s.montrer_licence()
        s.boutons_depart()

    def boutons_depart(s):
        s.vider(s.boutons)
        if s.installee():
            s.bouton("Choisir cette IA", s.terminer, True)
            return
        s.bouton("Télécharger l'IA", s.telecharger, True)
        s.bouton("L'IA est déjà sur un disque…", s.depuis_disque)

    def pret(s):
        if not s.accepte.get():
            s.message("Cochez d'abord la case de la licence.", "attention")
            return False
        return True

    def telecharger(s):
        if s.pret():
            s.enchainer([])

    def enchainer(s, avant):
        """Moteur d'abord : s'il ne convient pas à la carte, inutile de télécharger l'IA."""
        m = s.modeles[s.choix.get()]["modele"]
        s.suite = [*avant, lambda: R.telecharger(IAS[m]["famille"], m, R.LOCAL.upper())]
        if m not in (PETIT, RAPIDE, SAVANTE):  # la petite IA vient avec son moteur et son accélérateur
            s.suite.insert(0, lambda: R.lancer("Moteur", installer_moteur))
            s.suite.append(lambda: R.lancer("Accélérateur", lambda: installer_accelerateur(m)))
        s.occupe, s.mesures = True, []
        s.vider(s.boutons)
        s.activer_choix("disabled")
        s.barre.pack(fill="x")
        s.bouton("Interrompre", s.interrompre)
        s.etape_suivante()

    def etape_suivante(s):
        try:
            s.suite.pop(0)()
        except R.Refus as e:
            s.abandonner(str(e))

    def activer_choix(s, etat):
        for w in s.zone.winfo_children():
            for v in [w, *w.winfo_children()]:
                if isinstance(v, (tk.Radiobutton, tk.Checkbutton)):
                    v.config(state=etat)

    def abandonner(s, raison):
        s.occupe = False
        s.message(raison, "attention")
        s.barre.pack_forget()
        s.activer_choix("normal")
        s.vider(s.boutons)
        s.boutons_depart()
        if "Pourquoi :" in raison:
            s.copier = s.bouton("Copier le détail", s.copier_detail)
        if raison.startswith("Le pilote"):
            s.bouton_pilote()

    def depuis_disque(s):
        if not s.pret():
            return
        if s.choix.get() == RAPIDE:
            s.message("Cette IA se télécharge seulement : cliquez sur « Télécharger l'IA ».", "attention")
            return
        d = filedialog.askdirectory(parent=s.r, title="Dossier qui contient les fichiers de l'IA")
        if not d:
            return
        x = s.modeles[s.choix.get()]
        sources = fichiers_du_modele(d, x["modele"])
        if not sources:
            s.message("Les fichiers de cette IA (%s) ne sont pas dans ce dossier, ou il en manque." % x["modele"], "bloquant")
            return
        if s.disque["libre"] < place_necessaire(x) + s.disque["marge"]:
            s.message("Pas assez de place sur %s." % R.LOCAL.upper(), "bloquant")
            return
        s.enchainer([lambda: R.lancer("Copie", lambda: copier_fichiers(sources, x["dossier"]))])

    def interrompre(s):
        R.stop.set()
        s.message("Arrêt en cours…")

    def rafraichir(s):
        t = dict(R.tache)
        if t["etat"] == "cours":
            if R.stop.is_set():
                return
            fait, total = t.get("fait") or 0, t.get("total") or 0
            ligne = etape_francais(t.get("detail")) or t.get("titre") or "Préparation…"
            n = time.time()
            if s.mesures and (s.mesures[-1][2] != ligne or fait < s.mesures[-1][1]):
                s.mesures = []
            s.mesures = [m for m in s.mesures if n - m[0] < 20] + [(n, fait, ligne)]
            s.barre["value"] = 1000 * fait / total if total else 0
            if total and fait:
                ligne += "\n%.1f Go sur %.1f" % (fait / GO, total / GO)
                dt, df = n - s.mesures[0][0], fait - s.mesures[0][1]
                reste = (total - fait) * dt / df if dt > 4 and df > 0 else JOUR
                if reste < JOUR:
                    ligne += ", %.0f Mo/s, encore %s environ" % (df / dt / 1e6, duree(reste))
            s.message(ligne)
            return
        if t["etat"] != "fini":
            s.abandonner(t.get("detail") or "Installation interrompue.")
        elif s.suite:
            s.barre["value"] = 0
            s.etape_suivante()
        else:
            s.occupe = False
            s.terminer()

    def terminer(s):
        m = s.choix.get()
        R.ecrire(reglages_de_depart(m, s.modeles[m]["ram"]))
        s.fini = True
        s.barre["value"] = 1000
        s.vider(s.boutons)
        s.message("L'IA est installée. La première ouverture prend une à deux minutes.", "ok")
        s.bouton("Ouvrir " + config.NOM, s.r.quit, True)

    def fermer(s):
        if s.occupe:
            if not messagebox.askyesno(config.NOM, "Interrompre l'installation ?\n\nElle reprendra où elle en est à la prochaine ouverture.", parent=s.r):
                return
            R.stop.set()
            fin = time.time() + 15
            while R.tache["etat"] == "cours" and time.time() < fin:
                time.sleep(0.2)
        s.fini = False
        s.r.quit()

    def battement(s):
        if hasattr(s, "examen") and not hasattr(s, "montre"):
            s.montre = True
            s.montrer_examen()
        elif s.occupe:
            s.rafraichir()
        s.r.after(500, s.battement)


def ouvrir(proposees=None):
    """Vrai si l'IA est installée et que l'utilisateur veut ouvrir le programme. « proposees » : les seules IA à montrer."""
    f = Fenetre(proposees)
    f.battement()
    f.r.mainloop()
    f.r.destroy()
    return f.fini
