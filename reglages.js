// Onglet Reglages : schema des disques, choix du modele, parametres.
(()=>{
const V=document.getElementById("view-reglages"); if(!V) return;
let E=null,R=null,tout=false,minuteur=0,texte="",erreur=false,etaitCharge=false,sortie=null;
const go=n=>n>=1e12?(n/1e12).toFixed(2).replace(".",",")+" To":n>=1e11?Math.round(n/1e9)+" Go":(n/1e9).toFixed(1).replace(".",",")+" Go";
const el=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e};
const TYPE={NVMe:"SSD NVMe, rapide",SATA:"SSD SATA, plus lent",USB:"Disque USB, plus lent"};
const NOM={models:"Fichiers du modèle",packs:"Experts"};
const FR={ollama:"Qwen3-VL, 4 milliards de paramètres. Tient entière sur une carte de 6 Go",qwen:"Généraliste",swift:"Variante de Qwen3.8 affinée",coder:"Spécialisé programmation",unsloth:"Qwen3.8, réglage Unsloth",gyro:"Qwen3.8 compact",nvfp4:"Qwen3.8 au format des RTX 50, très gros",qwen36:"Plus petit, laisse de la mémoire au PC",ornith:"Petit modèle","hy4-flash":"Tencent, gros","inkling-2-mini":"Petit, tient presque sur la carte","ling-3.2-air":"Gros, lu en partie sur le SSD",nemochonk:"Mistral, taille moyenne","qwen4-35b-a3b":"Qwen4, taille moyenne",glimmer:"Meta, petit",deepseek41:"Trop gros pour ce PC"};
const estRapide=f=>f==="ollama";
// Longueur retenue la plus proche que ce modèle accepte.
const adapter=(m,avant)=>{const c=(m.contextes||[]).map(x=>x/1024),v=parseInt(R.contexte);if(estRapide(m.famille)){R.contexte="8k";R.extraits=Math.min(R.extraits,6);R.alerte_ram=4}else if(c.length&&!c.includes(v))R.contexte=(c.includes(32)?32:Math.min(...c))+"k";if(estRapide(avant)&&!estRapide(m.famille)){R.extraits=E.defaut.extraits;R.alerte_ram=E.flash.includes(m.famille)?Math.max(10,Math.min(60,Math.round(m.ram)+3)):9}};
const COURT=["qwen/IQ2_XS","qwen/IQ3_XXS","qwen/IQ3_S","unsloth/UD-IQ4_XS","swift/IQ3_XXS","qwen4-35b-a3b/Compact","nemochonk/GSQ-RCO-IQ3_S","qwen36/UD-Q4_K_XL","inkling-2-mini/SQ-10","inkling-2-mini/SQ-15","glimmer/GSQ-RCO-IQ3_S"];
async function appel(u,c){const r=await fetch("reglages/"+u,c===undefined?{cache:"no-store"}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(c)});const j=await r.json();if(!r.ok)throw Error(j.erreur||"Erreur");return j}
const dire=(t,e)=>{texte=t||"";erreur=!!e;pied()};
const mesPieces=()=>E.pieces.filter(p=>p.famille===R.famille&&p.modele===R.modele);
const voulu=p=>R.placement[p.cle]||p.actif;
const change=()=>JSON.stringify(norm(R))!==JSON.stringify(norm(E.reglages));
function norm(r){const o={...r,placement:{}};for(const p of E.pieces.filter(p=>p.famille===r.famille&&p.modele===r.modele))o.placement[p.cle]=(r.placement||{})[p.cle]||p.actif;return o}
async function charger(){if(!E){V.replaceChildren(el("div","rg","Lecture des disques et des modèles…"))}E=await appel("etat");R=JSON.parse(JSON.stringify(E.reglages));R.placement=R.placement||{};dessiner();suivre()}
function deplacer(cle,l){const d=E.disques.find(d=>d.lettre===l),p=E.pieces.find(p=>p.cle===cle);if(!d||!p||!d.eligible)return;
  if(l!==p.actif&&!p.copies.includes(l)&&d.libre<p.taille+d.marge)return dire(`Pas assez de place sur ${l}: pour ${go(p.taille)}.`,1);
  R.placement[cle]=l;texte="";dessiner()}
