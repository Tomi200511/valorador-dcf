const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const test=require('node:test');
const vm=require('node:vm');
const load=async(file)=>import('data:text/javascript;base64,'+readFileSync(file).toString('base64'));

test('5 years, all rows match the previous formulas with identical assumptions',async()=>{
  // Only the named pure calculation module. No UI, HTML, or report code runs.
  const src=readFileSync('mesa_publica.html','utf8').match(/<script>(var FinanceModel=[^\r\n]+)/)[1];
  const context=vm.createContext({});vm.runInContext(src,context,{timeout:1000});
  const {defaults,project}=await load('mesa_scenario.js');
  for(const prior of context.FinanceModel.companies){
    const c={...prior}, p=defaults(c);p.growth=c.lines.map((_,i)=>i%2?3:12);p.debtExposure=c.debt*.3;p.shock=2;p.cashExposed=70;
    const native=project(c,p), old=context.FinanceModel.project(c,{...p,exposed:30});
    native.forEach((row,i)=>Object.entries(row).forEach(([k,v])=>{
      const compare=k==='otherLiab'?old[i][k]+c.debt+c.leases:old[i][k];if(Array.isArray(v))return assert.deepEqual([...v],[...compare]);
      if(v===null||compare===null)return assert.equal(v,compare);
      assert.ok(Math.abs(v-compare)<5e-10,k+': '+v+' for '+compare);
    }));
  }
});

test('missing attributable share stays N/D rather than zero or 100 percent',async()=>{
  const {defaults,project}=await load('mesa_scenario.js');
  const c={parent:null,lines:[['Income',100]],ebit:20,sales:100,pbt:18,tax:3,da:3,capex:6,inventory:7,receivables:5,payables:5,cash:20,equity:47,assets:60,shares:12,per:20};
  const last=project(c,defaults(c))[4];assert.equal(last.eps,null);assert.equal(last.pv,null);assert.equal(last.pvDiv,null);assert.ok(last.profit>0);
});

test('watchlist detects SEC results after the saved date and validates source identity',async()=>{
  const {review,safeEntry}=await load('mesa_watchlist.js');
  const entry={cik:123,ticker:'ACME',name:'Example',addedAt:'2026-10-01',lastFiled:'2026-10-05'};
  const fico={cik:'0000000123',filings:{recent:{form:['8-K','8-K','10-Q'],items:['8.01','2.02,9.01',''],filingDate:['2026-10-08','2026-10-07','2026-10-05']},files:[]}};
  assert.equal(safeEntry({...entry,addedAt:'2026-02-30'}),null);
  assert.equal(review(entry,fico).found,1);assert.equal(review(entry,fico).latest.filed,'2026-10-07');
  assert.throws(()=>review(entry,{...fico,cik:124}),/emisor/);
});
