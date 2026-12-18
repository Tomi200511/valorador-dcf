/* Históricos para lectura de cuentas. Independiente del simulador y del DCF. */
'use strict';
const MesaEstados = (() => {
  const SEC = 'https://www.sec.gov', DATA = 'https://data.sec.gov';
  const ANNUAL = new Set(['10-K','20-F','40-F']); // No 10-Q ni 10-KT; las enmiendas no sustituyen automáticamente al original.
  const accessionPattern = /^\d{10}-\d{2}-\d{6}$/;
  const fiscalDate = x => typeof x === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(x) &&
    Number.isFinite(Date.parse(x)) && new Date(x).toISOString().slice(0,10) === x;
  const days = (start,end) => (Date.parse(end)-Date.parse(start))/86400000;
  const n = x => typeof x === 'number' && Number.isFinite(x);
  const moneyUnit = /^[A-Z]{3}$/;
  const isoCik = value => /^\d{1,10}$/.test(String(value)) && Number(value)>0 ? String(Number(value)).padStart(10,'0') : null;
  const defs = {
    income: {title:'Cuenta de resultados', lines:[
      ['sales','Ingresos', 'RevenueFromContractWithCustomerExcludingAssessedTax Revenues SalesRevenueNet RevenueFromContractWithCustomerIncludingAssessedTax Revenue'],
      ['cost','Coste de ventas', 'CostOfRevenue CostOfGoodsAndServicesSold CostOfGoodsSold CostOfSales'],
      ['gross','Beneficio bruto', 'GrossProfit'], ['rd','Investigación y desarrollo', 'ResearchAndDevelopmentExpense'],
      ['sga','Comerciales, generales y administración','SellingGeneralAndAdministrativeExpense'],
      ['opCosts','Gastos operativos declarados','OperatingExpenses'], ['operating','Resultado operativo','OperatingIncomeLoss ProfitLossFromOperatingActivities'],
      ['interest','Gasto de intereses','InterestExpense InterestAndDebtExpense InterestExpenseDebt FinanceCosts'],
      ['preTax','Resultado antes de impuestos','IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments ProfitLossBeforeTax'],
      ['tax','Impuesto sobre beneficios','IncomeTaxExpenseBenefit IncomeTaxExpenseContinuingOperations'],
      ['net','Resultado neto consolidado','ProfitLoss'], ['parentNet','Resultado atribuible a la dominante','NetIncomeLoss ProfitLossAttributableToOwnersOfParent'],
      ['eps','Beneficio diluido por acción','EarningsPerShareDiluted DilutedEarningsLossPerShare','perShare'],
      ['shares','Acciones diluidas medias','WeightedAverageNumberOfDilutedSharesOutstanding AdjustedWeightedAverageShares','shares'],
    ]},
    balance: {title:'Balance',lines:[
      ['cash','Efectivo y equivalentes','CashAndCashEquivalentsAtCarryingValue CashAndCashEquivalents'],
      ['invST','Inversiones a corto plazo','ShortTermInvestments MarketableSecuritiesCurrent'],
      ['recv','Cuentas a cobrar corrientes','AccountsReceivableNetCurrent TradeAndOtherCurrentReceivables'],
      ['inventory','Existencias','InventoryNet Inventories'], ['currAssets','Activos corrientes','AssetsCurrent CurrentAssets'],
      ['ppe','Inmovilizado material neto','PropertyPlantAndEquipmentNet PropertyPlantAndEquipment'],
      ['goodwill','Fondo de comercio','Goodwill'], ['intang','Otros intangibles','IntangibleAssetsNetExcludingGoodwill IntangibleAssetsOtherThanGoodwill'],
      ['assets','Total activos','Assets'], ['pay','Cuentas a pagar corrientes','AccountsPayableCurrent TradeAndOtherCurrentPayables'],
      ['currLiab','Pasivos corrientes','LiabilitiesCurrent CurrentLiabilities'], ['shortDebt','Deuda corriente declarada','DebtCurrent CurrentBorrowings'],
      ['longDebt','Deuda a largo plazo no corriente','LongTermDebtNoncurrent NoncurrentBorrowings'],
      ['liab','Total pasivos','Liabilities'], ['retained','Beneficios retenidos','RetainedEarningsAccumulatedDeficit RetainedEarnings'],
      ['equity','Patrimonio neto consolidado','StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest Equity'],
      ['parentEquity','Patrimonio atribuible a la dominante','StockholdersEquity EquityAttributableToOwnersOfParent'],
      ['total','Total pasivos y patrimonio','LiabilitiesAndStockholdersEquity EquityAndLiabilities'],
    ]},
    cash: {title:'Flujos de caja',lines:[
      ['da','Depreciación y amortización','DepreciationDepletionAndAmortization DepreciationDepletionAndAmortizationPropertyPlantAndEquipment DepreciationAndAmortisationExpense'],
      ['sbc','Retribución en acciones','ShareBasedCompensation AdjustmentsForShareBasedPayments'],
      ['ocf','Flujo de explotación','NetCashProvidedByUsedInOperatingActivities CashFlowsFromUsedInOperatingActivities'],
      ['capex','Compras de inmovilizado material (capex)','PaymentsToAcquirePropertyPlantAndEquipment PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities'],
      ['acquisitions','Pagos por adquisiciones, netos de caja','PaymentsToAcquireBusinessesNetOfCashAcquired CashFlowsUsedInObtainingControlOfSubsidiariesOrOtherBusinessesClassifiedAsInvestingActivities'],
      ['icf','Flujo de inversión','NetCashProvidedByUsedInInvestingActivities CashFlowsFromUsedInInvestingActivities'],
      ['dividends','Dividendos pagados','PaymentsOfDividends DividendsPaidClassifiedAsFinancingActivities'],
      ['buybacks','Recompras de acciones propias','PaymentsForRepurchaseOfCommonStock PaymentsToAcquireOrRedeemEntitysShares'],
      ['debtIssue','Cobros por emisión de deuda a largo plazo','ProceedsFromIssuanceOfLongTermDebt'],
      ['debtRepay','Pagos de deuda a largo plazo','RepaymentsOfLongTermDebt'],
      ['fin','Flujo de financiación','NetCashProvidedByUsedInFinancingActivities CashFlowsFromUsedInFinancingActivities'],
      ['fx','Efecto de tipo de cambio en el efectivo','EffectOfExchangeRateOnCashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents EffectOfExchangeRateOnCashAndCashEquivalents EffectOfExchangeRateChangesOnCashAndCashEquivalents'],
      ['cashDelta','Variación del efectivo declarada','CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseIncludingExchangeRateEffect CashAndCashEquivalentsPeriodIncreaseDecrease IncreaseDecreaseInCashAndCashEquivalents'],
      ['fcf','Flujo de caja libre (calculado)',''],
    ]},
    overview:{title:'Evolución y márgenes',lines:[
      ['sales','Ingresos'],['salesYoy','Ingresos vs. ejercicio anterior','', '%'],
      ['grossMargin','Margen bruto','', '%'],['opMargin','Margen operativo','', '%'],
      ['netMargin','Margen neto','', '%'],['ocf','Flujo de explotación'],['fcf','Flujo de caja libre (calculado)'],
      ['fcfMargin','Margen de flujo de caja libre','', '%'],['assets','Total activos'],['equity','Patrimonio neto consolidado'],
    ]},
  };
  const annualTags = ['sales','gross','operating','net','parentNet','ocf','icf','fin'];
  const lines = Object.entries(defs).filter(([k])=>k!=='overview').flatMap(([k,v])=>v.lines.map(line=>[k,...line]));
  const filingRows = (tables, cik) => {
    const id = isoCik(cik); if(!id) return [];
    const found = new Map();
    for (const rows of tables) (Array.isArray(rows?.form) ? rows.form : []).forEach((form,i)=>{
      const end=rows.reportDate?.[i], filed=rows.filingDate?.[i], acc=rows.accessionNumber?.[i], doc=rows.primaryDocument?.[i];
      if(!ANNUAL.has(form) || !fiscalDate(end) || !fiscalDate(filed) || filed<end || !accessionPattern.test(acc) ||
        typeof doc!=='string' || !/^[\w][\w.-]{0,200}\.html?$/i.test(doc) || doc.includes('..')) return;
      const root=`${SEC}/Archives/edgar/data/${Number(id)}/${acc.replaceAll('-','')}/`;
      const before=found.get(end);
      if(!before || filed<before.filed) found.set(end,{end,filed,acc,form,url:root+doc,root});
    });
    return [...found.values()].sort((a,b)=>b.end.localeCompare(a.end)).slice(0,10);
  };
  function dataFor(facts, filing) {
    // Prefer the filing's taxonomy, without borrowing lines from another taxonomy.
    const preferred = filing.form==='10-K' ? ['us-gaap','ifrs-full'] : ['ifrs-full','us-gaap'];
    const available = preferred.map(taxonomy=>[taxonomy, facts?.[taxonomy]]).filter(([,tags])=>tags && typeof tags==='object');
    const scans = available.map(([taxonomy,tags])=>{
      const lookup=new Map();
      for (const [group,key,,rawTags,metricUnit] of lines) {
        const concepts=rawTags.split(' ').filter(Boolean);
        const candidates=concepts.map(tag=>{
          const found=[];
          for(const [unit,obs] of Object.entries(tags[tag]?.units || {})) {
            if(!Array.isArray(obs) || !(metricUnit==='shares' ? unit==='shares' : metricUnit==='perShare' ? /^[A-Z]{3}\/shares$/.test(unit) : moneyUnit.test(unit))) continue;
            for(const f of obs) {
              if(!f || f.accn!==filing.acc || f.form!==filing.form || (f.filed && f.filed!==filing.filed) || f.end!==filing.end || !n(f.val)) continue;
              const start=f.start;
              if(group==='balance' ? start!=null : !fiscalDate(start) || days(start,filing.end)<350 || days(start,filing.end)>380) continue;
              found.push({start:start||null, unit, val:f.val, tag});
            }
          }
          return found;
        });
        lookup.set(key,candidates);
      }
      // Count one vote per concept, not one vote per duplicate disclosure/alias.
      const scores=new Map(), balances=new Map();
      for(const key of annualTags) {
        const matches=lookup.get(key).find(c=>c.length) || [];
        for(const pair of new Set(matches.map(c=>c.start+'|'+c.unit))) scores.set(pair,(scores.get(pair)||0)+1);
      }
      for(const key of ['assets','cash','equity','parentEquity','total']) {
        const matches=lookup.get(key).find(c=>c.length) || [];
        for(const unit of new Set(matches.map(c=>c.unit))) balances.set(unit,(balances.get(unit)||0)+1);
      }
      const ordered=[...scores].sort((a,b)=>b[1]-a[1] || (balances.get(b[0].split('|')[1])||0)-(balances.get(a[0].split('|')[1])||0));
      const [winner,wscore] = ordered[0] || [], [runner,rscore] = ordered[1] || [];
      const clear = winner && (!runner || wscore!==rscore || (balances.get(winner.split('|')[1])||0)!==(balances.get(runner.split('|')[1])||0));
      const balanceRank=[...balances].sort((a,b)=>b[1]-a[1]);
      const [start,currency] = clear ? winner.split('|') : [null,balanceRank[0] && balanceRank[0][1]!==balanceRank[1]?.[1] ? balanceRank[0][0] : null];
      return {taxonomy, lookup, start, currency, score:(clear?wscore:0)+(balances.get(currency)||0)};
    });
    const detected=scans.find(s=>s.start && s.currency) || scans.find(s=>s.currency) || scans[0];
    if(!detected?.currency) return {filing, start:null, currency:null, data:{}};
    const {taxonomy,lookup,start,currency}=detected;
    const data={};
    for(const [group,key,,,metricUnit] of lines) {
      if(group!=='balance' && !start) continue;
      const unit=metricUnit==='shares' ? 'shares' : metricUnit==='perShare' ? currency+'/shares' : currency;
      for(const points of lookup.get(key)) {
        const vals=points.filter(p=>p.unit===unit && p.start===(group==='balance' ? null : start));
        if(!vals.length) continue;
        // Same concept/period/unit can contain conflicting facts. Do not pick one.
        if(new Set(vals.map(v=>v.val)).size===1) data[key]=vals[0];
        break;
      }
    }
    const v=k=>data[k]?.val;
    if(n(v('ocf')) && n(v('capex')) && v('capex')>=0) data.fcf={val:v('ocf')-v('capex'),tag:'Flujo de explotación menos compras de inmovilizado material'};
    if(v('sales')>0) for(const [key,source] of [['grossMargin','gross'],['opMargin','operating'],['netMargin',n(v('net'))?'net':'parentNet'],['fcfMargin','fcf']]) {
      if(n(v(source))) data[key]={val:100*v(source)/v('sales'),tag:data[source].tag+' / '+data.sales.tag, basis:source};
    }
    return {filing,start,currency,taxonomy,data};
  }
  function compare(raw, filings) {
    const results=filings.map(f=>dataFor(raw?.facts,f));
    results.forEach((year,i)=>{
      const previous=results[i+1];
      if(!previous || !year.start || !previous.start || year.currency!==previous.currency || year.taxonomy!==previous.taxonomy ||
        days(previous.filing.end,year.start)!==1 || days(previous.start,previous.filing.end)<350 ||
        year.data.sales?.tag!==previous.data.sales?.tag || !(previous.data.sales?.val>0) || !n(year.data.sales?.val)) return;
      year.data.salesYoy={val:100*(year.data.sales.val/previous.data.sales.val-1),tag:'Misma serie SEC, moneda y ejercicios consecutivos'};
    });
    return results;
  }
  function reportChoices(entries) {
    const suitable=entries.filter(e=>typeof e.title==='string' && /^R\d{1,4}\.html?$/i.test(e.file) &&
      e.category==='Statements' && !/parenthetical|discontinued|supplement|unconsolidated|\bnotes?\b|consolidating|separate|schedules?/.test(e.title.toLowerCase()));
    const match={
      income:/statements? of (?:consolidated )?(?:operations|(?:profit(?:\s+or\s+loss)?(?: and loss)?|loss|earnings|income|(?:(?:net|comprehensive) )?(?:income|loss) and (?:comprehensive )?(?:income|loss))\b)|income statements?|profit and loss (?:accounts?|statements?)/i,
      balance:/balance sheets?|statements? of (?:consolidated )?financial position/i,
      cash:/cash[ -]?flows?/i,
    };
    const result={};
    for(const [kind,re] of Object.entries(match)) {
      let found=suitable.filter(e=>re.test(e.title));
      if(kind==='income') {
        const dedicated=found.filter(e=>!/comprehensive/i.test(e.title));
        if(dedicated.length) found=dedicated;
      }
      const consolidated=found.filter(e=>/\bconsolidated\b/i.test(e.title));
      if(consolidated.length) found=consolidated;
      if(found.length===1) result[kind]=found[0];
    }
    return result;
  }

  return {SEC, DATA, isoCik, defs, compare, filingRows, reportChoices};
})();
if (typeof module!=='undefined' && module.exports) module.exports=MesaEstados;