function dessiner(){
  const y=V.scrollTop;V.replaceChildren();const g=el("div","rg");V.append(g);
  const t=el("div","rg-tete");t.append(el("h1","","Réglages"));const a=el("button","st-btn st-btn--secondary","Actualiser");a.onclick=async()=>{dire("Lecture des disques…");try{await appel("actualiser",{});await charger();dire("")}catch(e){dire(e.message,1)}};t.append(a);g.append(t);
  // ---- schema
  const s=el("section","st-card");g.append(s);s.append(el("h2","","Où est rangé le modèle"),el("p","","Fais glisser un bloc de couleur vers un autre disque, ou choisis le disque dans les listes. Rien ne bouge avant « Appliquer »."));
  const sc=el("div","rg-schema"),D=el("div","rg-disques");s.append(sc);sc.append(D);
  for(const d of E.disques.filter(d=>d.eligible)){const c=el("div","rg-disque");c.dataset.l=d.lettre;D.append(c);
    const h=el("div","rg-l"),n=el("div","bord");n.append(el("b","",d.lettre+":  "+d.nom));const jumeau=E.disques.find(x=>x!==d&&x.numero===d.numero);n.append(el("small","","   "+(TYPE[d.type]||d.type)+(jumeau?`, même disque que ${jumeau.lettre}:`:"")));
    const z=el("div");if(d.vitesse)z.append(el("small","",(d.vitesse/1000).toFixed(1).replace(".",",")+" Go/s,  "));else{const b=el("button","rg-lien","Mesurer");b.onclick=()=>lance("mesurer",{disque:d.lettre});z.append(b)}z.append(el("small","",go(d.libre)+" libres"));h.append(n,z);c.append(h);
    const ia=mesPieces().filter(p=>p.actif===d.lettre||p.copies.includes(d.lettre)).reduce((x,p)=>x+p.taille,0),j=el("div","rg-jauge"),u=el("i"),v=el("i","ia");u.style.width=Math.max(0,(d.total-d.libre-ia)/d.total*100)+"%";v.style.width=ia/d.total*100+"%";j.append(u,v);c.append(j);
    const ps=el("div","rg-ps");for(const p of mesPieces()){if(voulu(p)===d.lettre){const b=el("div","rg-piece"+(p.genre==="models"?" lecture":"")+(p.actif===d.lettre?"":" futur"));b.dataset.cle=p.cle;b.draggable=true;b.append(el("span","",NOM[p.genre]),el("span","",go(p.taille)));b.ondragstart=e=>e.dataTransfer.setData("text/plain",p.cle);ps.append(b)}
      else if(p.actif===d.lettre)c.append(el("small","",NOM[p.genre]+" : l'original restera ici comme copie de secours"));
      else if(p.copies.includes(d.lettre)){const k=el("div","rg-copie");k.append(el("span","",`Copie de secours : ${NOM[p.genre].toLowerCase()}, ${go(p.taille)}`));const b=el("button","rg-lien rouge","Effacer");b.onclick=async()=>{if(!confirm(`Effacer définitivement la copie « ${NOM[p.genre]} » (${go(p.taille)}) du disque ${d.lettre}: ?\n\nCelle du disque ${p.actif}: reste en service.`))return;dire("Effacement…");try{await appel("effacer",{cle:p.cle,disque:d.lettre});await charger();dire("Copie effacée.")}catch(e){dire(e.message,1)}};k.append(b);c.append(k)}}
    if(ps.childElementCount)c.append(ps);
    const au=E.autres.filter(x=>x.lettre===d.lettre);if(au.length)c.append(el("small","","Aussi dessus : "+au.map(x=>x.nom+" "+go(x.taille)).join(", ")));
    if(d.eligible){c.ondragover=e=>{e.preventDefault();c.classList.add("cible")};c.ondragleave=()=>c.classList.remove("cible");c.ondrop=e=>{e.preventDefault();c.classList.remove("cible");deplacer(e.dataTransfer.getData("text/plain"),d.lettre)}}}
  if(estRapide(R.famille))D.prepend(el("small","",`La petite IA rapide reste dans le dossier de Malo-IA, sur ${E.local}:. Elle n'utilise pas les autres disques.`));
  const M=el("div","rg-mem");sc.append(M);
  const boite=(id,titre,sous,util,total)=>{const b=el("div","rg-boite");b.id=id;const h=el("div","rg-l");h.append(el("b","",titre));const x=el("small","",total?go(total-util)+" libres sur "+go(total):"");x.dataset.t=id;h.append(x);const j=el("div","rg-jauge"),i=el("i","ia");i.style.width=(total?util/total*100:0)+"%";i.dataset.j=id;j.append(i);b.append(h,j,el("small","",sous));M.append(b)};
  boite("rg-ram","Mémoire du PC",estRapide(R.famille)?"Peu utilisée par cette IA.":"Reçoit la plus grande partie des experts au démarrage.",E.ram.total-E.ram.libre,E.ram.total);
  boite("rg-gpu","Carte graphique"+(E.carte?" "+E.carte.nom:""),estRapide(R.famille)?"Garde toute l'IA et calcule les réponses.":"Garde les experts les plus utilisés et calcule les réponses.",E.carte?E.carte.utilise:0,E.carte?E.carte.total:0);
  const lg=el("div","rg-choix");for(const p of mesPieces()){const l=el("label","",NOM[p.genre]+(p.genre==="models"?" (lus aussi pendant les réponses : disque rapide conseillé)":" (lus au démarrage : règle le temps d'ouverture)")),q=el("select","st-input");for(const d of E.disques.filter(d=>d.eligible))q.append(new Option(`${d.lettre}:  ${d.nom} (${go(d.libre)} libres)`,d.lettre));q.value=voulu(p);q.onchange=()=>deplacer(p.cle,q.value);l.append(q);lg.append(l)}s.append(lg);
  // ---- modele
  const c=el("section","st-card");g.append(c);c.append(el("h2","","Modèle"),el("p","","Les modèles non installés se téléchargent sur le disque de ton choix. Leurs vitesses n'ont pas été mesurées sur ce PC."));
  const ml=el("div","rg-modeles");c.append(ml);const L=E.catalogue.filter(m=>tout||m.installe||estRapide(m.famille)||COURT.includes(m.famille+"/"+m.modele)).sort((x,y)=>y.installe-x.installe);
  for(const m of L){const r=el("div","rg-m"+(m.famille===R.famille&&m.modele===R.modele?" actif":"")),i=el("input");i.type="radio";i.name="rg-modele";i.checked=m.famille===R.famille&&m.modele===R.modele;i.disabled=!m.installe;i.setAttribute("aria-label",m.titre+" "+m.modele);i.onchange=()=>{const avant=R.famille;R.famille=m.famille;R.modele=m.modele;R.placement={};adapter(m,avant);dessiner()};
    const x=el("div");x.append(el("div","",m.titre+"  "+m.modele),el("small","",`${FR[m.famille]||""}${{"qwen/IQ2_XS":", version plus légère","qwen/IQ3_XXS":", version équilibrée","qwen/IQ3_S":", meilleure qualité mais plus lente"}[m.famille+"/"+m.modele]||""}. ${Math.round(m.telechargement)} Go ${m.installe?"sur le disque":"à télécharger"}, environ ${Math.round(m.ram)} Go de mémoire du PC${m.verdict==="fits"?"":". Lent sur ce PC"}`));if(tout)x.title=m.description;r.append(i,x);
    if(m.installe)r.append(el("small","","Installé"));else{const b=el("button","st-btn st-btn--secondary","Télécharger");b.onclick=()=>choisirDisque(m,r);r.append(b)}ml.append(r)}
  const b=el("button","rg-lien",tout?"Réduire la liste":`Voir les ${E.catalogue.length} modèles possibles`);b.onclick=()=>{tout=!tout;dessiner()};c.append(b);
  // ---- parametres
  const o=el("section","st-card");g.append(o);o.append(el("h2","","Paramètres"));const f=el("div","rg-choix");o.append(f);const fl=E.flash.includes(R.famille);
  const liste=(k,n,v,aide)=>{const l=el("label","",n),q=el("select","st-input");for(const[a,t]of v)q.append(new Option(t,a));q.value=String(R[k]);q.onchange=()=>{R[k]=typeof E.defaut[k]==="boolean"?q.value==="true":q.value;pied()};l.append(q);if(aide)l.append(el("small","",aide));return l};
  const nombre=(k,n,a,b,p,u,aide)=>{const l=el("label","",`${n} (${u})`),q=el("input","st-input");q.type="number";q.min=a;q.max=b;q.step=p;q.value=R[k];q.oninput=()=>{R[k]=q.value===""?"":Number(q.value);pied()};l.append(q);if(aide)l.append(el("small","",aide));return l};
  const cm=E.catalogue.find(m=>m.famille===R.famille&&m.modele===R.modele),ctx=[["8k","Très courte, environ 12 pages"],["16k","Courte, environ 25 pages"],["32k","Moyenne, environ 50 pages"],["64k","Longue, environ 95 pages"],["128k","Très longue, environ 190 pages"],["256k","Maximale (non essayé ici)"]].filter(x=>!cm||!cm.contextes.length||cm.contextes.includes(parseInt(x[0])*1024));
  f.append(liste("contexte","Longueur de texte retenue",ctx,"Plus c'est long, plus il faut de mémoire."),liste("reflexion","Réflexion avec un dossier",[["none","Aucune, le plus rapide"],["low","Courte"],["medium","Moyenne"],["high","Longue, plusieurs minutes possibles"]]),nombre("extraits","Extraits lus par question",4,30,1,"nombre","Pour les questions posées sur un dossier."),...(estRapide(R.famille)?[]:[liste("images","Lecture des images",[["off","Non"],["cpu","Oui"]],"Le lecteur d'images (0,9 Go) se télécharge la première fois. Demande environ 1 Go de mémoire en plus.")]));
  const dt=el("details");o.append(dt);dt.append(el("summary","","Réglages de la mémoire et du moteur"));const h=el("div","rg-choix");dt.append(h);dt.open=!!V.dataset.ouvert;dt.ontoggle=()=>V.dataset.ouvert=dt.open?"1":"";
  if(fl)h.append(liste("experts","Experts du modèle",[["ram","Gardés en mémoire du PC"],["auto","Choix du moteur"]],"« Gardés en mémoire » évite de relire le disque pendant les réponses."),nombre("marge_ram","Mémoire laissée au PC",3,24,1,"Go"),nombre("cache_conv","Mémoire des conversations",0,6000,100,"Mo","Évite de relire toute la conversation."));
  if(!estRapide(R.famille))h.append(nombre("reserve_vram","Mémoire vidéo laissée libre",0,8000,100,"Mo","0 = choix du moteur."),liste("brouillon","Accélérateur de réponse",[["auto","Automatique"],["dflash2","DFlash2"],["off","Désactivé"]]));h.append(nombre("alerte_ram","M'avertir à l'ouverture sous",4,60,1,"Go libres"),...(E.nuit?[liste("question_nuit","Demander avant d'ouvrir la nuit",[["true","Oui, priorité à : "+E.nuit],["false","Non"]])]:[]));
  const ta=el("label","","Réglages avancés du moteur, un par ligne (NOM=valeur)"),z=el("textarea","st-input");z.value=R.avance;z.spellcheck=false;z.oninput=()=>{R.avance=z.value;pied()};ta.append(z);if(!estRapide(R.famille))h.append(ta);
  const rz=el("button","rg-lien","Remettre les paramètres d'origine");rz.onclick=()=>{R={...JSON.parse(JSON.stringify(E.defaut)),famille:R.famille,modele:R.modele,placement:R.placement};const m=E.catalogue.find(m=>m.famille===R.famille&&m.modele===R.modele);if(m)adapter(m);dessiner()};o.append(rz);
  const p=el("div","rg-pied");p.id="rg-pied";p.setAttribute("role","status");g.append(p);pied();requestAnimationFrame(liens);V.scrollTop=y;
}
function liens(){const s=V.querySelector(".rg-schema");if(!s)return;s.querySelector("svg")?.remove();const N="http://www.w3.org/2000/svg",g=document.createElementNS(N,"svg"),o=s.getBoundingClientRect();
  for(const p of s.querySelectorAll(".rg-piece")){const a=p.getBoundingClientRect(),lecture=p.classList.contains("lecture");for(const id of lecture?["rg-gpu"]:["rg-ram","rg-gpu"]){const b=document.getElementById(id).getBoundingClientRect(),x1=a.right-o.left,y1=a.top+a.height/2-o.top,x2=b.left-o.left,y2=b.top+b.height*(lecture?.7:.4)-o.top,m=x2-55,q=document.createElementNS(N,"path");q.setAttribute("d",`M${x1} ${y1}C${m} ${y1} ${m} ${y2} ${x2} ${y2}`);if(lecture)q.setAttribute("class","lecture");g.append(q)}}s.append(g)}
