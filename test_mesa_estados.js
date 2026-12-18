'use strict';
const assert=require('node:assert/strict'), {test}=require('node:test');
const M=require('./mesa_estados.js');
const closes=['2025-12-31','2024-12-31'], starts=['2025-01-01','2024-01-01'];
const filings=M.filingRows([{
  form:['10-K','10-K','10-Q','10-K/A','10-K','20-F'],
  accessionNumber:['0000000001-26-000001','0000000001-25-000001','0000000001-25-000002','0000000001-26-000002','0000000001-26-000003','0000000001-25-000009'],
  reportDate:[...closes,'2025-09-30',closes[0],'2024-02-31','2020-07-31'],
  filingDate:['2026-02-12','2025-02-12','2025-11-08','2026-03-24','2026-02-12','2020-10-14'],
  primaryDocument:['aapl-2025.htm','aapl-2024.htm','10q.htm','amendment.htm','fake.htm','../evil.htm'],
}],1);
function point(index,val,extra={}) {const f=filings[index];return {accn:f.acc,end:f.end,filed:f.filed,form:f.form,start:starts[index],val,...extra};}
const fact=(arr,cur='USD')=>({units:{[cur]:arr}});
const profile=()=>({facts:{'us-gaap':{
  RevenueFromContractWithCustomerExcludingAssessedTax:fact([point(0,100),point(1,90),point(0,24,{start:'2025-10-01'}),point(0,400,{form:'10-Q'}),point(0,112,{end:'2025-12-30'})]),
  GrossProfit:fact([point(0,20),point(1,20)]), OperatingIncomeLoss:fact([point(0,15),point(1,14)]),
  NetIncomeLoss:fact([point(0,-1)]), ProfitLoss:fact([point(1,7)]),
  Assets:fact([point(0,150,{start:undefined}),point(1,120,{start:undefined}),point(0,870,{start:'2025-01-01'})]),
  CashAndCashEquivalentsAtCarryingValue:fact([point(0,0,{start:undefined})]),
  NetCashProvidedByUsedInOperatingActivities:fact([point(0,20),point(1,18)]),
  PaymentsToAcquirePropertyPlantAndEquipment:fact([point(0,10),point(1,12,{start:'2024-01-06'})]),
}}});

test('Uses each valid original annual filing and rejects amendments and malformed dates/paths',()=>{
  assert.equal(filings.length,2);
  assert.deepEqual(filings.map(f=>f.end),closes);
  assert.match(filings[0].url,/\/Archives\/edgar\/data\/1\/000000000126000001\/aapl-2025\.htm$/);
  assert.equal(M.isoCik('https://example.org/1'),null);
});

test('Exact annual duration, accession, currency and same-period margins; no proxy values for blanks',()=>{
  const [cur,prev]=M.compare(profile(),filings);
  assert.equal(cur.start,starts[0]); assert.equal(cur.data.sales.val,100); assert.equal(cur.data.grossMargin.val,20);
  assert.equal(cur.data.opMargin.val,15);assert.equal(cur.data.netMargin.val,-1);assert.equal(cur.data.netMargin.basis,'parentNet');
  assert.equal(prev.data.netMargin.basis,'net');assert.equal(cur.data.assets.val,150);assert.equal(cur.data.cash.val,0);
  assert.equal(cur.data.fcf.val,10);assert.equal(cur.data.fcfMargin.val,10);
  assert.equal(prev.data.fcf,undefined); assert.equal(prev.data.cash,undefined);
  assert.ok(Math.abs(cur.data.salesYoy.val-100*(100/90-1))<1e-12);
});

test('Conflict, latest-quarter matches, and partial cash flow do not leak into annual outputs',()=>{
  const f=profile();const d=f.facts['us-gaap'];
  d.GrossProfit.units.USD.push(point(0,35)); d.OperatingIncomeLoss.units.USD[0].accn='different';
  d.PaymentsToAcquirePropertyPlantAndEquipment.units.USD[0].val=-10;
  const [row]=M.compare(f,filings);
  assert.equal(row.data.gross,undefined);assert.equal(row.data.grossMargin,undefined);
  assert.equal(row.data.operating,undefined); assert.equal(row.data.fcf,undefined);
});

test('No borrowing from a different currency or taxonomy',()=>{
  const f=profile();const d=f.facts['us-gaap'];
  d.GrossProfit=fact([point(0,100)],'EUR');
  f.facts['ifrs-full']={ProfitLossFromOperatingActivities:fact([point(0,85)])};
  delete d.OperatingIncomeLoss;
  const [row]=M.compare(f,filings);
  assert.equal(row.currency,'USD');assert.equal(row.data.gross,undefined);assert.equal(row.data.operating,undefined);
});

test('Year-on-year comparisons require consecutive dates and equivalent tagged revenues',()=>{
  assert.equal(M.compare(profile(),[filings[0],{...filings[1],end:'2024-12-30'}])[0].data.salesYoy,undefined);
  const f=profile();const d=f.facts['us-gaap'];d.SalesRevenueNet=fact([point(1,90)]);
  d.RevenueFromContractWithCustomerExcludingAssessedTax.units.USD.splice(1,1);
  assert.equal(M.compare(f,filings)[0].data.salesYoy,undefined);
});

test('IFRS selection preserves currency and SEC presentation categories',()=>{
  const f={...filings[0],form:'20-F'};
  const p=val=>[{...point(0,val),form:'20-F'}];
  const raw={facts:{'ifrs-full':{Revenue:fact(p(33),'EUR'),ProfitLoss:fact(p(11),'EUR'),GrossProfit:fact(p(22),'EUR')}}};
  const [row]=M.compare(raw,[f]);assert.equal(row.currency,'EUR');assert.equal(row.taxonomy,'ifrs-full');
  assert.ok(Math.abs(row.data.netMargin.val-100/3)<1e-10);
});

test('Original list picks three unambiguous statements and rejects parenthetical, notes and paths',()=>{
  const s=(title,file,category='Statements')=>({title,file,category});
  const list=[s('CONSOLIDATED STATEMENTS OF OPERATIONS','R3.htm'),s('CONSOLIDATED STATEMENTS OF COMPREHENSIVE INCOME','R4.htm'),s('CONSOLIDATED BALANCE SHEETS','R5.htm'),s('CONSOLIDATED BALANCE SHEETS (Parenthetical)','R6.htm'),s('CONSOLIDATED STATEMENTS OF CASH FLOWS','R8.htm'),s('Statements of financial position','../R1.htm'),s('Cash flows','R1.htm','Notes')];
  const result=M.reportChoices(list);
  assert.deepEqual(Object.values(result).map(x=>x.file),['R3.htm','R5.htm','R8.htm']);
  assert.equal(M.reportChoices([...list,s('Consolidated statement of financial position','R10.htm')]).balance,undefined);
  assert.equal(M.reportChoices([s('CONSOLIDATED STATEMENT OF PROFIT OR LOSS','R3.htm')]).income.file,'R3.htm');
});
