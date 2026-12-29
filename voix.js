// Bouton « Écouter » sous chaque réponse : lit le texte à voix haute, passage par passage, avec la voix installée sur ce PC.
(() => {
  "use strict";
  const PREMIER = 160, SUIVANTS = 420; // un premier passage court : la voix commence tout de suite
  const HAUT_PARLEUR = "M4 9v6h4l5 4V5L8 9H4zm12.5 3a4.5 4.5 0 0 0-2.5-4v8a4.5 4.5 0 0 0 2.5-4zM14 3.2v2.1a7 7 0 0 1 0 13.4v2.1a9 9 0 0 0 0-17.6z";
  const ARRET = "M6 6h12v12H6z";
  const SANS_VOIX = "pre,.st-code,.tool-call,.tool-image,.msg-error,.reply-wait,button,svg,script,style,iframe";
  let lecture = null, contexte = null;

  function dessin(trace) {
    const N = "http://www.w3.org/2000/svg", s = document.createElementNS(N, "svg"), p = document.createElementNS(N, "path");
    s.setAttribute("viewBox", "0 0 24 24");
    s.setAttribute("class", "st-icon");
    s.setAttribute("aria-hidden", "true");
    p.setAttribute("d", trace);
    p.setAttribute("fill", "currentColor");
    s.append(p);
    return s;
  }

  function montrer(bouton, etat) { // "" : au repos, "attente", "lit", ou un message d'erreur
    const actif = etat === "attente" || etat === "lit";
    bouton.replaceChildren(dessin(actif ? ARRET : HAUT_PARLEUR));
    bouton.classList.toggle("malo-ecouter--attente", etat === "attente");
    bouton.setAttribute("aria-pressed", String(actif));
    bouton.title = actif ? "Arrêter la lecture" : etat || "Écouter la réponse";
    bouton.setAttribute("aria-label", bouton.title);
  }

  // Un bloc par paragraphe, élément de liste, titre ou ligne de tableau, avec une vraie pause entre deux.
  function phrases(bulle) {
    const copie = bulle.cloneNode(true);
    for (const e of copie.querySelectorAll(SANS_VOIX)) e.remove();
    for (const e of copie.querySelectorAll("td,th")) e.append(", ");
    for (const e of copie.querySelectorAll("p,li,h1,h2,h3,h4,h5,h6,tr,br,blockquote,hr,div")) e.after("\n");
    const L = [];
    for (let bloc of copie.textContent.split("\n")) {
      bloc = bloc.replace(/\s+/g, " ").replace(/[,\s]+$/, "").trim();
      if (!/[\p{L}\p{N}]/u.test(bloc) || /^(Principaux extraits fournis à l'IA|Internet coupé) ?:/.test(bloc)) continue;
      if (!/[.!?:;…]$/.test(bloc)) bloc += ".";
      L.push(...bloc.split(/(?<=[.!?…;:])\s+(?=[\p{Lu}\p{N}«"-])/u));
    }
    return L;
  }

  function passages(bulle) {
    const P = [];
    let p = "";
    const poser = () => { if (p) P.push(p); p = ""; };
    for (let f of phrases(bulle)) {
      const place = P.length ? SUIVANTS : PREMIER;
      if (p && p.length + f.length > place) poser();
      while (f.length > SUIVANTS * 2) { // phrase interminable : coupée à une virgule ou à un espace
        const k = Math.max(f.lastIndexOf(", ", SUIVANTS), f.lastIndexOf(" ", SUIVANTS));
        const coupe = k > 0 ? k + 1 : SUIVANTS;
        P.push(f.slice(0, coupe).trim());
        f = f.slice(coupe).trim();
      }
      p += (p ? " " : "") + f;
    }
    poser();
    return P;
  }

  async function son(texte, signal) {
    const r = await fetch("voix", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({texte}), signal});
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).erreur || "La voix n'a pas fonctionné.");
    return contexte.decodeAudioData(await r.arrayBuffer());
  }

  const jouer = (x, tampon) => new Promise((fini) => {
    x.source = contexte.createBufferSource();
    x.source.buffer = tampon;
    x.source.connect(contexte.destination);
    x.source.onended = fini;
    x.source.start();
  });

  function arreter(message) {
    const x = lecture;
    lecture = null;
    if (!x) return;
    x.annuler.abort();
    try { if (x.source) x.source.stop(); } catch (_) { /* déjà fini */ }
    montrer(x.bouton, message || "");
  }

  async function lire(bouton) {
    const bulle = bouton.closest(".st-msg").querySelector(".st-bubble"), P = passages(bulle);
    if (!P.length) return montrer(bouton, "Rien à lire dans cette réponse");
    const x = lecture = {bouton, annuler: new AbortController(), source: null};
    montrer(bouton, "attente");
    try {
      contexte = contexte || new AudioContext();
      await contexte.resume();
      let prochain = son(P[0], x.annuler.signal);
      for (let i = 0; i < P.length && lecture === x; i++) {
        const tampon = await prochain;
        if (lecture !== x) return;
        prochain = i + 1 < P.length ? son(P[i + 1], x.annuler.signal) : null; // préparé pendant que l'on écoute
        if (prochain) prochain.catch(() => {});
        montrer(bouton, "lit");
        await jouer(x, tampon);
      }
      if (lecture === x) arreter();
    } catch (e) {
      if (lecture === x) arreter(e.message);
    }
  }

  function equiper() {
    for (const copier of document.querySelectorAll(".st-msg--assistant [data-msg-copy]")) {
      if (copier.parentElement.querySelector(".malo-ecouter")) continue;
      const b = document.createElement("button");
      b.type = "button";
      b.className = "st-btn st-btn--icon malo-ecouter";
      montrer(b, "");
      b.onclick = () => {
        const meme = lecture && lecture.bouton === b;
        arreter();
        if (!meme) lire(b);
      };
      copier.after(b);
    }
    if (lecture && !lecture.bouton.isConnected) arreter(); // conversation changée ou réponse effacée
  }

  let prevu = false;
  const surveiller = () => {
    equiper();
    new MutationObserver(() => {
      if (prevu) return;
      prevu = true;
      requestAnimationFrame(() => { prevu = false; equiper(); });
    }).observe(document.body, {childList: true, subtree: true});
  };
  window.maloVoix = {passages}; // pour les essais
  document.readyState === "loading" ? addEventListener("DOMContentLoaded", surveiller) : surveiller();
})();