addEventListener("resize",()=>V.hidden||liens());
function pied(){const p=document.getElementById("rg-pied");if(!p||!E)return;p.replaceChildren();p.hidden=false;const d=el("div");p.append(d);const t=E.tache,m=E.moteur;
  if(m.etat==="chargement"){d.append(el("strong","",m.message||"Redémarrage du modèle…"),el("div","","Compte une à deux minutes. La discussion est coupée pendant ce temps."));return}
  if(t.etat==="cours"){const s=(Date.now()/1000)-t.debut,pc=t.total?Math.min(100,t.fait/t.total*100):0,re=t.fait>0&&t.total&&s>5?(t.total-t.fait)/(t.fait/s):0;d.append(el("strong","",t.titre+(t.total?` : ${Math.floor(pc)} %`:"")),el("small","","  "+(t.detail||"")+(re?`, encore ${re>90?Math.round(re/60)+" min":Math.round(re)+" s"}`:"")));const j=el("div","st-progress"),b=el("div","st-progress__bar");b.style.width=pc+"%";j.append(b);d.append(j);const a=el("button","st-btn st-btn--secondary","Annuler");a.onclick=()=>appel("annuler",{});p.append(a);return}
  const ch=change();const msg=texte||(ch?"":t.etat==="erreur"||t.etat==="annule"?t.detail:m.etat==="erreur"?m.message:"");p.hidden=!ch&&!msg;
  if(msg){d.textContent=msg;if(erreur||t.etat==="erreur"||m.etat==="erreur")d.className="rg-err"}
  else if(ch){const c=mesPieces().filter(p=>!p.copies.includes(voulu(p))&&voulu(p)!==p.actif);d.textContent=c.length?`À faire : copier ${go(c.reduce((x,p)=>x+p.taille,0))}, vérifier, puis redémarrer le modèle. L'original est gardé.`:"Des changements attendent d'être appliqués."}
  else d.textContent="Tout est appliqué.";
  const a=el("button","st-btn st-btn--secondary","Annuler les changements");a.disabled=!ch;a.onclick=()=>{R=JSON.parse(JSON.stringify(E.reglages));texte="";dessiner()};const b=el("button","st-btn st-btn--primary","Appliquer");b.disabled=!ch;b.id="rg-appliquer";b.onclick=()=>lance("appliquer",R);p.append(a,b)}
