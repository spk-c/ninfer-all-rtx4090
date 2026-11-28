"use strict";
(() => {
 const models=[{"id":"inkling-modern","name":"Inkling 2 Mini AtomicChat Modern AD-IQ3_S","repo":"SPK1337/Inkling-2-Mini-Uncensored-AD-IQ3S-Modern-NInfer-v3","file":"Inkling-2-Mini-Uncensored-AD-IQ3S-Vision-DSpark-DFlash2-ninfer-v3.ninfer","modes":["none","dspark","dflash2"],"cap":{}},{"id":"huihui","name":"Huihui Qwen3.8-27B IQ3_S","repo":"SPK1337/Huihui-Qwen3.8-27B-Uncensored-GSQ-RCO-IQ3S-Vision-DFlash2-MTP-NInfer","file":"Huihui-Qwen3.8-27B-GSQ-RCO-IQ3S-Vision-DFlash2.ninfer","modes":["none","mtp","dflash2"],"cap":{}},{"id":"swift","name":"Huihui Qwen3.8-27B Swift 1.5","repo":"SPK1337/Huihui-Qwen3.8-27B-Swift1.5-Abliterated-IQ3S-DFlash2-NInfer","file":"Huihui-Swift15-Abliterated-IQ3S-DFlash2.ninfer","modes":["none","mtp","dflash2"],"cap":{}},{"id":"qwen","name":"Qwen3.8-27B (upstream official artifact)","repo":"neroued/Qwen3.8-27B-NInfer","file":"qwen3_8_27b.ninfer","modes":["none","mtp","dflash2"],"cap":{"rk8v4":[278528,221184,131072],"rk4v4":[405504,323584,192512]}},{"id":"iq3s","name":"Qwen3.8-27B IQ3_S (upstream)","repo":"WaveCut/Qwen3.8-27B-GSQ-RCO-IQ3_S-NInfer-v3","file":"Qwen3.8-27B-GSQ-RCO-IQ3_S-ninfer-v3.ninfer","modes":["none","mtp","dflash2"],"cap":{"rk8v4":[null,413696,null]}},{"id":"bonsai2","name":"Ternary Bonsai 2 27B","repo":"WaveCut/Ternary-Bonsai-2-27B-NInfer-v3","file":"Ternary-Bonsai-2-27B-ninfer-v3.ninfer","modes":["none","mtp","dflash2"],"cap":{"rk8v4":[655360,585728,548864],"rk4v4":[958464,851968,802816]}},{"id":"ptq","name":"Ternary Bonsai 2.5 27B PTQ1_0","repo":"WaveCut/Ternary-Bonsai-2.5-27B-PTQ1_0-NInfer-v3","file":"Ternary-Bonsai-2.5-27B-PTQ1_0-ninfer-v3.ninfer","modes":["none","mtp"],"cap":{"rk8v4":[700416,634880],"rk4v4":[1019904,925696]}},{"id":"pq","name":"Ternary Bonsai 2.5 27B PQ2_0","repo":"WaveCut/Ternary-Bonsai-2.5-27B-PQ2_0-NInfer-v3","file":"Ternary-Bonsai-2.5-27B-PQ2_0-ninfer-v3.ninfer","modes":["none","mtp"],"cap":{"rk8v4":[655360,593920],"rk4v4":[958464,864256]}}];
 const $=id=>document.getElementById(id), de=document.documentElement.lang==="de", tr=(a,b)=>de?b:a;
 const kvBytes={rk4v4:17920,rk8v4:26112,int8:33792,bf16:65536};
 const modeOrder=["none","mtp","dflash2"];
 const fmt=n=>n.toLocaleString(de?"de-DE":"en-US",{maximumFractionDigits:2});
 const form=$("config-form");
 if(form){
 const model=$("model"), spec=$("spec"), draft=$("draft");
 const modern=()=>model.value==="inkling-modern";
 const defaultDraft=()=>spec.value==="mtp"||spec.value==="dspark"?3:modern()&&spec.value==="dflash2"?7:5;
 const initialModel=new URLSearchParams(location.search).get("model");
 if(models.some(m=>m.id===initialModel))model.value=initialModel;
 function modelDefaults(){
 const ink=modern(),kv=$("kv"),context=$("context"),con=$("concurrency"),yarn=$("yarn");
 for(const option of kv.options)option.disabled=ink&&option.value!=="rk8v4";
 context.max=ink?"196608":"1048576";con.max=ink?"1":"8";con.disabled=ink;kv.disabled=ink;yarn.disabled=ink;
 if(ink){kv.value="rk8v4";con.value="1";yarn.checked=false;if(Number(context.value)>196608)context.value="196608";}
 }
 function updateModes(){const m=models.find(x=>x.id===model.value);const previous=spec.value;spec.replaceChildren(...m.modes.map(v=>new Option(v==="none"?tr("None","Keine"):v.toUpperCase(),v)));spec.value=m.modes.includes(previous)?previous:m.modes.includes("mtp")?"mtp":"none";if(modern()&&!m.modes.includes(previous))spec.value="dflash2";if(previous!==spec.value||modern())draft.value=defaultDraft();$("vision").disabled=false;}
 function render(){const m=models.find(x=>x.id===model.value),ctx=Number($("context").value),con=Number($("concurrency").value),port=Number($("port").value),k=$("kv").value,mode=spec.value,d=Number(draft.value);
 draft.disabled=mode==="none";draft.max=modern()?(mode==="dspark"?"3":"7"):"15";const invalid=!form.checkValidity()||![ctx,con,port].every(Number.isInteger)||(mode!=="none"&&!Number.isInteger(d))||ctx>262144&&!$("yarn").checked;
 $("config-error").textContent=invalid?tr("Check inputs. Context over 262,144 requires explicit YaRN in this planner.","Eingaben prüfen. Mehr als 262.144 Token erfordern in diesem Planer explizit YaRN."):"";
 const start=$("start-command"),download=$("download-command");start.textContent="";download.textContent="";
 if(invalid){$("kv-estimate").textContent="";$("memory-estimate").textContent="";$("context-evidence").textContent="";return}
 const tokens=ctx*con, rounded=Math.ceil(ctx/64)*64*con, bytes=kvBytes[k]*rounded, gib=bytes/1073741824, other=$("other");
 $("kv-estimate").textContent=tr("Main KV estimate: ","Geschätzter Haupt-KV: ")+fmt(gib)+" GiB ("+fmt(rounded)+tr(" rounded tokens)"," gerundete Token)");
 const measured=other.value!==""&&other.checkValidity(),sum=gib+Number(other.value);
 $("memory-estimate").textContent=measured?tr("Planning sum: ","Planungssumme: ")+fmt(sum)+" / 24 GiB — "+(sum>24?tr("over budget","über Budget"):tr("within entered budget, not a fit guarantee","im angegebenen Budget, keine Passgarantie")):other.value!==""?tr("Enter a valid non-KV reservation between 0 and 24 GiB.","Gültigen übrigen Speicherbedarf zwischen 0 und 24 GiB eingeben."):tr("Total VRAM unknown until you enter a measured non-KV reservation.","Gesamt-VRAM unbekannt, bis der gemessene übrige Speicher eingetragen ist.");
 const cap=m.cap[k]?.[modeOrder.indexOf(mode)], exact=con===1&&!$("vision").checked&&(ctx<=262144||$("yarn").checked)&&(mode==="none"||(mode==="mtp"&&d===3)||(mode==="dflash2"&&d===5));
 $("context-evidence").textContent=modern()?tr("Existing coding runs used 196,608 configured tokens; prompt screening reached 163,047 actual tokens. No measured startup ceiling or fit guarantee.","Vorhandene Coding-Tests nutzten 196.608 konfigurierte Token; Prompt-Test mit 163.047 tatsächlichen Token. Keine gemessene Startgrenze oder Passgarantie."):cap&&exact?tr("Upstream measured startup ceiling (single request): ","Gemessene Upstream-Startgrenze (eine Anfrage): ")+fmt(cap)+" tokens — "+(ctx>cap?tr("requested context exceeds reference","Kontext überschreitet Referenz"):tr("within reference, not a guarantee","innerhalb Referenz, keine Garantie")):tr("No matched RTX 4090 startup ceiling for this selection.","Keine passende RTX-4090-Startgrenze für diese Auswahl.");
 if(modern()){
 $("kv-estimate").textContent=tr("Inkling-specific KV memory estimate unavailable; Qwen formula not applied.","Inkling-spezifische KV-Schätzung nicht verfügbar; Qwen-Formel wird nicht verwendet.");
 $("memory-estimate").textContent=tr("13.90 GiB model file; total GPU memory depends on context, vision, drafter and runtime.","13,90 GiB Modelldatei; Gesamt-VRAM hängt von Kontext, Vision, Drafter und Runtime ab.");
 }
 $("model-link").href=m.repo?"https://huggingface.co/"+m.repo:"https://github.com/spk-c/ninfer-all-rtx4090#supported-models";
 download.textContent=m.repo?"hf download "+m.repo+" "+m.file+" --local-dir .\\models":tr("# Download the exact artifact from the upstream model list into .\\models","# Exaktes Artefakt aus der Upstream-Modellliste nach .\\models laden")+"\n# "+m.file;
 const flags=[".\\ninfer-serve.exe",".\\models\\"+m.file,"--host","127.0.0.1","--port",port,"--model-id",m.id,"--max-context",ctx,"--kv-capacity",tokens,"--max-concurrency",con,"--kv-dtype",k,"--gdn-state-fp16","--spec",mode];
 if(modern()){
 flags.splice(0,flags.length,".\\ninfer-serve.exe",".\\models\\"+m.file,"--host","127.0.0.1","--port",port,"--model-id","inkling2-atomicchat-ad-iq3s-modern","--max-context",ctx,"--kv-dtype","rk8v4","--expert-residency","device","--max-concurrency","1","--prefill-chunk","2048","--structured-output","--spec",mode,"--ngram-draft-tokens","0");
 if(mode!=="none")flags.push("--draft-min-p","0.5");
 }
 if(mode!=="none")flags.push("--draft-tokens",d);if($("vision").checked)flags.push("--vision");if($("yarn").checked)flags.push("--rope-yarn");
 start.textContent=flags.join(" ");
 }
 model.addEventListener("change",()=>{modelDefaults();updateModes();render()});spec.addEventListener("change",()=>{draft.value=defaultDraft();render()});form.addEventListener("input",render);$("other").addEventListener("input",render);form.addEventListener("submit",e=>e.preventDefault());modelDefaults();updateModes();render();
 }
 const query=$("site-query");
 if(query){let pages;let generation=0;
 async function load(){if(pages)return pages;const xml=new DOMParser().parseFromString(await (await fetch("sitemap.xml")).text(),"application/xml");const urls=[...xml.querySelectorAll("loc")].map(x=>x.textContent).filter(x=>x.startsWith(location.origin+location.pathname.replace(/[^/]+$/,"")));const results=await Promise.allSettled(urls.map(async url=>{const response=await fetch(url);if(!response.ok)throw Error("page");const d=new DOMParser().parseFromString(await response.text(),"text/html");return {url,title:d.querySelector("h1")?.textContent||d.title,text:d.querySelector("main")?.textContent||"",lang:d.documentElement.lang}}));return pages=results.filter(x=>x.status==="fulfilled").map(x=>x.value);}
 async function search(){const id=++generation,q=query.value.trim().toLowerCase();$("search-results").replaceChildren();if(!q){$("search-status").textContent=tr("Enter a search term.","Suchbegriff eingeben.");return} $("search-status").textContent=tr("Reading project pages…","Projektseiten werden gelesen…");try{const data=await load();if(id!==generation)return;const terms=q.split(/\s+/);const hits=data.map(p=>{const t=(p.title+" "+p.text).toLowerCase();return {p,score:terms.every(x=>t.includes(x))?terms.reduce((n,x)=>n+(p.title.toLowerCase().includes(x)?8:1),0)+(p.lang===document.documentElement.lang?1:0):0}}).filter(x=>x.score>0).sort((a,b)=>b.score-a.score);for(const {p} of hits){const card=document.createElement("article");card.className="panel search-hit";const h=document.createElement("h3"),a=document.createElement("a");a.href=p.url;a.textContent=p.title+" ("+p.lang.toUpperCase()+")";h.append(a);const para=document.createElement("p");const at=p.text.toLowerCase().indexOf(terms[0]);para.textContent=p.text.slice(Math.max(0,at-40),Math.max(0,at-40)+180).trim()+"…";card.append(h,para);$("search-results").append(card)}$("search-status").textContent=hits.length+tr(" matches in "," Treffer in ")+data.length+tr(" loaded pages."," geladenen Seiten.");}catch{if(id===generation)$("search-status").textContent=tr("Search unavailable. Use the guide index.","Suche nicht verfügbar. Nutze die Anleitungen.");}}
 $("search-submit").addEventListener("click",search);query.addEventListener("keydown",e=>{if(e.key==="Enter"){e.preventDefault();search()}});
 }
 const catalog=$("model-filter");if(catalog){const items=[...document.querySelectorAll("main article.panel, main tbody tr")];catalog.addEventListener("input",()=>{const term=catalog.value.toLowerCase().trim();let count=0;for(const item of items){item.hidden=!item.textContent.toLowerCase().includes(term);if(!item.hidden)count++}$("filter-count").textContent=count+tr(" matches"," Treffer")})}
})();