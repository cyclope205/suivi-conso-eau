const fs=require('fs');const data=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
let reg={};global.window={confirm:()=>false};global.alert=()=>{};
const nodes={};const mk=()=>{const o={innerHTML:'',querySelector(sel){const id=sel.replace('#','');return o.innerHTML.includes('id="'+id+'"')?{addEventListener(){},files:[],value:''}:null},querySelectorAll:()=>[]};return o;};
global.document={createElement:()=>{let t='';return {set textContent(v){t=v},get innerHTML(){return String(t).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')}}}};
global.HTMLElement=class{attachShadow(){const self=this;this.shadowRoot={set innerHTML(v){},getElementById:(id)=>nodes[id]||(nodes[id]=mk()),querySelector:()=>null,querySelectorAll:()=>[]};return this.shadowRoot;}};
global.customElements={get:n=>reg[n],define:(n,c)=>{reg[n]=c}};
eval(fs.readFileSync(process.argv[2],'utf8'));
const el=new reg['suivi-conso-eau-card']();el.setConfig({});el._data=data;
el._hass={user:{is_admin:true}};
let ok=true;
for(const y of [2009,2010,2012,2013,2016,2017,2018]){el._year=y;el._render();const h=nodes.main.innerHTML;
 const need=['<select class="season"','comparison','Eau potable TTC','Abonnement TTC','Assainissement TTC','Redevances TTC','dont TVA','Consommation mensuelle en '+y,'Évolution par année','data-act="add"','data-act="delete-year"','Factures de '+y];
 for(const n of need) if(!h.includes(n)){ok=false;console.log('MANQUE',y,n)}
 if(/NaN|undefined/.test(h)){ok=false;console.log('NaN/undefined',y)}
 if(h.includes('preserveAspectRatio="none"')){ok=false;console.log('aspect none',y)}
}
el._year=2018;el._render();let h=nodes.main.innerHTML;
console.log('data-view:',(h.match(/data-view=/g)||[]).length,'| "sans photo":',(h.match(/sans photo/g)||[]).length,'| labels coût:',(h.match(/font-weight="700" text-anchor="middle" fill="rgb\(102,187,106\)"/g)||[]).length);
// non-admin : pas de boutons
el._hass={user:{is_admin:false}};el._render();h=nodes.main.innerHTML;
console.log('non admin boutons:',/data-act="(add|delete-year)"/.test(h)?'PRESENTS (KO)':'absents (l\'export reste ouvert en lecture)');console.log('export visible pour tous:',h.includes('data-act="export"')?'ok':'KO');
el._hass={user:{is_admin:true}};
el._data={factures:[],annuel:[],mensuel:[],total:{factures:0}};el._render();console.log('vide:',nodes.main.innerHTML.includes('Aucune facture')?'ok':'KO');
el._openAdd();let dh=nodes.dlg.innerHTML;
console.log('choix initial:',['data-mode="file"','data-mode="csv"'].every(x=>dh.includes(x))&&!dh.includes('data-mode="photo"')?'2 boutons (photos, CSV), plus de mode photo':'KO');
el._setAdd({mode:'file'});dh=nodes.dlg.innerHTML;
console.log('mode fichier:',dh.includes('id="frecto"')&&!dh.includes('capture=')&&dh.includes('Choisir la photo')&&!dh.includes('Prendre la photo')&&dh.includes('id="aback"')&&dh.includes('id="asend" disabled')?'ok (bouton Choisir la photo, sans caméra forcée, Retour, Envoyer désactivé)':'KO');
el._add.recto={name:'a.jpg'};el._add.verso={name:'b.jpg'};el._renderAdd();console.log('2 photos choisies:',/id="asend" disabled/.test(nodes.dlg.innerHTML)?'KO':'Envoyer actif');
el._add.recto=null;el._renderAdd();console.log('verso seul:',/id="asend" disabled/.test(nodes.dlg.innerHTML)?'Envoyer désactivé (ok)':'KO');
el._setAdd({mode:'csv',recto:null,verso:null});dh=nodes.dlg.innerHTML;
console.log('mode CSV:',dh.includes('id="fcsv"')&&!dh.includes('<textarea')&&!dh.includes('id="acheck"')&&dh.includes('id="asave"')&&!dh.includes('id="frecto"')?'ok (fichier seul, sans zone de texte, sans photo)':'KO');
el._add.recto={name:'a.jpg'};
el._add.mediaRecto='media-source://x';el._add.mediaVerso='media-source://y';el._add.preview={ok:true,erreurs:[],factures:[{numero:'N1',type:'reel',debut:'2026-01-01',fin:'2026-06-30',volume:10,ttc_calcule:42.65,ttc_imprime:null,lignes:[1,2,3],incoherences:[]}]};el._renderAdd();
const d=nodes.dlg.innerHTML;console.log('apercu:',d.includes('Contrôle cohérent')&&!/id="asave" disabled/.test(d)?'ok (Enregistrer actif)':'KO');
{const f=el._add.preview.factures[0];el._setAdd({mode:'csv',mediaRecto:null,mediaVerso:null,csv:'x',preview:{ok:true,erreurs:[],factures:[f,Object.assign({},f,{numero:'N2'}),Object.assign({},f,{numero:'N3'})]}});const h=nodes.dlg.innerHTML;el._setAdd({mode:'csv',mediaRecto:null,mediaVerso:null,csv:'x',preview:{ok:true,erreurs:[],factures:[],doublons:[{numero:'A1',raison:'doublon'},{numero:'A2',raison:'doublon'}],a_completer:['A1','A2']}});{const h=nodes.dlg.innerHTML;console.log('compléter:',h.includes('recevront leur date de paiement')&&h.includes('Compléter (2)')&&!/id="asave" disabled/.test(h)&&!h.includes('Aucune nouvelle facture')?'ok (Compléter (2) actif)':'KO');}
console.log('csv multi:',h.includes('id="fcsv"')&&!h.includes('<textarea')&&h.includes('Tout enregistrer (3)')&&h.includes('3 factures cohérentes')&&!/id="asave" disabled/.test(h)?'ok (sélecteur de fichier, Tout enregistrer (3))':'KO');el._setAdd({mode:'csv',mediaRecto:null,mediaVerso:null,preview:{ok:true,erreurs:[],factures:[f],doublons:[{numero:'D1',raison:'x'},{numero:'D2',raison:'y'}]}});{const h2=nodes.dlg.innerHTML;console.log('doublons ignorés:',h2.includes('2 factures déjà enregistrées, ignorées : D1, D2')&&h2.includes('1 nouvelle facture cohérente')&&!/id="asave" disabled/.test(h2)?'ok':'KO');}el._setAdd({preview:{ok:true,erreurs:[],factures:[],doublons:[{numero:'D1',raison:'x'}]}});{const h3=nodes.dlg.innerHTML;console.log('tout en doublon:',h3.includes('Aucune nouvelle facture')&&/id="asave" disabled/.test(h3)?'ok (Enregistrer désactivé)':'KO');}el._setAdd({mode:'csv',mediaRecto:null,mediaVerso:null,csv:'abc',preview:{ok:true,erreurs:[],factures:[],doublons:[{numero:'D1',raison:'x'}]}});el._backToChoice();{const h4=nodes.dlg.innerHTML;console.log('retour:',h4.includes('data-mode="csv"')&&!h4.includes('déjà enregistrée')&&!h4.includes('Aucune nouvelle')&&el._add.csv===''&&el._add.preview===null?'ok (état effacé)':'KO');}el._setAdd({mode:'csv'});el.shadowRoot=el.shadowRoot;{const h5=nodes.dlg.innerHTML;console.log('retour puis CSV:',!h5.includes('déjà enregistrée')&&h5.includes('id="fcsv"')?'ok (fenêtre vierge)':'KO');}el._setAdd({mode:'photo',mediaRecto:'r',mediaVerso:'v',preview:{ok:true,erreurs:[],factures:[f]}});}
el._add.preview={ok:false,erreurs:[],factures:[{numero:'N1',type:'reel',debut:'2026-01-01',fin:'2026-06-30',volume:10,ttc_calcule:1,ttc_imprime:2,lignes:[],incoherences:['total TTC : 2 imprimé, 1 recalculé']}]};el._renderAdd();
console.log('incohérent:',/id="asave" disabled/.test(nodes.dlg.innerHTML)?'Enregistrer désactivé (ok)':'KO');
console.log(ok?'RENDER_OK':'RENDER_KO');
el._data=data;el._hass={user:{is_admin:true}};el._year=2017;el._render();{const m=nodes.main.innerHTML;console.log('répartition 2017:',m.includes('Comment est calculé 664,63')&&m.includes('selon les dates de chaque ligne')&&m.includes('175 jour(s) sur 279')?'ok (détail par facture)':'KO');el._tab='cout';el._render();const mm=nodes.main.innerHTML;console.log('coût total:',mm.includes('Coût total')&&mm.includes('664,63 €')&&mm.includes('Payé en 2017')?'ok (onglet + tuile facturé)':'KO');console.log('payé 2017:',(nodes.main.innerHTML.match(/Payé en 2017[^<]*<[^]*?€/)||['KO'])[0].replace(/<[^>]*>/g,' ').slice(0,80));el._tab='prix';el._render();el._year=2010;el._render();console.log('année sans chevauchement:',nodes.main.innerHTML.includes('Comment est calculé')?'détail affiché':'pas de détail');el._year=2017;el._render();}
const svgs=nodes.main.innerHTML.match(/<svg[\s\S]*?<\/svg>/g);void(0,svgs[0].replace('<svg ','<svg xmlns="http://www.w3.org/2000/svg" style="background:#1c1c1c" '));
// régression : le texte lu par l'IA ne doit pas être écrasé par un rafraîchissement de la fenêtre
el._openAdd();el._add.mode='photo';el._add.mediaRecto='r';el._add.mediaVerso='v';el._setAdd({csv:'LU PAR IA',busy:false});
console.log('csv conservé après rafraîchissement:',el._add.csv==='LU PAR IA'&&nodes.dlg.innerHTML.includes('LU PAR IA')?'ok':'KO ('+el._add.csv+')');
console.log('plus de bouton Vérifier:',!nodes.dlg.innerHTML.includes('Vérifier')&&!nodes.dlg.innerHTML.includes('id="acheck"')&&nodes.dlg.innerHTML.includes('id="asave"')?'ok (Enregistrer seul)':'KO');
el._data=data;el._render();el._openExport();const hxa=nodes.dlg.innerHTML;el._hass={user:{is_admin:false}};el._openExport();const hxn=nodes.dlg.innerHTML;el._hass={user:{is_admin:true}};el._openExport();console.log('export ZIP:',hxa.includes('id="xzip"')&&!hxn.includes('id="xzip"')?'ok (case photos pour l\'administrateur seulement)':'KO');
{const hx=nodes.dlg.innerHTML;console.log('export CSV:',hx.includes('Exporter')&&hx.includes('Toutes les années')&&hx.includes('id="xgo"')&&hx.includes('id="xcancel"')&&hx.includes('id="xyear"')&&/<option value="20(10|11|12|13|17|18)">/.test(hx)&&!/NaN|undefined/.test(hx)?'ok (choix toutes les années ou une année)':'KO');}
el._setAdd({mode:'file',mediaRecto:'r',mediaVerso:'v',csv:'x',preview:{ok:false,erreurs:['D1 : doublon'],factures:[],doublons:[{numero:'D1',raison:'x'}]}});
{const hd=nodes.dlg.innerHTML;console.log('doublon photo:',hd.includes("J'ai compris")&&!/id="aok" disabled/.test(hd)&&!hd.includes('id="asave"')&&hd.includes('id="acancel"')?'ok (J\'ai compris actif, plus d\'Enregistrer, Annuler gardé)':'KO');}
el._removeUploaded=()=>Promise.resolve();el._backFromDuplicate();
Promise.resolve().then(()=>Promise.resolve()).then(()=>{console.log('Annuler sur doublon:',el._add.mode===null&&el._add.mediaRecto===null&&el._add.mediaVerso===null&&el._add.preview===null&&nodes.dlg.innerHTML.includes('data-mode="file"')?'ok (retour au choix, photos oubliées)':'KO');});
