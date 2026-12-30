// Bouton « Coder » : choisir ou créer le dossier d'un logiciel, puis ouvrir l'agent dedans, dans une fenêtre à part.
(() => {
  "use strict";
  const RELANCE = 4000; // un second clic trop rapide ouvrirait deux agents
  const BOUCLE = "malo.boucle", AUTO = "malo.accepter";
  let bouton = null, qwen = false; // qwen : Qwen Code est installé, il remplace Claude Code

  const el = (nom, classe, texte) => {
    const e = document.createElement(nom);
    if (classe) e.className = classe;
    if (texte) e.textContent = texte;
    return e;
  };
  const action = (texte, classe, f) => {
    const b = el("button", classe, texte);
    b.type = "button";
    b.onclick = f;
    return b;
  };

  async function demander(corps) {
    const r = await fetch("coder", corps
      ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(corps)} : {cache: "no-store"});
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.erreur || "La demande a échoué.");
    return j;
  }

  async function ouvrirBoite() {
    if (document.querySelector(".malo-coder")) return;
    const fond = el("div", "malo-accord malo-coder"), carte = el("form", "malo-accord__carte malo-coder__carte");
    fond.setAttribute("role", "dialog");
    fond.setAttribute("aria-label", "Coder un logiciel");
    const echap = (x) => { if (x.key === "Escape") fermer(); };
    const fermer = () => { fond.remove(); document.removeEventListener("keydown", echap); bouton.focus(); };
    const erreur = el("p", "malo-accord__alerte");
    erreur.hidden = true;
    erreur.setAttribute("role", "alert");
    const signaler = (t) => { erreur.textContent = t; erreur.hidden = false; };

    async function lancer(corps) {
      const B = [...carte.querySelectorAll("button")];
      for (const b of B) b.disabled = true;
      erreur.hidden = true;
      try {
        try {
          for (const [cle, c] of [[BOUCLE, boucle], [AUTO, auto]]) localStorage.setItem(cle, c.checked ? "1" : "");
        } catch (_) { /* stockage plein : le choix n'est pas retenu */ }
        reussite((await demander({...corps, boucle: boucle.checked, auto: auto.checked})).dossier, corps.suite);
      } catch (x) {
        signaler(x.message);
        for (const b of B) b.disabled = false;
      }
    }

    function reussite(dossier, suite) {
      const pied = el("div", "malo-accord__pied"), aide = el("ul");
      for (const t of [
        ...(qwen ? [] : ["La première fois, il demande en anglais si vous faites confiance au dossier. Descendez avec la flèche ↓ sur « Yes, I trust this folder », puis Entrée. « No, exit » referme l'agent."]),
        suite ? "S'il montre une liste, choisissez la conversation à reprendre avec les flèches, puis Entrée. Écrivez ensuite : « Reprends où tu t'es arrêté et termine. »"
          : "Écrivez ce que vous voulez : le but du logiciel et ce qui doit s'afficher.",
        ...(boucle.checked ? ["Il écrit ses étapes dans A_FAIRE.md et continue jusqu'à la dernière. Pour l'arrêter : Échap."] : []),
        auto.checked ? "Il attend encore votre accord avant une suppression, une installation ou une commande inhabituelle : gardez un œil sur sa fenêtre."
          : boucle.checked ? "Il attend votre accord avant une commande ou une suppression : gardez un œil sur sa fenêtre."
          : "Il demande votre accord avant d'écrire un fichier ou de lancer une commande. " + (qwen ? "Tab" : "Maj+Tab") + " : accepter les fichiers sans les valider un par un.",
        "Pour quitter : " + (qwen ? "/quit" : "/exit") + ". Laissez " + document.title + " ouverte pendant ce temps.",
      ]) aide.append(el("li", "", t));
      pied.append(action("Compris", "malo-accord__oui", fermer));
      carte.replaceChildren(el("h2", "", "L'agent s'ouvre dans une autre fenêtre"), el("p", "malo-coder__chemin", dossier), aide, pied);
      pied.firstChild.focus();
      bouton.disabled = true;
      setTimeout(() => { bouton.disabled = false; }, RELANCE);
    }

    const champ = (titre, aide, zone) => {
      const l = el("label");
      l.append(el("b", "", titre), zone, el("small", "", aide));
      return l;
    };
    const nom = el("input"), dossier = el("input"), ligne = el("div", "malo-coder__ligne");
    nom.maxLength = 60;
    nom.placeholder = "Exemple : Calcul de section";
    dossier.required = true;
    dossier.setAttribute("aria-label", "Dossier");
    const parcourir = action("Choisir…", "", async () => {
      try {
        const d = await window.pywebview.api.choisir_dossier();
        if (d) dossier.value = d;
      } catch (_) {
        signaler("La fenêtre de choix ne s'est pas ouverte. Collez l'adresse du dossier.");
      }
    });
    parcourir.hidden = !(window.pywebview && window.pywebview.api && window.pywebview.api.choisir_dossier);
    ligne.append(dossier, parcourir);
    const aCocher = (cle, titre, aide) => {
      const c = el("input"), l = el("label", "malo-coder__choix"), t = el("span");
      c.type = "checkbox";
      c.checked = localStorage.getItem(cle) === "1";
      t.append(el("b", "", titre), el("small", "", aide));
      l.append(c, t);
      return c;
    };
    const boucle = aCocher(BOUCLE, "Continuer jusqu'à ce que ce soit fini", "Il est relancé tant qu'il reste des étapes. Il écrit les fichiers du projet sans demander.");
    const auto = aCocher(AUTO, "Accepter tout seul", "Dans le dossier du projet seulement, il écrit les fichiers et lance ses programmes Python sans demander. Un programme qui veut écrire ailleurs est bloqué. Suppressions, installations et autres commandes attendent votre accord.");
    const intro = el("p", "", "Un agent crée et modifie les fichiers du dossier choisi, avec votre accord.");
    const reprise = el("div", "malo-coder__recents"), pied = el("div", "malo-accord__pied");
    reprise.hidden = true;
    const oui = el("button", "malo-accord__oui");
    oui.type = "submit";
    const libelle = () => { oui.textContent = nom.value.trim() ? "Créer et coder" : "Ouvrir et coder"; };
    nom.oninput = libelle;
    libelle();
    pied.append(action("Annuler", "", fermer), oui);
    carte.append(
      el("h2", "", "Coder un logiciel"),
      intro,
      boucle.parentElement, auto.parentElement, // avant les projets récents : un clic sur l'un d'eux lance l'agent aussitôt
      reprise,
      champ("Nom du nouveau projet", "Un dossier à ce nom est créé. Laissez vide pour ouvrir un dossier qui existe déjà.", nom),
      champ("Dossier", "Avec un nom : là où ranger le nouveau projet. Sans nom : le dossier à ouvrir.", ligne),
      erreur, pied,
    );
    carte.onsubmit = (x) => { x.preventDefault(); lancer({dossier: dossier.value, nom: nom.value}); };
    fond.append(carte);
    document.body.append(fond);
    document.addEventListener("keydown", echap);
    nom.focus();
    try {
      const e = await demander();
      if (!dossier.value) dossier.value = e.dossier;
      qwen = e.programme === "Qwen Code";
      intro.textContent = e.programme + " crée et modifie les fichiers du dossier choisi, avec votre accord. Il utilise l'IA de ce PC.";
      if (e.refus) signaler(e.refus);
      if (localStorage.getItem(AUTO) === null) auto.checked = e.accepter;
      if (e.recents.length) {
        reprise.append(el("b", "", "Reprendre un projet"));
        const suites = e.suites || [];
        for (const d of e.recents) {
          const b = action(d.split("\\").pop() || d, "", () => lancer({dossier: d, nom: "", suite: suites.includes(d)}));
          b.title = d;
          reprise.append(b);
        }
        if (suites.length) reprise.append(el("small", "", "Reprend une conversation avec l'agent. Pour en commencer une nouvelle : le dossier ci-dessous, puis « Ouvrir et coder »."));
        reprise.hidden = false;
      }
    } catch (x) { signaler(x.message); }
  }

  function installer() {
    const repere = document.getElementById("ia-dossier") || document.getElementById("sampling-btn");
    if (!repere || (repere.id !== "ia-dossier" && performance.now() < 4000)) return setTimeout(installer, 300);
    bouton = action("Coder", "", ouvrirBoite);
    bouton.id = "ia-coder";
    bouton.title = "Créer ou modifier un logiciel dans un dossier de ce PC";
    repere.after(bouton);
  }
  document.readyState === "loading" ? addEventListener("DOMContentLoaded", installer) : installer();
})();
