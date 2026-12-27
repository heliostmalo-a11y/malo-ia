// Demandes d'accord de l'IA avant une action du navigateur.
(() => {
  "use strict";
  const ATTENTE_CLIC = 900; // évite qu'un clic déjà parti n'accepte la demande qui vient d'apparaître
  const GRACE = 8000;
  let minuteur = null, debut = 0, boite = null, affichee = "";

  const element = (nom, classe, texte) => {
    const e = document.createElement(nom);
    if (classe) e.className = classe;
    if (texte) e.textContent = texte;
    return e;
  };

  function fermer() {
    if (boite) boite.remove();
    boite = null;
    affichee = "";
  }

  async function repondre(id, accord) {
    for (const b of boite.querySelectorAll("button")) b.disabled = true;
    try {
      await fetch("outils/reponse", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({id, accord})});
    } finally {
      fermer();
    }
  }

  function montrer(d) {
    fermer();
    affichee = d.id;
    boite = element("div", "malo-accord");
    boite.setAttribute("role", "alertdialog");
    boite.setAttribute("aria-label", d.titre);
    const carte = element("div", "malo-accord__carte");
    carte.append(element("h2", "", d.titre));
    if (d.but) carte.append(element("p", "", "L'IA dit : " + d.but));
    carte.append(element("pre", "", d.texte));
    for (const a of d.alertes) carte.append(element("p", "malo-accord__alerte", a));
    const pied = element("div", "malo-accord__pied");
    const non = element("button", "", "Refuser"), oui = element("button", "malo-accord__oui", "Accepter une fois");
    non.type = oui.type = "button";
    oui.disabled = true;
    setTimeout(() => { oui.disabled = false; }, ATTENTE_CLIC);
    non.onclick = () => repondre(d.id, false);
    oui.onclick = () => repondre(d.id, true);
    pied.append(non, oui);
    carte.append(pied);
    boite.append(carte);
    document.body.append(boite);
    non.focus();
  }

  async function suivre() {
    minuteur = null;
    let e = null;
    try { e = await (await fetch("outils/demande", {cache: "no-store"})).json(); } catch (_) { /* fenêtre en fermeture */ }
    if (e && e.demande) {
      if (e.demande.id !== affichee) montrer(e.demande);
    } else if (boite) fermer();
    if (e && e.actif) debut = Date.now();
    if (Date.now() - debut < GRACE) minuteur = setTimeout(suivre, 600);
  }

  window.maloQuestion = () => {
    debut = Date.now();
    if (!minuteur) minuteur = setTimeout(suivre, 300);
  };
  window.maloQuestion(); // une demande peut attendre déjà si la page vient d'être rechargée
})();
