// Conversation presque pleine : ses anciens messages sont résumés par l'IA, puis elle continue au même endroit.
// Tout reste affiché. Seul ce qui est envoyé à l'IA change : le résumé, puis les messages qui le suivent.
// Le résumé est rangé sur le dernier message qu'il couvre : revenir avant ce message le retire donc aussi.
// Strata n'est pas modifié : ce fichier utilise les fonctions de sa page (app.js).
(() => {
  "use strict";
  const AVERTIR = 0.55, COMPRESSER = 0.7; // le reste sert à la réponse et aux outils
  const GARDER = 0.15; // le dernier échange reste entier s'il tient dans cette part
  const PAR_TOKEN = 3.3, PAR_TOKEN_OLLAMA = 3; // caractères ; Ollama : le même compte que moteur_ollama.py
  const SUIVI = 1200;
  const QUESTION = /v1\/chat\/completions$/, DEPASSE = /exceeds the context|trop longue pour la mémoire de l'IA/i; // le moteur, ou la passerelle qui le traduit
  let bandeau = null, encours = null, mots = 0, probleme = "", masque = null;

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

  // ------------------------------------------------------------ taille

  const texteDe = (m) => typeof m.content === "string" ? m.content : (m.content || []).map((p) => p.text || "").join(" ");
  const caracteres = (liste) => liste.reduce((n, m) => n + texteDe(m).length + (m.tool_calls ? JSON.stringify(m.tool_calls).length : 0), 0);
  const ollama = () => /ollama/i.test((lastMetrics && lastMetrics.engine && lastMetrics.engine.version) || "");

  /** Tokens que l'IA doit relire : le dernier compte du moteur, corrigé de ce qui a changé depuis. */
  function tokens(liste) {
    const c = caracteres(liste);
    if (ollama()) return c / PAR_TOKEN_OLLAMA;
    const x = messages.findLast((m) => m.taille);
    if (!x) return c / PAR_TOKEN;
    const {lus, car} = x.taille;
    return c >= car ? lus + (c - car) / PAR_TOKEN : lus * c / car;
  }
  /** La dernière réponse finie a dépassé la mémoire : inutile de se fier à l'estimation. */
  const deborde = () => { const m = messages.findLast((x) => x.role === "assistant" && !(busy && busy.msg === x)); return !!(m && m.debordee); };
  const part = (liste) => health.max_context ? tokens(liste) / health.max_context : 0;

  // ------------------------------------------------------------ résumé

  const couverts = () => messages.findLastIndex((m) => m.resume) + 1; // nombre de messages remplacés par le résumé

  /** Ce que la page enverrait si la conversation était `liste`. */
  function commeSi(liste) {
    const tous = messages;
    messages = liste;
    try { return envoiPage(); } finally { messages = tous; }
  }
  let envoiPage = null;
  const paire = (r) => [
    {role: "user", content: "Résume le début de notre conversation, pour la continuer."},
    {role: "assistant", content: r.texte + (r.mentions ? "\n\n" + r.mentions : "")},
  ];
  function envoi(liste = messages) {
    const n = Math.min(couverts(), liste.length);
    return n ? [...paire(messages[n - 1].resume), ...commeSi(liste.slice(n))] : commeSi(liste);
  }

  /** Nombre de messages à résumer : tout avant la question en attente, sauf le dernier échange s'il est court. */
  function aResumer() {
    let fin = messages.length;
    if (busy) fin = messages.findLastIndex((m) => m.role === "user");
    const deja = couverts(), avant = messages.slice(0, fin).findLastIndex((m) => m.role === "user");
    if (avant > deja && part(commeSi(messages.slice(avant, fin))) < GARDER) fin = avant;
    return fin > deja ? fin : 0;
  }

  async function demanderResume(liste, signal) {
    const r = await fetch("resume", {method: "POST", headers: {"Content-Type": "application/json"}, signal,
      body: JSON.stringify({contexte: health.max_context, messages: liste.map((m) => ({role: m.role, content: texteDe(m)}))})});
    if (!r.ok) throw new Error("La préparation du résumé a échoué.");
    const {demande, mentions} = await r.json();
    // « # » : cette demande garde la même adresse, mais dossier.js n'y ajoute ni documents, ni Internet, ni actions.
    const s = await fetch("v1/chat/completions#resume", {method: "POST", headers: headers(true), signal,
      body: JSON.stringify({...demande, model: health.model})});
    if (!s.ok) throw new Error("L'IA n'a pas pu écrire le résumé.");
    const lecteur = s.body.getReader(), dec = new TextDecoder();
    let reste = "", texte = "", fini = false;
    while (!fini) {
      const {value, done} = await lecteur.read();
      if (done) break;
      const lignes = (reste + dec.decode(value, {stream: true})).split("\n");
      reste = lignes.pop();
      for (const l of lignes) {
        if (!l.startsWith("data:")) continue;
        const d = l.slice(5).trim();
        if (d === "[DONE]") { fini = true; break; }
        const j = JSON.parse(d);
        if (j.error) throw new Error("L'IA n'a pas pu écrire le résumé.");
        texte += j.choices?.[0]?.delta?.content || "";
      }
      mots = texte.trim() ? texte.trim().split(/\s+/).length : 0;
      afficher();
    }
    if (!fini || !texte.trim()) throw new Error("Le résumé a été interrompu.");
    return {texte: texte.trim(), mentions};
  }

  /** Vrai si la conversation a été compressée. Un seul résumé à la fois. */
  function compresser(signal) {
    if (encours) {
      const {arreter} = encours;
      if (signal) signal.addEventListener("abort", arreter, {once: true});
      return encours;
    }
    const n = aResumer();
    if (!n) return Promise.resolve(false);
    const dernier = messages[n - 1], liste = envoi(messages.slice(0, n)), arret = new AbortController();
    if (signal) signal.addEventListener("abort", () => arret.abort(), {once: true});
    mots = 0;
    probleme = "";
    encours = demanderResume(liste, arret.signal).then((r) => {
      if (messages[n - 1] !== dernier) return false; // conversation changée ou modifiée entre-temps
      dernier.resume = r;
      for (const m of messages) delete m.debordee;
      saveChat();
      return true;
    }).catch((x) => {
      if (!arret.signal.aborted) probleme = x.message;
      return false;
    }).finally(() => { encours = null; afficher(); });
    encours.arreter = () => arret.abort();
    afficher();
    return encours;
  }

  // ------------------------------------------------------------ question envoyée

  const estPleine = async (r) => !r.ok && DEPASSE.test(await r.clone().text().catch(() => ""));

  /** Lit le compte du moteur dans une copie de la réponse, sans retarder l'affichage. */
  async function mesurer(r, m, car) {
    try {
      const lignes = (await r.text()).split("\n").filter((l) => l.startsWith("data:") && l.includes('"usage"'));
      const u = lignes.length && JSON.parse(lignes.at(-1).slice(5)).usage;
      if (u && u.prompt_tokens) { m.taille = {lus: u.prompt_tokens, car}; m.aCompter = true; }
    } catch (_) { /* réponse arrêtée : l'estimation suffit */ }
  }

  function brancherEnvoi() {
    const suivant = window.fetch;
    window.fetch = async function (u, o) {
      if (!QUESTION.test(String((u && u.url) || u)) || !o || !o.body || !busy || !busy.msg || busy.msg.fromThinking) return suivant.call(this, u, o);
      const m = busy.msg, corps = JSON.parse(o.body);
      const refaire = () => { corps.messages = envoi(); o = {...o, body: JSON.stringify(corps)}; };
      const arret = () => { if (o.signal && o.signal.aborted) throw new DOMException("Arrêtée", "AbortError"); };
      if (encours || deborde() || part(corps.messages) >= COMPRESSER) {
        if (await compresser(o.signal)) refaire();
        arret();
      }
      let r = await suivant.call(this, u, o);
      if (await estPleine(r)) { // l'estimation était trop basse
        const fait = await compresser(o.signal);
        arret();
        if (fait) { refaire(); r = await suivant.call(this, u, o); }
      }
      if (r.ok && r.body) mesurer(r.clone(), m, caracteres(corps.messages));
      return r;
    };
  }

  // ------------------------------------------------------------ message d'erreur en français

  function enFrancais() {
    const questions = messages.slice(couverts()).filter((m) => m.role === "user").length;
    return questions > 1
      ? "La conversation est pleine : l'IA ne peut plus tout relire. Posez votre question à nouveau, la conversation sera d'abord compressée."
      : "Ce texte est trop long pour l'IA. Raccourcissez-le, ou augmentez « Longueur de texte retenue » dans Réglages.";
  }
  function traduire() {
    let change = false;
    for (const m of messages) if (m.error && DEPASSE.test(m.error)) { m.error = enFrancais(); m.debordee = true; change = true; }
    return change;
  }
  function brancherErreur() {
    const avant = toast;
    toast = (genre, titre, texte, ...r) => {
      if (DEPASSE.test(texte || "")) { traduire(); texte = enFrancais(); }
      return avant(genre, titre, texte, ...r);
    };
  }

  // ------------------------------------------------------------ affichage

  function afficher() {
    if (!bandeau) return;
    const p = deborde() ? 1 : part(envoi()), visible = !imageMode && (encours || probleme || (p >= AVERTIR && masque !== messages[0]));
    const apparait = visible && bandeau.hidden;
    bandeau.hidden = !visible;
    if (!visible) return;
    const [texte, oui, non] = bandeau.children;
    const pour = Math.min(100, Math.round(p * 100));
    const t = encours ? "Compression de la conversation en cours" + (mots ? " : " + mots + " mots écrits." : ", l'IA la relit.")
      : probleme ? probleme + " La conversation n'a pas changé."
      : "Mémoire de cette conversation remplie à " + pour + " %. " + (p >= COMPRESSER ? "Elle sera compressée à la prochaine question." : "Elle sera compressée toute seule à " + COMPRESSER * 100 + " %.");
    if (texte.textContent !== t) texte.textContent = t;
    oui.hidden = !!encours || !!busy || !aResumer();
    oui.textContent = probleme ? "Réessayer" : "Compresser maintenant";
    non.textContent = encours ? "Arrêter" : "Masquer";
    non.hidden = !!(encours && busy); // la réponse a déjà son bouton Arrêter
    if (apparait) scrollDown(); // sinon il cache la dernière ligne
  }

  /** Sous le dernier message résumé : un repère, avec le résumé à lire. */
  function repere() {
    const n = couverts(), fil = document.getElementById("chat"), ancien = fil.querySelector(".malo-resume");
    const place = n ? fil.querySelectorAll(".st-msg")[n - 1] : null;
    if (ancien && ancien.parentElement === place && ancien.resume === messages[n - 1].resume) return;
    if (ancien) ancien.remove();
    if (!place) return;
    const d = el("details", "malo-resume");
    d.resume = messages[n - 1].resume;
    d.append(el("summary", "", "Conversation compressée jusqu'ici. Voir le résumé que l'IA garde."), el("p", "", d.resume.texte));
    place.append(d);
  }

  function suivre() {
    if (chatsLoading) return;
    if (!busy) {
      let garder = false;
      for (const m of messages) if (m.aCompter) { // la réponse compte aussi : elle sera relue
        m.taille.lus += (m.text || "").length / PAR_TOKEN;
        m.taille.car = caracteres(envoi());
        delete m.aCompter;
        garder = true;
      }
      if (traduire()) { garder = true; if (!panel) renderChat(); }
      if (garder) saveChat();
      repere();
    }
    afficher();
  }

  function installer() {
    const saisie = document.getElementById("composer");
    if (!saisie) return;
    for (const f of [apiMessages, toast, saveChat, renderChat, headers]) if (typeof f !== "function") throw new Error("page inattendue");
    envoiPage = apiMessages;
    apiMessages = () => envoi();
    brancherEnvoi();
    brancherErreur();
    bandeau = el("div", "malo-plein");
    bandeau.hidden = true;
    bandeau.setAttribute("role", "status");
    bandeau.append(el("span"),
      action("Compresser maintenant", "malo-plein__oui", () => compresser()),
      action("Masquer", "", () => { if (encours) encours.arreter(); else { probleme = ""; masque = messages[0]; afficher(); } }));
    saisie.before(bandeau);
    document.addEventListener("strata-chat-change", () => { if (encours && !busy) encours.arreter(); probleme = ""; suivre(); });
    setInterval(suivre, SUIVI);
  }
  document.readyState === "loading" ? addEventListener("DOMContentLoaded", installer) : installer();
})();
