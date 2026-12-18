/* Local-only browser watchlist. A manual check discloses one public CIK to the
 * same SEC proxy as the earlier Mesa, never the list or scenario assumptions. */
const KEY='valorador-dcf:mesa-seguimiento-v1', CAP=25;
const LIMIT=8_000_000, datePattern=/^\d{4}-\d{2}-\d{2}$/;
const validDate=x=>typeof x==='string'&&datePattern.test(x)&&Number.isFinite(Date.parse(x))&&new Date(x).toISOString().slice(0,10)===x;
const validTicker=x=>typeof x==='string'&&/^[A-Z0-9][A-Z0-9.-]{0,11}$/i.test(x);
const validCik=x=>Number.isSafeInteger(x)&&x>0&&x<1e10;
const add=(tag,txt,cls)=>{const el=document.createElement(tag);if(txt!==undefined)el.textContent=String(txt);if(cls)el.className=cls;return el;};
const button=(label,fn)=>{const b=add('button',label);b.type='button';b.addEventListener('click',fn);return b;};
const text=(x,max)=>typeof x==='string'&&x.trim().length>0?x.trim().slice(0,max):null;
const today=()=>new Intl.DateTimeFormat('sv-SE',{year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());

export function safeEntry(x){
  if(!x||!validCik(x.cik)||!validTicker(x.ticker)||!text(x.name,160)||!validDate(x.addedAt))return null;
  return {cik:x.cik,ticker:x.ticker.toUpperCase(),name:text(x.name,160),addedAt:x.addedAt,lastForm:text(x.lastForm,12),
    lastFiled:validDate(x.lastFiled)?x.lastFiled:null,lastEnd:validDate(x.lastEnd)?x.lastEnd:null};
}
function sanitize(values){
  const ids=new Set(),out=[];
  if(Array.isArray(values))for(const row of values){const value=safeEntry(row);if(!value||ids.has(value.cik))continue;ids.add(value.cik);out.push(value);if(out.length>=CAP)break;}
  return out;
}
function get(){
  try{const str=localStorage.getItem(KEY);if(str===null)return [];if(str.length>64000)return null;
    const raw=JSON.parse(str);return Array.isArray(raw)?sanitize(raw):null;
  }catch(_){return null;}
}
function save(list){try{const raw=JSON.stringify(sanitize(list));localStorage.setItem(KEY,raw);return localStorage.getItem(KEY)===raw;}catch(_){return false;}}
export const isResult=(f,items)=>/^10-[KQ](\/A)?$/.test(f)||['20-F','20-F/A','40-F','40-F/A','6-K'].includes(f)||(f==='8-K'&&String(items||'').split(',').some(x=>x.trim()==='2.02'));
export function review(entry,sub){
  if(!safeEntry(entry)||Number(sub?.cik)!==entry.cik)throw Error('La SEC no devolvió el emisor seleccionado.');
  const recent=sub.filings?.recent;
  if(!Array.isArray(recent?.form)||!Array.isArray(recent?.filingDate))throw Error('El índice de la SEC no tiene el formato esperado.');
  const docs=recent.form.map((form,i)=>({form,filed:recent.filingDate[i],items:recent.items?.[i],end:recent.reportDate?.[i],acc:recent.accessionNumber?.[i],doc:recent.primaryDocument?.[i]}))
    .filter(x=>isResult(x.form,x.items)&&validDate(x.filed)).sort((a,b)=>b.filed.localeCompare(a.filed));
  const fresh=entry.lastFiled?docs.filter(x=>x.filed>entry.lastFiled):[];
  return {latest:docs[0]||null,checked:docs.length,found:fresh.length,newest:fresh.slice(0,5),first:!entry.lastFiled,archives:sub.filings.files?.length||0};
}
function official(row,f){
  const validAcc=typeof f.acc==='string'&&/^\d{10}-\d{2}-\d{6}$/.test(f.acc);
  const validDoc=typeof f.doc==='string'&&/^[a-z0-9_-][a-z0-9_.-]{0,198}\.html?$/i.test(f.doc)&&!f.doc.includes('..');
  return validAcc&&validDoc?'https://www.sec.gov/Archives/edgar/data/'+row.cik+'/'+f.acc.replaceAll('-','')+'/'+f.doc:'https://www.sec.gov/edgar/browse/?CIK='+row.cik;
}
async function sec(cik, signal){
  if(!validCik(cik))throw Error('CIK no válido');
  const uri='https://data.sec.gov/submissions/CIK'+String(cik).padStart(10,'0')+'.json';
  const targets=['https://proxy.cors.dev/'+uri,'https://api.allorigins.win/raw?url='+encodeURIComponent(uri)];
  for(const target of targets){
    if(signal.aborted)break;
    const temp=new AbortController(), cancel=()=>temp.abort(), timeout=setTimeout(cancel,10000);
    signal.addEventListener('abort',cancel,{once:true});
    try{const options={method:'GET',credentials:'omit',referrerPolicy:'no-referrer',redirect:'error',cache:'no-store',signal:temp.signal};
      const response=await fetch(target,options);if(!response.ok||!response.body)continue;
      if(Number(response.headers.get('content-length'))>LIMIT)continue;
      const reader=response.body.getReader(), decoder=new TextDecoder();let total=0, parts=[];
      for(;;){const {value,done}=await reader.read();if(done)break;total+=value.byteLength;if(total>LIMIT){await reader.cancel();throw Error('Tamaño del índice no compatible.');}parts.push(decoder.decode(value,{stream:true}));}
      parts.push(decoder.decode());const object=JSON.parse(parts.join(''));if(Number(object?.cik)===cik)return object;
    }catch(_){if(signal.aborted)break;}
    finally{clearTimeout(timeout);signal.removeEventListener('abort',cancel);}
  }
  throw Error('No se pudo leer el índice reciente de SEC EDGAR.');
}
function mark(list,cik,file){
  if(!validDate(file?.filed))return false;
  const row=list.find(x=>x.cik===cik);if(!row||row.lastFiled&&row.lastFiled>=file.filed)return false;
  row.lastFiled=file.filed;row.lastForm=text(file.form,12);row.lastEnd=validDate(file.end)?file.end:null;
  return true;
}

export default function({parentElement,data,setTriggerValue}){
  const root=parentElement.querySelector('.scenario-root');if(!root)return;
  const issuer=data?.issuer?{cik:Number(data.issuer.cik),ticker:data.issuer.ticker,name:data.issuer.title,addedAt:today()}:null;
  const checks=new Map(), ctrl=new AbortController();
  const issue=()=>{root.replaceChildren(add('p','No se pudo abrir o guardar la lista local en este navegador. No se ha sobrescrito su contenido.','warning'));};
  const render=()=>{
    const list=get();if(list===null){issue();return;}root.replaceChildren();
    if(issuer){
      const entry=safeEntry(issuer);if(!entry)return;
      const exists=list.some(row=>row.cik===entry.cik);
      if(exists&&data.seen&&mark(list,entry.cik,data.seen)&&!save(list)){issue();return;}
      root.append(button(exists?'Guardada · quitar de seguimiento':'Guardar en seguimiento',()=>{
        const current=get();if(current===null){issue();return;}
        const already=current.some(row=>row.cik===entry.cik);
        if(!already&&current.length>=CAP){root.append(add('p','La lista admite 25 empresas. Quita una antes de añadir otra.','warning'));return;}
        if(!save(already?current.filter(row=>row.cik!==entry.cik):[entry,...current])){issue();return;}render();
      }));
      return;
    }
    root.append(add('p','Solo queda guardada en este navegador. No comprueba en segundo plano, no envía alertas y no se sincroniza con tu cartera.','small'));
    if(!list.length){root.append(add('p','La lista está vacía. Abre una ficha y pulsa «Guardar en seguimiento».'));return;}
    for(const row of list){
      const card=add('article',undefined,'stat');card.append(add('strong',row.ticker+' · '+row.name));
      card.append(add('p',row.lastFiled?'Último informe visto: '+(row.lastForm||'N/D')+' · presentado '+row.lastFiled+(row.lastEnd?' · cierre '+row.lastEnd:''):'Aún no hay informe marcado como visto.','small'));
      const toolbar=add('div',undefined,'buttons');toolbar.append(button('Abrir ficha',()=>setTriggerValue('open',row.ticker)));
      const checking=checks.get(row.cik)==='pending';
      const check=button(checking?'Consultando…':'Comprobar presentaciones',async()=>{
        if(checks.get(row.cik)==='pending')return;checks.set(row.cik,'pending');render();
        try{const json=await sec(row.cik,ctrl.signal);checks.set(row.cik,review(row,json));}
        catch(err){checks.set(row.cik,{error:err.message});}
        if(!ctrl.signal.aborted)render();
      });check.disabled=checking;toolbar.append(check);
      toolbar.append(button('Quitar',()=>{const current=get();if(current===null){issue();return;}if(!save(current.filter(x=>x.cik!==row.cik))){issue();return;}checks.delete(row.cik);render();}));card.append(toolbar);
      const result=checks.get(row.cik);
      if(result?.error)card.append(add('p',result.error,'warning'));
      if(result?.latest){
        card.append(add('p',result.first?'Primera consulta: la SEC muestra '+result.latest.form+' · '+result.latest.filed+'. No se pueden identificar cambios hasta marcar un informe como visto.':result.found?`${result.found} presentaciones de resultados posteriores al ${row.lastFiled}.`:'No aparecen presentaciones nuevas desde '+row.lastFiled+'.'));
        const list=add('ul');for(const filing of result.first?[result.latest]:result.newest){const li=add('li');const link=add('a',filing.form+' · '+filing.filed);link.href=official(row,filing);link.rel='noopener noreferrer';link.target='_blank';li.append(link);list.append(li);}card.append(list);
        const filed=button('Marcar última como vista',()=>{const current=get();if(current===null){issue();return;}if(mark(current,row.cik,result.latest)&&!save(current)){issue();return;}checks.delete(row.cik);render();});
        if(!row.lastFiled||row.lastFiled<result.latest.filed)card.append(filed);
        card.append(add('p','Revisadas '+result.checked+' presentaciones de resultados del índice reciente.'+(result.found>5?' Se muestran las 5 nuevas más recientes.':'')+(result.archives?' El archivo histórico no se ha consultado.':''),'small'));
      }else if(result&&typeof result==='object'&&!result.error)card.append(add('p','Sin presentaciones de resultados en el índice reciente.'));
      root.append(card);
    }
    root.append(add('p','Al comprobar se consulta el CIK público de esa empresa en SEC EDGAR mediante el proveedor de acceso del visor. Se incluyen 10-K, 10-Q, 20-F, 40-F, 6-K, sus enmiendas cuando corresponden y 8-K con Item 2.02.','small'));
  };
  render();
  return ()=>ctrl.abort();
}