if (typeof window!=='undefined') (()=>{
  const M=MesaEstados, d=document;
  const fmt=new Intl.NumberFormat('es-ES',{minimumFractionDigits:1,maximumFractionDigits:1});
  const fmtPrice=new Intl.NumberFormat('es-ES',{minimumFractionDigits:2,maximumFractionDigits:4});
  const cache=new Map(), originals=new Map();
  function keep(map,key,value,limit=5) {
    if(map.has(key)) map.delete(key);
    map.set(key,value);
    if(map.size>limit) map.delete(map.keys().next().value);
  }
  const el=(tag,text,cls)=>{const x=d.createElement(tag); if(text!=null) x.textContent=text; if(cls) x.className=cls; return x;};
  const link=(text,url)=>{const a=el('a',text); a.href=url; a.target='_blank'; a.rel='noopener noreferrer'; return a;};
  const note=(text)=>el('p',text,'eh-note');
  const abortIf=signal=>{if(signal.aborted) throw new DOMException('Cancelado','AbortError');};
  async function boundedFetch(url,signal) {
    // SEC APIs do not send CORS headers on all endpoints. Use the same public
    // transport as the rest of the Mesa only when direct EDGAR is unavailable.
    const ctrl=new AbortController();
    const stop=()=>ctrl.abort();
    signal.addEventListener('abort',stop,{once:true});
    const timeout=setTimeout(stop,10000);
    try {
      abortIf(signal);
      const response=await fetch(url,{credentials:'omit',redirect:'error',referrerPolicy:'no-referrer',signal:ctrl.signal});
      if(!response.ok) throw Error('EDGAR HTTP '+response.status);
      const reader=response.body.getReader(); const dec=new TextDecoder();
      let size=0, text='';
      while(true) {
        const {done,value}=await reader.read();
        if(done) return text+dec.decode();
        size+=value.byteLength; if(size>20e6) { await reader.cancel(); throw Error('Documento SEC demasiado grande'); }
        text+=dec.decode(value,{stream:true});
      }
    } finally {clearTimeout(timeout); signal.removeEventListener('abort',stop);}
  }
  async function fromSec(url,signal,read) {
    // The caller constructs URLs only from validated CIK/accession/file components.
    // Validate the payload before accepting either transport (some relays return 200 for error pages).
    try { return read(await boundedFetch(url,signal)); } catch(e) { abortIf(signal); }
    for(const relay of FETCH_VIAS.slice(0,2)) {
      try { return read(await boundedFetch(relay.wrap(url),signal)); } catch(e) { abortIf(signal); }
    }
    throw Error('No se pudo leer el documento oficial de la SEC');
  }
  function json(text,test) {const data=JSON.parse(text); if(!data || !test(data)) throw Error('Respuesta de la SEC incompatible'); return data;}
  async function history(id,signal,progress) {
    if(cache.has(id)) return cache.get(id);
    const sub=await fromSec(M.DATA+'/submissions/CIK'+id+'.json',signal,text=>json(text,x=>M.isoCik(x.cik)===id && Array.isArray(x.filings?.recent?.form)));
    let tables=[sub.filings.recent], filings=M.filingRows(tables,id), archiveFailed=false;
    const archives=Array.isArray(sub.filings.files) ? sub.filings.files : [];
    for(const item of archives.filter(x=>x && new RegExp('^CIK'+id+'-submissions-\\d{3}\\.json$').test(x.name)).sort((a,b)=>String(b.filingTo).localeCompare(String(a.filingTo))).slice(0,5)) {
      if(filings.length>=10) break;
      try { tables.push(await fromSec(M.DATA+'/submissions/'+item.name,signal,t=>json(t,x=>Array.isArray(x.form)))); }
      catch(e) { abortIf(signal); archiveFailed=true; break; }
      filings=M.filingRows(tables,id);
    }
    let raw=null;
    if(filings.length) {
      progress('Leyendo series comparables de la SEC…');
      try {raw=await fromSec(M.DATA+'/api/xbrl/companyfacts/CIK'+id+'.json',signal,t=>json(t,x=>M.isoCik(x.cik)===id && !!x.facts && typeof x.facts==='object'));}
      catch(e) { abortIf(signal); }
    }
    const result={filings, years:M.compare(raw,filings), factsMissing:!raw, archiveFailed};
    if(!archiveFailed && (raw || !filings.length)) keep(cache,id,result);
    return result;
  }
  function makeTable(mode,years) {
    const pane=el('div',null,'eh-scroll'); pane.tabIndex=0; pane.setAttribute('role','region'); pane.setAttribute('aria-label',M.defs[mode].title+' por ejercicio');
    const table=el('table',null,'eh-table');
    const thead=table.createTHead(), headings=thead.insertRow();
    function head(row,text,scope){const h=el('th',text); h.scope=scope; row.append(h);return h;}
    head(headings,'Partida','col');
    for(const year of years) {
      const h=head(headings,null,'col'), date=year.filing.end.split('-').reverse().join('/');
      h.append(link(date,year.filing.url),el('small',(year.currency ? 'M '+year.currency : 'Moneda N/D')+' · '+year.filing.form));
      if(year.start) h.title='Inicio del periodo: '+year.start;
    }
    const tbody=table.createTBody();
    for(const [key,label,,kind] of M.defs[mode].lines) {
      const row=tbody.insertRow(), h=head(row,label,'row');
      if(['sales','gross','operating','net','assets','liab','equity','total','ocf','icf','fin','fcf','grossMargin','opMargin','netMargin','fcfMargin'].includes(key)) row.classList.add('eh-strong');
      if(kind==='shares') h.append(el('small','millones de acciones'));
      if(kind==='perShare') h.append(el('small','moneda por acción'));
      for(const year of years) {
        const td=row.insertCell(), field=year.data[key], val=field?.val;
        if(!Number.isFinite(val)) {td.textContent='N/D'; td.className='eh-na';continue;}
        td.textContent=kind==='%' ? fmt.format(val)+' %' : kind==='perShare' ? fmtPrice.format(val) : fmt.format(val/1e6);
        td.title='SEC: '+field.tag;
      }
    }
    pane.append(table); return pane;
  }
  function chart(years) {
    const defs=[['grossMargin','Bruto','#047857'],['opMargin','Operativo','#2735a1'],['netMargin','Neto','#8b285e'],['fcfMargin','FCL','#915312']];
    const time=[...years].reverse(), all=defs.flatMap(([k])=>time.map(y=>y.data[k]?.val).filter(Number.isFinite));
    if(!all.length) return note('No hay márgenes comparables calculables con los datos de esta empresa.');
    const host=el('div',null,'eh-chart');
    host.append(el('h3','Márgenes por ejercicio'));
    const svg=(tag,attrs,text)=>{
      const x=d.createElementNS('http://www.w3.org/2000/svg',tag);
      for(const [k,v] of Object.entries(attrs)) x.setAttribute(k,String(v));
      if(text!=null) x.textContent=text; return x;
    };
    const lo=Math.min(0,...all), hi=Math.max(1,...all), span=hi-lo;
    const x=i=>63+i*(561/Math.max(1,time.length-1)), y=v=>163-138*(v-lo)/span;
    const fig=svg('svg',{viewBox:'0 0 648 193',role:'img','aria-label':'Evolución anual de márgenes. Valores en la tabla de abajo.'});
    for(const k of new Set([hi,hi/2,0,...(lo<0?[lo/2,lo]:[])])){
      fig.append(svg('line',{x1:57,x2:632,y1:y(k),y2:y(k),stroke:'#c4c8d2'}),svg('text',{x:5,y:y(k)+4,fill:'#303950','font-size':11},fmt.format(k)+' %'));
    }
    for(let i=0;i<time.length;i++) fig.append(svg('text',{x:x(i),y:183,'text-anchor':'middle','font-size':12,fill:'#303950',class:(i>0 && i<time.length-1 && i%2===1?'eh-year-alt':'')},time[i].filing.end.slice(0,4)));
    const legend=el('div',null,'eh-legend');
    for(const [key,label,color] of defs) {
      if(!time.some(t=>Number.isFinite(t.data[key]?.val))) continue;
      const swatch=el('span',label); swatch.style.borderColor=color; legend.append(swatch);
      for(const [i,t] of time.entries()) {
        const v=t.data[key]?.val; if(!Number.isFinite(v)) continue;
        const prev=time[i-1]?.data[key]?.val;
        if(Number.isFinite(prev) && (Date.parse(t.filing.end)-Date.parse(time[i-1].filing.end))/86400000<=385 && t.taxonomy===time[i-1].taxonomy && t.data[key].basis===time[i-1].data[key].basis) fig.append(svg('line',{x1:x(i-1),x2:x(i),y1:y(prev),y2:y(v),stroke:color,'stroke-width':2.5}));
        const point=svg('circle',{cx:x(i),cy:y(v),r:4,fill:color});point.append(svg('title',{},t.filing.end+' · '+label+' · '+fmt.format(v)+' %'));fig.append(point);
      }
    }
    host.append(fig,legend); return host;
  }
  function parseSummary(text) {
    // XML is parsed off-document; never insert markup from the SEC or transports.
    const xml=new DOMParser().parseFromString(text,'application/xml');
    if(xml.documentElement.localName!=='FilingSummary') throw Error('Índice XBRL no disponible');
    return M.reportChoices([...xml.querySelectorAll('MyReports > Report')].map(r=>({
      title:r.querySelector('ShortName')?.textContent?.trim()||'',
      file:r.querySelector('HtmlFileName')?.textContent?.trim()||'',
      category:r.querySelector('MenuCategory')?.textContent?.trim()||'',
    })));
  }
  function parseReport(text) {
    // The inert template has no active document or fetched resources. Return only plain text and bounded column spans.
    const t=el('template'); t.innerHTML=text;
    const table=t.content.querySelector('table.report'); if(!table) throw Error('Formato SEC no compatible');
    const rows=[];
    if(table.rows.length>500 || Array.from(table.rows).some(r=>r.cells.length>30)) throw Error('Usa el original para ver esta tabla extensa');
    for(const row of table.rows) {
      const cells=Array.from(row.cells).map(c=>{
        const clone=c.cloneNode(true);
        clone.querySelectorAll('script,style,template,table,[style*="display: none"],[hidden]').forEach(x=>x.remove());
        clone.querySelectorAll('br').forEach(x=>x.replaceWith(d.createTextNode(' · ')));
        return {value:clone.textContent.replace(/\s+/g,' ').trim(),colspan:Math.min(c.colSpan||1,30),rowspan:Math.min(c.rowSpan||1,100),header:c.tagName==='TH'};
      });
      if(cells.some(c=>c.value)) rows.push(cells);
    }
    if(!rows.length) throw Error('El estado no contiene una tabla legible');
    return rows;
  }
  function originalBlock(filings) {
    const host=el('section',null,'eh-original');
    host.append(el('h3','Estados originales de cada ejercicio'),note('Lee las partidas tal como las publicó la empresa en EDGAR, incluidas las específicas del emisor. Las columnas comparativas del documento conservan sus fechas, signos y unidades originales. No se usan para completar huecos de la tabla anterior.'));
    const form=el('div',null,'eh-actions');
    const year=el('select'), mode=el('select'), button=el('button','Ver estado original'), source=el('p'), out=el('div');
    const yearLabel=el('label','Cierre fiscal '), modeLabel=el('label','Estado ');
    button.type='button'; out.setAttribute('aria-live','polite');
    for(const f of filings) {const o=el('option',f.end+' · '+f.form); o.value=f.end; year.append(o);}
    for(const k of ['income','balance','cash']) {const o=el('option',M.defs[k].title);o.value=k;mode.append(o);}
    yearLabel.append(year); modeLabel.append(mode); form.append(yearLabel,modeLabel,button); host.append(form,source,out);
    let active=null;
    function file(){return filings.find(f=>f.end===year.value);}
    function reset(){active?.abort(); active=null; button.disabled=false; out.replaceChildren(); source.replaceChildren(link('Abrir informe anual completo en la SEC ↗',file().url));}
    year.onchange=reset; mode.onchange=reset; reset();
    button.onclick=async()=>{
      reset(); const f=file(), key=mode.value, ctl=new AbortController(), signal=ctl.signal; active=ctl;
      const cancel=setTimeout(()=>ctl.abort(),65000);
      button.disabled=true; out.textContent='Abriendo la tabla de la SEC…';
      try {
        let choices=originals.get(f.root);
        if(!choices) {choices=await fromSec(f.root+'FilingSummary.xml',signal,parseSummary); keep(originals,f.root,choices);}
        abortIf(signal); if(!host.isConnected) return;
        const picked=choices[key];
        if(!picked) {out.replaceChildren(note('N/D en la Mesa: el índice SEC no identifica este estado sin ambigüedad. Consulta el informe anual completo del ejercicio.')); return;}
        const url=f.root+picked.file; source.append(' · ',link('Abrir tabla SEC ↗',url));
        const rows=await fromSec(url,signal,parseReport);
        abortIf(signal); if(!host.isConnected) return;
        const scroller=el('div',null,'eh-scroll'), table=el('table',null,'eh-table eh-filing-table');
        scroller.tabIndex=0; scroller.setAttribute('role','region');scroller.setAttribute('aria-label',picked.title);
        const tbody=table.createTBody();
        for(const cells of rows) {
          const tr=tbody.insertRow();
          for(const [i,c] of cells.entries()) {
            const isHead=c.header||i===0, cell=el(isHead?'th':'td',c.value);
            cell.colSpan=c.colspan; cell.rowSpan=c.rowspan; if(isHead) cell.scope=c.header?'col':'row'; tr.append(cell);
          }
        }
        scroller.append(table); out.replaceChildren(el('h4',picked.title),scroller);
      } catch(e) {
        if(active===ctl && host.isConnected) out.replaceChildren(note('No se pudo leer esta tabla en la Mesa. Abre el enlace de la SEC para verla completa o vuelve a intentarlo.'));
      } finally {clearTimeout(cancel); if(active===ctl){button.disabled=false;active=null;}}
    };
    return host;
  }
  function render(host,result) {
    host.replaceChildren();
    if(!result.filings.length) {host.append(note('N/D: no se encontraron informes 10-K, 20-F o 40-F con un cierre anual verificable'+(result.archiveFailed?' en las listas que respondieron.':' para este emisor.')));return;}
    const {years,filings}=result, complete=originalBlock(filings);
    host.append(note(`${filings.length} de hasta 10 cierres anuales · datos históricos, no proyecciones${result.archiveFailed?' · no se pudo consultar todo el archivo EDGAR':''}. Años del más reciente al más antiguo; se usa el informe anual original de cada cierre, no sus revisiones posteriores.`));
    if(result.factsMissing || !years.some(y=>Object.keys(y.data).length)) host.append(note('N/D: Company Facts no devolvió partidas estándar comparables. Puedes consultar los informes originales abajo.'));
    else {
      const bar=el('div',null,'eh-actions eh-tabs'), panel=el('div');
      const btns={};
      for(const key of ['overview','income','balance','cash']) {
        const btn=el('button',M.defs[key].title); btn.type='button';btn.onclick=()=>paint(key); btns[key]=btn;bar.append(btn);
      }
      const original=el('button','Ir a los estados originales ↓','eh-direct'); original.type='button';
      original.onclick=()=>complete.scrollIntoView({block:'start'});bar.append(original);
      function paint(mode) {
        for(const [key,b] of Object.entries(btns)) b.setAttribute('aria-pressed',String(key===mode));
        panel.replaceChildren(); if(mode==='overview')panel.append(chart(years));
        panel.append(note('Desliza la tabla para ver todos los años.'),makeTable(mode,years));
        panel.append(note('Importes en millones de la moneda declarada, salvo acciones y BPA según se indica. N/D significa que no hay una partida estándar verificable para ese ejercicio. Los importes pequeños pueden redondearse; no se rellenan huecos con ceros.'));
        if(mode==='overview') panel.append(note('Márgenes = partida / ingresos del mismo informe y periodo. El margen neto usa el resultado consolidado o, si no está etiquetado, el atribuible a la dominante. FCL = flujo de explotación menos compras de inmovilizado material. La variación de ingresos exige cierres consecutivos y la misma etiqueta SEC y moneda. No se anualizan trimestres.'));
      }
      host.append(bar,panel); paint('overview');
    }
    host.append(complete,link('Fuente: SEC EDGAR y Company Facts ↗',M.SEC+'/search-filings/edgar-application-programming-interfaces'));
  }
  function attach(issuer) {
    const id=M.isoCik(issuer?.cik_str), detail=d.getElementById('detail'), filingArea=d.getElementById('market-docs');
    if(!id || !detail || !filingArea || d.getElementById('mesa-estados')) return;
    const section=el('section',null,'eh-panel'); section.id='mesa-estados';
    const title=el('h2','Estados financieros'), summary=note('Hasta diez ejercicios de la SEC. Compara resultados, balance, flujos y márgenes; consulta también las partidas de los informes originales. No cambia los supuestos del simulador.'),
      button=el('button','Cargar estados SEC'), status=el('p',null,'eh-note'), content=el('div');
    button.type='button';status.setAttribute('role','status');
    const header=el('span','CUENTAS HISTÓRICAS · SEC EDGAR','eh-kicker');
    section.append(header,title,summary,button,status,content); filingArea.before(section);
    const jump=el('button','Estados financieros ↓');jump.type='button';jump.className='eh-jump';
    jump.onclick=()=>{section.scrollIntoView({block:'start'});if(!button.hidden&&!button.disabled) button.click();};
    const heading=detail.querySelector('.equity-heading > div'); if(heading) heading.append(jump);
    button.onclick=async()=>{
      const ctl=new AbortController(), signal=ctl.signal;
      const abort=setTimeout(()=>ctl.abort(),90000);
      const observer=new MutationObserver(()=>{if(!section.isConnected) ctl.abort();});
      observer.observe(detail,{childList:true});
      button.disabled=true;status.textContent='Consultando informes anuales de la SEC…';
      try {
        const result=await history(id,signal,text=>{if(section.isConnected) status.textContent=text;});
        if(!section.isConnected) return;
        status.textContent=''; button.hidden=!!result.filings.length && !result.factsMissing && !result.archiveFailed;
        button.textContent='Reintentar datos SEC'; render(content,result);
      } catch(e) {
        if(section.isConnected) {status.textContent='No se pudo consultar a la SEC en este momento. Vuelve a intentarlo o abre EDGAR.';button.textContent='Reintentar datos SEC';content.replaceChildren(link('Abrir empresa en EDGAR ↗',M.SEC+'/edgar/browse/?CIK='+Number(id)));}
      } finally {clearTimeout(abort);observer.disconnect();button.disabled=false;}
    };
  }
  const oldSelect=select;
  select=function(issuer,...rest){const result=oldSelect.call(this,issuer,...rest);attach(issuer);return result;};
})();
