/* Trusted component code, authored for this app. Public SEC data enters through
 * component.data only. Never import or execute legacy/report HTML. No network,
 * component callbacks, or telemetry: inputs and exports stay in the browser. */
const KEY = 'valorador-dcf:mesa-escenarios-v1';
const LIMIT = 64000;
const nf = new Intl.NumberFormat('es-ES', {minimumFractionDigits: 1, maximumFractionDigits: 2, useGrouping: 'always'});
const finite = Number.isFinite;
const info = [
  ['margin','Margen operativo EBIT (%)',-50,100,.5,'Resultado operativo por cada 100 de ventas. Incluye depreciación.'],
  ['tax','Impuesto sobre beneficio positivo (%)',0,50,.5,'Tipo efectivo sobre beneficio antes de impuestos positivo. No se modelan activos fiscales ni créditos por pérdidas.'],
  ['capex','Capex / ventas (%)',0,50,.5,'Reinversión anual en activos productivos. Resta caja y añade activos.'],
  ['da','Depreciación y amortización / ventas (%)',0,40,.5,'Gasto sin salida de caja. Reduce los activos no monetarios.'],
  ['inventory','Inventarios / ventas (%)',0,100,1,'Saldo de existencias al cierre. Su incremento absorbe caja.'],
  ['receivables','Clientes / ventas (%)',0,100,1,'Facturas pendientes de cobrar al cierre. Su incremento absorbe caja.'],
  ['payables','Proveedores / ventas (%)',0,100,1,'Facturas pendientes de pagar al cierre. Su incremento libera caja.'],
  ['payout','Dividendo / beneficio positivo (%)',0,100,1,'Parte del beneficio positivo repartida. No se pagan dividendos en un año de pérdidas.'],
  ['per','PER terminal (veces)',1,100,.5,'Hipótesis, no cotización: precio terminal = BPA positivo × PER.'],
  ['discount','Descuento anual (%)',1,50,.5,'Rentabilidad anual exigida para traer dividendos y precio hipotético a valor presente.'],
  ['shock','Variación supuesta de tipos (puntos porcentuales)',-5,10,.25,'Se aplica solo a saldos que eliges como sensibles. No es una previsión de refinanciación.'],
  ['debtExposure','Deuda sensible que introduces (millones)',0,1e9,1,'Saldo manual. No se presupone qué deuda renegocia ni se duplican pasivos en el balance.'],
  ['cashExposed','Caja inicial sensible (%)',0,100,1,'Fracción de la caja inicial que tú supones sensible; no se deduce del 10-K o 20-F.'],
];
const fields = [
  ['sales','Ingresos'],['ebit','Resultado operativo'],['finance','Resultado no operativo'],['pbt','Beneficio antes de impuestos'],['tax','Impuesto'],['profit','Beneficio consolidado'],
  ['da','Depreciación y amortización'],['dWC','Variación de circulante'],['cfo','Caja operativa simplificada'],['capex','Compras de activos productivos'],['fcf','Caja tras capex'],['dividend','Dividendos'],
  ['startCash','Caja al inicio'],['cash','Caja al cierre'],['inv','Inventarios'],['rec','Clientes'],['fixed','Otros activos no monetarios'],['assets','Activos'],['pay','Proveedores'],['otherLiab','Otros pasivos'],['liab','Pasivos'],['equity','Patrimonio'],['check','Activos − pasivos − patrimonio'],
];
const metrics = [['sales','Ingresos'],['ebit','Resultado operativo'],['profit','Beneficio consolidado'],['cfo','Caja operativa'],['fcf','Caja tras capex'],['cash','Caja final']];
const create = (tag, txt, cls) => {const n=document.createElement(tag);if(txt!==undefined)n.textContent=String(txt);if(cls)n.className=cls;return n;};
const e = (value,d=nf) => finite(value) ? d.format(Math.abs(value)<1e-8?0:value) : 'N/D';
const m = (value,cur) => finite(value)?e(value)+' M '+cur:'N/D';
const a = (text,href) => {const x=create('a',text);if(typeof href==='string' && /^https:\/\/www\.sec\.gov\/Archives\/edgar\/data\/\d{1,10}\/\d{18}\/[a-z\d_.-]+\.html?$/i.test(href)){x.href=href;x.target='_blank';x.rel='noopener noreferrer';}return x;};
const btn = (txt,handler) => {const b=create('button',txt);b.type='button';b.addEventListener('click',handler);return b;};

