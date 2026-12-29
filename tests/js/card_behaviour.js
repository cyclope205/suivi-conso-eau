const fs=require('fs');const data=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
let reg={};global.window={confirm:()=>false};global.alert=()=>{};
const mk=()=>({innerHTML:'',querySelector:()=>null,querySelectorAll:()=>[]});const nodes={};
global.document={createElement:()=>{let t='';return {set textContent(v){t=v},get innerHTML(){return String(t)}}}};
global.HTMLElement=class{attachShadow(){this.shadowRoot={set innerHTML(v){},getElementById:(id)=>nodes[id]||(nodes[id]=mk()),querySelector:()=>null,querySelectorAll:()=>[]};return this.shadowRoot;}};
global.customElements={get:n=>reg[n],define:(n,c)=>{reg[n]=c}};
eval(fs.readFileSync(process.argv[2],'utf8'));
(async()=>{
 const el=new reg['suivi-conso-eau-card']();el.isConnected=true;el.setConfig({entity_volume:'sensor.renomme_v',entity_cost:'sensor.renomme_c'});
 let calls=0,resolvers=[],subs=[],unsubbed=0;
 const hass={user:{is_admin:true},states:{'sensor.renomme_v':{state:'1'},'sensor.renomme_c':{state:'2'}},
  connection:{sendMessagePromise:()=>{calls++;return new Promise(r=>resolvers.push(r));},
              subscribeEvents:(cb,type)=>{subs.push({cb,type});return Promise.resolve(()=>{unsubbed++;});}}};
 el.hass=hass;                                  // 1er chargement (signature changée sur les capteurs renommés)
 console.log('capteurs renommés détectés :',calls===1?'ok':'KO ('+calls+')');
 console.log('abonnement évènement :',subs.length===1&&subs[0].type==='suivi_conso_eau_updated'?'ok':'KO');
 subs[0].cb();                                  // évènement pendant que le chargement est en cours
 console.log('pas de 2e requête simultanée :',calls===1?'ok':'KO');
 resolvers[0](data);await new Promise(r=>setTimeout(r,5));
 console.log('rechargement après le chargement en cours :',calls===2?'ok':'KO ('+calls+')');
 resolvers[1](data);await new Promise(r=>setTimeout(r,5));
 el.hass=Object.assign({},hass);                // pas de double abonnement
 console.log('un seul abonnement :',subs.length===1?'ok':'KO');
 el.disconnectedCallback();console.log('désabonnement :',unsubbed===1?'ok':'KO');
 const el2=new reg['suivi-conso-eau-card']();el2.isConnected=true;el2.setConfig({});
 const user=Object.assign({},hass,{user:{is_admin:false}});el2.hass=user;el2.hass=Object.assign({},user);el2.connectedCallback();
 console.log('aucun abonnement non-admin :',subs.length===1?'ok':'KO ('+subs.length+')');
 const leap=y=>(y%4===0&&y%100!==0)||y%400===0;
 const src=fs.readFileSync(process.argv[2],'utf8');
 console.log('formule bissextile dans la carte :',src.includes('cur.annee % 400 === 0')?'ok':'KO','| 1900:',leap(1900)?366:365,'2000:',leap(2000)?366:365,'2024:',leap(2024)?366:365);
})();
