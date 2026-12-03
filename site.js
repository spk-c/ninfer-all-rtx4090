"use strict";
(() => {
 const root=document.documentElement, top=document.querySelector(".top");
 const de=root.lang==="de", tr=(en,ger)=>de?ger:en;
 const nav=document.querySelector("nav");if(nav){for(const [href,label] of [[tr("monitor.html","monitor-de.html"),"Monitor"],[tr("configurator.html","configurator-de.html"),tr("Configurator","Konfigurator")],[tr("search.html","search-de.html"),tr("Search","Suche")]]){if(!nav.querySelector('a[href="'+href+'"]')){const a=document.createElement("a");a.href=href;a.textContent=label;nav.append(a)}}}
 if(top){const theme=document.createElement("button");theme.type="button";theme.className="theme-btn";theme.textContent=tr("Toggle theme","Design wechseln");try{const saved=localStorage.getItem("ninfer-theme");if(saved==="light"||saved==="dark")root.dataset.theme=saved}catch{};theme.addEventListener("click",()=>{root.dataset.theme=root.dataset.theme==="light"?"dark":"light";try{localStorage.setItem("ninfer-theme",root.dataset.theme)}catch{}});top.append(theme);}
 for(const pre of document.querySelectorAll("pre")){pre.tabIndex=0;pre.setAttribute("aria-label",tr("Scrollable code block","Scrollbarer Codeblock"));const wrap=document.createElement("div");wrap.className="copy-wrap";pre.before(wrap);wrap.append(pre);const btn=document.createElement("button");btn.type="button";btn.className="copy-btn";btn.textContent=tr("Copy","Kopieren");wrap.append(btn);btn.addEventListener("click",async()=>{try{await navigator.clipboard.writeText(pre.innerText);btn.textContent=tr("Copied","Kopiert")}catch{btn.textContent=tr("Select text to copy","Text zum Kopieren markieren")}setTimeout(()=>btn.textContent=tr("Copy","Kopieren"),2200)})}
 for(const table of document.querySelectorAll(".tablewrap")){table.tabIndex=0;table.setAttribute("role","region");table.setAttribute("aria-label",tr("Scrollable data table","Scrollbare Datentabelle"));}
 const api="https://api.github.com/repos/spk-c/ninfer-all-rtx4090";
 const get=async(path)=>{const key="ninfer-public:"+path;try{const c=JSON.parse(sessionStorage.getItem(key)||"null");if(c&&Date.now()-c.time<300000)return c.data}catch{};const res=await fetch(api+path,{headers:{Accept:"application/vnd.github+json"}});if(!res.ok)throw Error("GitHub unavailable");const data=await res.json();try{sessionStorage.setItem(key,JSON.stringify({time:Date.now(),data}))}catch{}return data};
 const stars=document.getElementById("star-count");if(stars)get("").then(d=>{if(Number.isInteger(d.stargazers_count))stars.textContent="· "+d.stargazers_count+tr(" stars"," Stars")}).catch(()=>{});
 const variants=document.querySelectorAll("[data-release-variant]");
 if(variants.length)get("/releases/tags/rtx4090-v0.1.10").then(r=>{
   if(r.draft||!Array.isArray(r.assets))return;
   const names=r.assets.map(a=>a.name);
   for(const cell of variants){
     const [platform,cuda]=cell.dataset.releaseVariant.split("-");
     const prefix="ninfer-"+platform+"-x64-cuda"+cuda+"-sm89-";
     const suffix=platform==="windows"?".7z.001":".tar.gz.001";
     const first=names.find(n=>n.startsWith(prefix)&&n.endsWith(suffix));
     if(first&&names.includes("SHA256SUMS-"+first.slice(0,-suffix.length)+".txt")){
       cell.textContent=platform==="windows"&&cuda==="13.4"?tr("Published · GPU smoke verified","Veröffentlicht · GPU-Kurztest"):tr("Published · GPU unverified","Veröffentlicht · nicht GPU-geprüft");
     }
   }
 }).catch(()=>{});
 const list=document.getElementById("release-list"),summary=document.getElementById("release-summary"),status=document.getElementById("release-status");
 if(list||summary)get("/releases?per_page=30").then(data=>{if(!Array.isArray(data))return;const releases=data.filter(r=>!r.draft&&/^rtx4090-v\d/.test(r.tag_name));if(!releases.length)return;const stable=releases.find(r=>!r.prerelease),pre=releases.find(r=>r.prerelease);
 if(summary)summary.textContent=tr("Live GitHub metadata: ","Live-GitHub-Daten: ")+(stable?stable.tag_name+tr(" stable"," stabil"):tr("no stable release","keine stabile Version"))+(pre?" · "+pre.tag_name+tr(" prerelease"," Vorabversion"):"")+tr(". Read exact release notes for validation scope.",". Prüfungsumfang siehe Release-Notes.");
 if(list){const frag=document.createDocumentFragment();for(const r of releases){const card=document.createElement("article");card.className="panel";const label=document.createElement("span");label.className="eyebrow";label.textContent=r.prerelease?tr("PRERELEASE","VORABVERSION"):tr("STABLE","STABIL");const h=document.createElement("h3");h.textContent=r.tag_name;const p=document.createElement("p");p.textContent=(r.published_at||"").slice(0,10)+" · "+(r.assets||[]).length+tr(" assets"," Dateien");const a=document.createElement("a");a.href="https://github.com/spk-c/ninfer-all-rtx4090/releases/tag/"+encodeURIComponent(r.tag_name);a.textContent=tr("Release notes and downloads","Release-Notes und Downloads");card.append(label,h,p,a);frag.append(card)}list.replaceChildren(frag);if(status)status.textContent=tr("Live GitHub metadata; read release notes for validation scope.","Live-GitHub-Daten; Prüfungsumfang siehe Release-Notes.")}
 }).catch(()=>{if(status)status.textContent=tr("Live metadata unavailable; showing published snapshot.","Live-Daten nicht verfügbar; veröffentlichter Stand.")});
})();