export function defaults(c){
  return {growth:c.lines.map(()=>5), margin:c.ebit/c.sales*100, tax:c.tax/c.pbt*100, capex:c.capex/c.sales*100,
    da:c.da/c.sales*100, inventory:c.inventory/c.sales*100, receivables:c.receivables/c.sales*100,
    payables:c.payables/c.sales*100, payout:40, per:c.per, discount:10, shock:0, debtExposure:0, cashExposed:0};
}

export function project(c,p){
  let cash=c.cash, equity=c.equity, fixed=c.assets-c.cash-c.inventory-c.receivables;
  let inv=c.inventory, rec=c.receivables, pay=c.payables;
  const otherLiab=c.assets-c.equity-c.payables;
  let pvDiv=0;
  return Array.from({length:5},(_,i)=>{
    const year=i+1;
    const lines=c.lines.map(([,sales],j)=>sales*(1+p.growth[j]/100)**year);
    const sales=lines.reduce((sum,x)=>sum+x,0), ebit=sales*p.margin/100;
    const debtImpact=p.debtExposure*p.shock/100, cashImpact=c.cash*p.cashExposed/100*p.shock/100;
    const finance=c.pbt-c.ebit-debtImpact+cashImpact, pbt=ebit+finance, tax=Math.max(pbt,0)*p.tax/100, profit=pbt-tax;
    const da=sales*p.da/100, capex=sales*p.capex/100, nextInv=sales*p.inventory/100, nextRec=sales*p.receivables/100, nextPay=sales*p.payables/100;
    const dWC=nextInv+nextRec-nextPay-(inv+rec-pay), cfo=profit+da-dWC;
    const dividend=Math.max(profit,0)*p.payout/100, fcf=cfo-capex, startCash=cash;
    cash+=fcf-dividend;fixed+=capex-da;equity+=profit-dividend;
    inv=nextInv;rec=nextRec;pay=nextPay;
    const assets=fixed+inv+rec+cash, liab=otherLiab+pay;
    const eps=finite(c.parent)?profit*c.parent/c.shares:null, dps=finite(c.parent)?dividend*c.parent/c.shares:null;
    if(dps!==null)pvDiv+=dps/(1+p.discount/100)**year;
    const price=eps>0?eps*p.per:null, pv=price===null?null:price/(1+p.discount/100)**year+pvDiv;
    return {year,lines,sales,ebit,finance,debtImpact,cashImpact,pbt,tax,profit,da,capex,dWC,cfo,dividend,fcf,startCash,cash,fixed,inv,rec,pay,assets,liab,equity,otherLiab,
      check:assets-liab-equity,eps,dps,price,pvDiv:finite(c.parent)?pvDiv:null,pv,netMargin:sales>0?profit/sales*100:null};
  });
}