async function lance(u,c){texte="";try{const r=await appel(u,c);if(u==="appliquer"&&!r.redemarrage){await charger();return dire("Réglages enregistrés.")}suivre(true)}catch(e){dire(e.message,1)}}
function choisirDisque(m,r){r.querySelector("button").remove();const w=el("div","rg-l"),q=el("select","st-input");for(const d of E.disques.filter(d=>d.eligible&&(!estRapide(m.famille)||d.lettre===E.local)))q.append(new Option(`${d.lettre}: (${go(d.libre)} libres)`,d.lettre));q.value=E.local;const b=el("button","st-btn st-btn--primary",`Télécharger ${Math.round(m.telechargement)} Go`);b.onclick=()=>lance("telecharger",{famille:m.famille,modele:m.modele,disque:q.value});w.append(q,b);r.append(w)}
async function suivre(force){clearTimeout(minuteur);if(!E)return;let av=E.tache.etat;try{const s=await appel("suivi");Object.assign(E,s);
    for(const[i,l,t]of[["rg-ram",s.ram.libre,s.ram.total],["rg-gpu",s.carte?s.carte.total-s.carte.utilise:0,s.carte?s.carte.total:0]]){const x=V.querySelector(`[data-t="${i}"]`),j=V.querySelector(`[data-j="${i}"]`);if(x&&t){x.textContent=go(l)+" libres sur "+go(t);j.style.width=(t-l)/t*100+"%"}}
    if(s.moteur.etat==="chargement")etaitCharge=true;else if(etaitCharge){etaitCharge=false;if(s.moteur.etat==="pret"){location.hash="reglages";location.reload();return}await charger();return}
    if(av==="cours"&&s.tache.etat!=="cours"&&s.moteur.etat!=="chargement"){await charger();return}
    pied()}catch(e){}
  const actif=E.tache.etat==="cours"||E.moteur.etat==="chargement";minuteur=setTimeout(suivre,actif?1000:V.hidden?8000:3000)}
new MutationObserver(()=>{if(!V.hidden){if(!E)charger().catch(e=>{V.textContent="Réglages illisibles : "+e.message});else{requestAnimationFrame(liens);suivre()}}}).observe(V,{attributes:true,attributeFilter:["hidden"]});
if(!V.hidden)charger().catch(e=>{V.textContent="Réglages illisibles : "+e.message});
})();