function load(){
  try {const raw=localStorage.getItem(KEY); if(raw===null)return Object.create(null); if(raw.length>LIMIT)return null;
    const object=JSON.parse(raw);if(!object||Array.isArray(object)||typeof object!=='object')return null;
    return Object.assign(Object.create(null),object);
  }catch(_){return null;}
}
function restore(c,d){
  const old=load()?.[c.id];
  if(!old||old.period!==c.period||!old.params)return {...d,growth:[...d.growth]};
  const params={...d}, candidate=old.params;
  for(const [key,,min,max] of info){
    const v=candidate[key];if(finite(v)&&v>=Math.min(min,d[key])&&v<=Math.max(max,d[key]))params[key]=v;
  }
  if(Array.isArray(candidate.growth)&&candidate.growth.length===d.growth.length&&candidate.growth.every(x=>finite(x)&&x>=-50&&x<=100))params.growth=[...candidate.growth];
  // The previous import did not offer rate exposure. Native-only assumptions are
  // stored separately below so the legacy auto-loader never changes a result.
  return params;
}
function store(c,p){
  const all=load();if(!all)return false;
  if(p){const legacy={...p,growth:[...p.growth],shock:0,exposed:0,cashExposed:0}; delete legacy.debtExposure;
    all[c.id]={period:c.period,params:legacy,savedAt:new Date().toISOString(),nativeRate:{shock:p.shock,debtExposure:p.debtExposure,cashExposed:p.cashExposed}};
  }else delete all[c.id];
  try{const serial=JSON.stringify(all);if(serial.length>LIMIT)return false;localStorage.setItem(KEY,serial);return true;}catch(_){return false;}
}
function restoreRate(c,p){
  const v=load()?.[c.id]; if(!v||v.period!==c.period||!v.nativeRate)return;
  for(const [k,,lo,hi] of info.slice(-3)){const n=v.nativeRate[k];if(finite(n)&&n>=lo&&n<=hi)p[k]=n;}
}
function table(cols,rows,label){
  const box=create('div',undefined,'table-wrap');box.tabIndex=0;box.setAttribute('role','region');box.setAttribute('aria-label',label);
  const t=create('table');const head=t.createTHead().insertRow();
  for(const c of cols){const h=create('th',c);h.scope='col';head.append(h);}
  const body=t.createTBody();
  for(const row of rows){const r=body.insertRow();row.forEach((x,i)=>{const cell=create(i?'td':'th',x);if(i===0)cell.scope='row';r.append(cell);});}
  box.append(t);return box;
}
const svgNs='http://www.w3.org/2000/svg';
function seriesGraphic(title, labels, groups){
  const frame=create('figure',undefined,'chart');const cap=create('figcaption',title);frame.append(cap);
  const points=groups.flatMap(x=>x.values.filter(finite));if(!points.length){frame.append(create('p','Sin serie compatible.'));return frame;}
  const svg=document.createElementNS(svgNs,'svg');svg.setAttribute('viewBox','0 0 680 205');svg.setAttribute('role','img');svg.setAttribute('aria-label',title);
  const lo=Math.min(0,...points),hi=Math.max(1,...points), y=(v)=>170-(v-lo)/(hi-lo)*145, x=i=>64+i*585/Math.max(labels.length-1,1);
  const s=(kind,p)=>{const q=document.createElementNS(svgNs,kind);Object.entries(p).forEach(([k,v])=>q.setAttribute(k,v));svg.append(q);return q;};
  for(let i=0;i<=4;i++){const v=lo+(hi-lo)*i/4;s('line',{x1:64,x2:649,y1:y(v),y2:y(v),stroke:'#dce5ef'});s('text',{x:57,y:y(v)+4,'text-anchor':'end',fill:'#46566b','font-size':11}).textContent=e(v,new Intl.NumberFormat('es-ES',{maximumFractionDigits:0}));}
  labels.forEach((label,i)=>s('text',{x:x(i),y:194,'text-anchor':'middle',fill:'#46566b','font-size':11}).textContent=label);
  for(const group of groups){let prev=null;group.values.forEach((v,i)=>{if(!finite(v)){prev=null;return;}if(prev)s('line',{x1:prev[0],x2:x(i),y1:prev[1],y2:y(v),stroke:group.color,'stroke-width':2.5,'stroke-dasharray':group.dash?'5 4':'none'});const dot=s('circle',{cx:x(i),cy:y(v),r:4,fill:group.color});const tooltip=document.createElementNS(svgNs,'title');tooltip.textContent=group.name+' · '+labels[i]+': '+e(v);dot.append(tooltip);prev=[x(i),y(v)];});}
  frame.append(svg);const legend=create('p',groups.map(x=>x.name).join(' · '),'small');frame.append(legend);return frame;
}
const group=(name,values,color,dash=false)=>({name,values,color,dash});
const annualFields={
  'Resultados':['revenue','gross','operating','ebitda','net'],
  'Balance':['assets','liabilities','equity','cash','debt'],
  'Flujos de caja':['operating_cash','capex','fcf'],
};
const announcements={revenue:'Ingresos',gross:'Beneficio bruto',operating:'Resultado operativo',ebitda:'EBITDA calculado',net:'Beneficio neto',
  assets:'Activos',liabilities:'Pasivos etiquetados',equity:'Patrimonio',cash:'Efectivo',debt:'Deuda total etiquetada',operating_cash:'Flujo operativo',capex:'Compras de inmovilizado material',fcf:'Flujo libre'};
const compMetric={sales:'revenue',ebit:'operating',profit:'net',cfo:'operating_cash',cash:'cash',fcf:'fcf'};

function historyTable(title,metrics,history){
  return table(['Partida',...history.map(r=>r.end+' · '+(r.currency||'N/D'))],metrics.map(k=>[announcements[k],...history.map(r=>m(finite(r[k])?r[k]/1e6:null,r.currency))]),title);
}
const reportCSS=`:root{color:#162c46;font:15px/1.55 system-ui;background:#fff}body{max-width:960px;margin:35px auto;padding:0 20px}h1{font-size:2rem;line-height:1.15}h2{font-size:1.35rem;margin-top:28px;padding-bottom:5px;border-bottom:1px solid #c9d5e3}h3{font-size:1rem}.small{color:#465c75;font-size:.9rem}.table-wrap{overflow:auto}table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:7px 10px;border:1px solid #dce5ef}th{background:#f0f5fb}td{white-space:nowrap}a{color:#124c9a}figure{margin:12px 0}svg{display:block;width:100%;height:auto}@media print{body{padding:0;margin:0}h2,h3{break-after:avoid}figure,tr{break-inside:avoid}.table-wrap{overflow:visible}th,td{padding:4px;white-space:normal;font-size:9pt}svg{max-height:180px}}`;

export function buildReport(publicData,c,p,projections){
  const {ticker,profile,scenario,history,appendix=[]}=publicData;
  const root=create('article');const section=x=>root.append(create('h2',x));const note=x=>root.append(create('p',x,'small'));
  root.append(create('h1','Informe de análisis · '+c.name));
  note(ticker+' · CIK '+profile.cik+(profile.sic?' · '+profile.sic:'')+' · SEC EDGAR');
  note('Las cuentas y las hipótesis se muestran por separado. No se incluyen precios, consenso ni previsiones oficiales. No es asesoramiento de inversión.');
  section('1. Negocio y fuentes de ingresos');
  root.append(create('p','Actividad registrada en la SEC: '+(profile.sic||'N/D')+'. La base contiene ingresos consolidados. La descripción y los segmentos completos están en el informe oficial.'));
  root.append(a('Publicación de la base · '+scenario.latest.form+' · '+scenario.latest.end,scenario.latest.url));
  root.append(table(['Fuente de ingresos','Importe de la base'],c.lines.map(([n,v])=>[n,m(v,c.currency)]),'Ingresos'));
  section('2. Resultados, balance y flujos publicados');
  note('Ejercicios anuales independientes. EBITDA = EBIT + D&A. FCL contable = caja operativa − compras de inmovilizado material; la partida de capex del escenario puede incluir intangibles. N/D no se sustituye por una estimación.');
  for(const [title,ms] of Object.entries(annualFields)){root.append(create('h3',title));root.append(historyTable(title,ms,history.slice(0,5)));}
  const chronological=history.slice(0,5).reverse();
  root.append(seriesGraphic('Márgenes publicados (%)',chronological.map(r=>r.end.slice(0,4)),[group('EBIT',chronological.map(r=>r.operating_margin),'#2955a1'),group('Neto',chronological.map(r=>r.net_margin),'#078353')]));
  section('3. Financiación y riesgos');
  root.append(create('p','Las cifras de caja, pasivos y deuda no son equivalentes. El escenario conserva la deuda y los arrendamientos dentro de otros pasivos. Consulta las notas de financiación, vencimientos y factores de riesgo en las cuentas.'));
  root.append(a('Informe anual oficial · '+scenario.annual.end,scenario.annual.url));
  if(profile.docs?.length){root.append(create('h3','Presentaciones recientes de la SEC'));const list=create('ul');for(const f of profile.docs){const li=create('li');li.append(a(f.form+' · '+f.filed,f.url));list.append(li);}root.append(list);}
  section('4. Hipótesis y proyección de cinco años');
  root.append(table(['Hipótesis','Valor'],[['Crecimiento anual por línea',p.growth.map(x=>e(x)+' %').join(' · ')],...info.map(([k,l])=>[l,e(p[k])])],'Hipótesis'));
  root.append(table(['Año','Ventas','Beneficio','Caja libre','Caja acumulada'],projections.map(r=>[r.year,...['sales','profit','fcf','cash'].map(k=>m(r[k],c.currency))]),'Proyecciones'));
  root.append(seriesGraphic('Tu escenario: ventas y beneficio (M '+c.currency+')',projections.map(r=>'Año '+r.year),[group('Ventas',projections.map(r=>r.sales),'#2955a1'),group('Beneficio',projections.map(r=>r.profit),'#078353')]));
  const last=projections[4];
  note('Año 5: BPA '+e(last.eps)+' '+c.currency+' · precio hipotético '+e(last.price)+' '+c.currency+' · valor presente de dividendos más precio terminal '+e(last.pv)+' '+c.currency+'/acción. Un BPA no positivo no tiene PER terminal.');
  if(projections.some(x=>x.cash<0))note('El escenario muestra déficit de financiación. La caja negativa no es un saldo bancario y no se añade deuda automáticamente.');
  if(projections.some(x=>x.fixed<0))note('El escenario agota otros activos no monetarios. Revisa el capex y la amortización.');
  section('5. Fuentes, fechas y límites');
  note('Base: '+(scenario.ttm?'TTM calculado':'Ejercicio anual')+' · '+scenario.start+' a '+scenario.latest.end+' · presentado '+scenario.latest.filed+' · '+scenario.taxonomy+'.');
  for(const text of scenario.notes)note(text);
  const list=create('ul');for(const r of history.slice(0,5)){const li=create('li');li.append(a('Cierre anual '+r.end,r.url));list.append(li);}root.append(list);
  if(appendix.length){
    section('Anexo. Tablas literales de EDGAR');
    note('Ejercicio anual '+scenario.annual.end+' · '+scenario.annual.form+'. Se conservan las partidas, fechas, signos y unidades de cada tabla; no se mezclan con la base TTM ni con el escenario.');
    for(const pack of appendix){
      root.append(create('h3',pack.title),a('Ver la tabla original en EDGAR',pack.url));
      const wrap=create('div',undefined,'table-wrap');wrap.tabIndex=0;wrap.setAttribute('role','region');wrap.setAttribute('aria-label',pack.title);
      const t=create('table'), body=t.createTBody();
      for(const row of pack.rows){const tr=body.insertRow();for(const [text,kind,col,rowspan] of row){
        const cell=create(kind==='th'?'th':'td');cell.style.whiteSpace='pre-line';cell.textContent=text;
        cell.colSpan=col;cell.rowSpan=rowspan;tr.append(cell);
      }}wrap.append(t);root.append(wrap);
    }
  }
  note('Generado en este navegador. Tus hipótesis no se envían al servidor.');
  return root;
}
function makeReportDoc(node){
  const report=document.implementation.createHTMLDocument('Informe de la Mesa');report.documentElement.lang='es';
  const charset=report.createElement('meta');charset.setAttribute('charset','utf-8');report.head.prepend(charset);
  const viewport=report.createElement('meta');viewport.name='viewport';viewport.content='width=device-width, initial-scale=1';report.head.append(viewport);
  const csp=report.createElement('meta');csp.httpEquiv='Content-Security-Policy';csp.content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'";report.head.append(csp);
  const css=report.createElement('style');css.textContent=reportCSS;report.head.append(css);report.body.replaceChildren(report.importNode(node,true));return report;
}
function download(node,ticker,close){
  const html='<!doctype html>\n'+makeReportDoc(node).documentElement.outerHTML;
  const uri=URL.createObjectURL(new Blob([html],{type:'text/html;charset=utf-8'}));const link=document.createElement('a');link.href=uri;
  link.download='informe-'+String(ticker).replace(/[^A-Z0-9.-]/gi,'').slice(0,12)+'-'+close+'.html';link.click();setTimeout(()=>URL.revokeObjectURL(uri),2500);
}
function printReport(node){
  const win=window.open('','_blank');if(!win)return false;
  win.opener=null;
  const doc=makeReportDoc(node), target=win.document;
  target.documentElement.lang='es';target.head.replaceChildren(...Array.from(doc.head.childNodes).map(x=>target.importNode(x,true)));
  target.body.replaceChildren(target.importNode(node,true));win.focus();win.print();return true;
}
function controlGrid(parent,keys,pristine,params,onInput){
  const host=create('div',undefined,'fields');for(const [key,label,min,max,step,help] of info.filter(([key])=>keys.includes(key))){
    const item=create('label',label);const box=create('input');box.type='number';box.min=Math.min(pristine[key],min);box.max=Math.max(pristine[key],max);
    box.step='any';box.value=String(Number(params[key].toFixed(8)));box.inputMode='decimal';box.addEventListener('change',()=>{
      const val=box.valueAsNumber;if(finite(val)){params[key]=Math.min(Math.max(val,Number(box.min)),Number(box.max));onInput();}box.value=String(Number(params[key].toFixed(8)));
    });item.append(box,create('small',help));host.append(item);
  }parent.append(host);
}
function tabs(parent,items,defaultValue,action){
  const row=create('div',undefined,'buttons');const buttons=[];
  const chosen=(v)=>{for(const [name,b] of buttons)b.setAttribute('aria-pressed',String(name===v));action(v);};
  for(const name of items){const b=btn(name,()=>chosen(name));b.setAttribute('aria-pressed',String(name===defaultValue));buttons.push([name,b]);row.append(b);}parent.append(row);
}

export default function({parentElement,data}){
  const root=parentElement.querySelector('.scenario-root');if(!root)return;
  root.replaceChildren();const {scenario,history,ticker}=data;const c=scenario.base;if(!c)return;
  const pristine=defaults(c);let p=restore(c,pristine);restoreRate(c,p);let pane='Trayectoria', metric='sales', year=1;
  const notice=create('p','Las hipótesis se guardan en este navegador si lo permite. No se envían al servidor.','small');
  const presets=create('div',undefined,'buttons');const content=create('section');const result=create('div');
  const save=()=>{if(!store(c,p))notice.textContent='No se pudo guardar en este navegador. Los cambios se mantienen mientras esta vista siga abierta.';refresh();};
  const set=(g,margin)=>{p={...defaults(c),growth:c.lines.map(()=>g),margin:Math.max(0,pristine.margin+margin)};save();render();};
  for(const [label,g,delta] of [['Prudente · 0%',0,-2],['Base · 5%',5,0],['Expansión · 10%',10,2]])presets.append(btn(label,()=>set(g,delta)));
  presets.append(btn('Restablecer base',()=>{p=defaults(c);if(!store(c,null))notice.textContent='No se pudo borrar la copia local.';render();}));
  root.append(notice,presets);
  tabs(root,['Trayectoria','Ingresos','Costes y circulante','Tipos','Estados conectados','Valor por acción','Informe'],'Trayectoria',v=>{pane=v;render();});
  root.append(content);
  function refresh(){
    result.replaceChildren();const rows=project(c,p), last=rows[4], keyset=fields;
    if(pane==='Trayectoria'){
      const stats=create('div',undefined,'stats');for(const [label,value] of [['Ventas · año 1',rows[0].sales],['Beneficio · año 1',rows[0].profit],['Caja final · año 5',last.cash]]){const card=create('div',undefined,'stat');card.append(create('span',label),create('strong',m(value,c.currency)));stats.append(card);}result.append(stats);
      const key=compMetric[metric];const latestCompatible=history.filter(r=>r.end<c.period&&r.currency===c.currency&&r.taxonomy===scenario.taxonomy).slice(0,3).reverse();
      const h=latestCompatible.filter(r=>!r.basis?.[key]||r.basis[key]===latestCompatible.at(-1)?.basis?.[key]);
      const ref=project(c,pristine);const labels=[...h.map(r=>r.end.slice(0,4)),scenario.ttm?'Base TTM':'Base anual',...rows.map(x=>'Año '+x.year)];
      const values=h.map(r=>finite(r[key])?r[key]/1e6:null), prefix=h.map(()=>null), suffix=rows.map(()=>null);
      result.append(seriesGraphic(metrics.find(v=>v[0]===metric)[1]+' (M '+c.currency+')',labels,[group('Ejercicios publicados',[...values,scenario.ttm || (metric==='fcf' && scenario.taxonomy==='ifrs-full')?null:c[metric],...suffix],'#2955a1'),group('Tu escenario',[...prefix,c[metric],...rows.map(r=>r[metric])],'#078353'),group('Referencia: hipótesis iniciales',[...prefix,c[metric],...ref.map(r=>r[metric])],'#a26405',true)]));
      if(scenario.ttm)result.append(create('p','La base TTM se muestra como base del modelo, no como otra cuenta anual.','small'));
      result.append(table(['Año',...metrics.map(([,l])=>l)],rows.map(r=>[r.year,...metrics.map(([k])=>m(r[k],c.currency))]),'Proyección de 5 años'));
    }else if(pane==='Ingresos'){
      result.append(table(['Línea',...rows.map(r=>'Año '+r.year)],c.lines.map(([label],i)=>[label,...rows.map(r=>m(r.lines[i],c.currency))]),'Ingresos por línea'));
    }else if(pane==='Costes y circulante'){
      result.append(table(['Año','Variación de circulante','Caja operativa','Capex','Caja libre','Dividendos'],rows.map(r=>[r.year,...['dWC','cfo','capex','fcf','dividend'].map(k=>m(r[k],c.currency))]),'Circulante y caja'));
    }else if(pane==='Tipos'){
      result.append(table(['Año','Variación gasto deuda','Variación ingreso caja','Margen neto'],rows.map(r=>[r.year,m(r.debtImpact,c.currency),m(r.cashImpact,c.currency),finite(r.netMargin)?e(r.netMargin)+' %':'N/D']),'Sensibilidad de tipos'));
    }else if(pane==='Estados conectados'){
      const r=rows[year-1];for(const [title,portion] of [['Resultados',keyset.slice(0,6)],['Flujos de caja',keyset.slice(6,14)],['Balance',keyset.slice(14)]]){result.append(create('h4',title+' · año '+year),table(['Partida','Importe'],portion.map(([k,l])=>[l,m(r[k],c.currency)]),title));}
    }else if(pane==='Valor por acción'){
      result.append(table(['Concepto','Importe'],[['BPA año 5',last.eps],['Precio hipotético año 5',last.price],['Valor presente de dividendos',last.pvDiv],['Valor presente: dividendos + precio terminal',last.pv]].map(([l,v])=>[l,finite(v)?e(v)+' '+c.currency+'/acción':'N/D']),'Valor hipotético'));
    }else if(pane==='Informe'){
      const node=buildReport(data,c,p,rows);const opts=create('div',undefined,'buttons');
      opts.append(btn('Descargar informe HTML',()=>download(node,ticker,c.period)),btn('Imprimir / guardar como PDF',()=>{if(!printReport(node))result.append(create('p','Permite ventanas emergentes o descarga el HTML para imprimirlo.'));}));
      const preview=create('details');preview.append(create('summary','Vista previa del informe'),node);
      result.append(opts,preview);
    }
    if(rows.some(x=>x.cash<0))result.append(create('p','Caja negativa: falta financiación. No se añade préstamo automático.','warning'));
    if(rows.some(x=>x.fixed<0))result.append(create('p','Otros activos no monetarios se agotan. Revisa capex y amortización.','warning'));
  }
  function render(){
    content.replaceChildren();content.append(create('h3',pane));
    if(pane==='Trayectoria'||pane==='Ingresos'){
      const growth=create('div',undefined,'fields growth-fields');c.lines.forEach(([label],i)=>{const l=create('label',label+' · crecimiento anual (%)'),b=create('input');b.type='number';b.inputMode='decimal';b.min=-50;b.max=100;b.step='any';b.value=p.growth[i];b.addEventListener('change',()=>{if(finite(b.valueAsNumber)){p.growth[i]=Math.max(-50,Math.min(100,b.valueAsNumber));save();}b.value=p.growth[i];});l.append(b,create('small','Variación compuesta cada año, sobre la base publicada.'));growth.append(l);});content.append(growth);
      if(pane==='Trayectoria'){
        controlGrid(content,['margin'],pristine,p,save);const label=create('label','Métrica del gráfico');const choice=create('select');for(const [k,title] of metrics){const item=create('option',title);item.value=k;choice.append(item);}choice.value=metric;choice.addEventListener('change',()=>{metric=choice.value;refresh();});label.append(choice);content.append(label);
      }
    }
    if(pane==='Costes y circulante')controlGrid(content,['margin','tax','capex','da','inventory','receivables','payables','payout'],pristine,p,save);
    if(pane==='Tipos'){content.append(create('p','El resultado no operativo de la base se mantiene como puente. Solo se cambia por las exposiciones que tú introduzcas, sin simular renovación de deuda.' ,'small'));controlGrid(content,['shock','debtExposure','cashExposed'],pristine,p,save);}
    if(pane==='Valor por acción'){controlGrid(content,['per','discount'],pristine,p,save);content.append(create('p','Hipótesis de precio terminal y dividendos descontados. Acciones y proporción atribuible constantes. No se utiliza el precio actual.','small'));}
    if(pane==='Estados conectados'){const label=create('label','Año del escenario');const select=create('select');for(let i=1;i<=5;i++){const x=create('option','Año '+i);x.value=String(i);select.append(x);}select.value=String(year);select.addEventListener('change',()=>{year=Number(select.value);refresh();});label.append(select);content.append(label);}
    content.append(result);refresh();
  }
  render();
}
