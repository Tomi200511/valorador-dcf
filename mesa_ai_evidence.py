"""Pure evidence package for the company desk. No keys, requests to AI, or DCF imports."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import re

from mesa_ai_curated import SOURCES,verified
from mesa_ai_external import HOSTS, MISSING, PILOT, pilot_records
from mesa_ai_filing_sections import ANCHOR,FILING_URL,FilingExcerpt
from mesa_sec_native import finite,rate,sec_date

PANEL_MODES={'Modelo de negocio':'business','Evolución financiera':'financial','Riesgos':'risk','Contexto reciente':'recent',
             'Escenarios e informe':'report','Calidad del negocio':'definitions'}
METRICS={
    'resultados':('Resultados',('revenue','gross','operating','net')),
    'balance':('Balance',('assets','cash','liabilities','equity','debt')),
    'caja':('Flujos de caja',('operating_cash','capex','fcf')),
}
LABELS={'revenue':'Ingresos','gross':'Beneficio bruto','operating':'Resultado operativo','net':'Beneficio neto publicado',
        'assets':'Activos','cash':'Efectivo y equivalentes','liabilities':'Pasivo','equity':'Patrimonio','debt':'Deuda financiera etiquetada',
        'operating_cash':'CFO','capex':'CapEx publicado','fcf':'CFO menos CapEx descriptivo'}
BLOCKS=('Resumen','Negocio','Mercado y riesgos','Cifras','Perspectivas y valoración','Conclusión y fuentes')
SHOCKS=(('base','Base',0),('optimista','Optimista',10),('prudente','Prudente',-8),('estres','Estrés',-20))


def _filing_valid(f, cik, cutoff):
    m=FILING_URL.fullmatch(f.get('url',''))
    accession=f.get('accession','')
    d=sec_date(f.get('filed'))
    return bool(m and '..' not in m[3] and int(m[1])==cik and m[2]==accession.replace('-','') and d is not None and d<=cutoff)


def _latest_years(rows, filings):
    by_url={r['url']:r for r in rows if isinstance(r,dict) and 'url' in r}
    return [by_url[f['url']] for f in filings if f['url'] in by_url and by_url[f['url']].get('end')==f['end']]


def _money_unit(currency):
    return 'M '+currency if re.fullmatch('[A-Z]{3}',currency or '') else ''


def _point(xs, tag, filing, start):
    rows=xs.get(tag,{}).get('units',{}).get('shares',[])
    possible={r['val'] for r in rows if r.get('end')==filing['end'] and r.get('start')==start and r.get('accn')==filing['accession']
              and r.get('filed')==filing['filed'] and r.get('form')==filing['form'] and finite(r.get('val')) and r['val']>0}
    return next(iter(possible)) if len(possible)==1 else None


def _format_eps(profit,shares,shock):
    return float((Decimal(str(profit))*(Decimal(1)+Decimal(shock)/100)/Decimal(str(shares))).quantize(Decimal('.01'),rounding=ROUND_HALF_UP))


def build_packet(profile, rows=(), raw_facts=None, excerpts=None, *, cutoff:date, mode:str):
    """Inputs are public profile, official rows and excerpts for the same active issuer only."""
    cik=int(profile['cik']); name=str(profile.get('name') or 'Emisor SEC')[:120]
    if not 1<=cik<=9_999_999_999:raise ValueError('CIK no válido')
    annual=sorted((f for f in profile.get('annual',()) if _filing_valid(f,cik,cutoff) and sec_date(f.get('end'))),key=lambda f:f['end'],reverse=True)[:10]
    docs=sorted((f for f in profile.get('recent',()) if _filing_valid(f,cik,cutoff)),key=lambda f:f['filed'],reverse=True)[:5]
    years=_latest_years(rows,annual)
    sources={}; claims={}; missing={}

    def add_claim(key,info,category,*,links=(),period=None,values=None,unit=None,labels=None,formula=None,dispatch=None):
        if key in claims:raise ValueError('Afirmación duplicada')
        claim={'info':info,'class':category,'source':list(dict.fromkeys(links))}
        if period:claim['period']=period
        if values is not None:
            if len(values)!=len(unit) or len(values)!=len(labels) or any(v is not None and not finite(v) for v in values):raise ValueError('Datos financieros no válidos')
            claim.update(values=values,unit=unit,labels=labels)
        if formula:claim['formula']=formula
        if dispatch:claim['signal']=dispatch
        claims[key]=claim
        return key

    def source(f,anchor=None):
        if not _filing_valid(f,cik,cutoff):raise ValueError('Documento no válido')
        if anchor and not ANCHOR.fullmatch(anchor):raise ValueError('Referencia SEC no válida')
        key=f['accession']+('#'+anchor if anchor else '')
        sources[key]={'url':f['url']+('#'+anchor if anchor else ''),'label':f['form']+' SEC','published':f['filed']}
        return key

    def nd(key,detail):
        missing[key]=add_claim('nd_'+key,detail,'N/D')
        return missing[key]

    sic=profile.get('sic')
    if isinstance(sic,str) and sic.strip():add_claim('registered','Actividad registrada en la SEC: '+sic.strip()[:150]+'. No sustituye los segmentos ni mide las ventas.',
                                                   'Clasificación oficial',links=[source(annual[0])] if annual else [])
    nda={k:nd(k,v) for k,v in {
        'segmentos':'No se han validado aquí cifras comparables de todos los segmentos.',
        'competencia':'No hay una comparación verificada de competidores, cuota de mercado o estudios externos en este paquete.',
        'riesgo':'No hay factores oficiales de riesgo extraídos en este paquete. Consulta el documento original si aparece en la ficha.',
        'noticia':'No hay un hecho reciente adicional verificado. La fecha de una presentación no confirma por sí sola cambios operativos ni impacto financiero.',
        'finanzas':'El paquete no tiene una serie comparable suficiente. No se completan cifras con estimaciones.',
        'directivos':'No se han verificado incentivos, trayectoria ni objetivos de la dirección para este periodo.',
        'roic':'No se ha validado NOPAT normalizado ni capital invertido comparable. ROIC no se deduce del margen operativo.',
        'intrinseco':'No hay flujos normalizados, reinversión, tasa y dilución puntual comprobados para un DCF en este informe.',
        'relativo':'No hay múltiplos de pares, precio y fecha comparables para una valoración relativa.',
        'previsiones':'No se muestran previsiones de la dirección ni consenso de analistas si no se dispone de fuente fechada.',
        'bpa':'No hay beneficio atribuible, divisa o acciones medias diluidas verificables del mismo ejercicio. No se estiman escenarios de BPA.',
    }.items()}
    cur={}
    for bucket,text,kind,on,ids in verified(cik,cutoff):
        refs=[]
        for sid in ids:
            url,title,published=SOURCES[sid]
            sources[sid]={'url':url,'label':title,'published':published};refs.append(sid)
        cur[bucket]=add_claim('curated_'+bucket,text,kind,links=refs,period=on)
    ess=[source(f) for f in annual[:1]]
    if ess:add_claim('annual_doc','Informe anual del emisor disponible a la fecha de corte.', 'Documento original',links=ess,period=annual[0]['end'])
    add_claim('rule_cash','CFO menos CapEx describe el ejercicio. No equivale automáticamente a FCFF ni FCFE y no es una previsión.', 'Regla financiera',links=ess)
    add_claim('rule_cash_quality','Compara beneficio y caja de ejercicios equivalentes. Una diferencia aislada no demuestra calidad ni fraude.', 'Regla financiera',links=ess)
    add_claim('rule_gordon','Gordon requiere una tasa positiva superior a g y un flujo terminal positivo. g negativo puede ser válido; si fallan las condiciones, N/D.', 'Regla financiera')
    add_claim('rule_flows','Descuenta FCFF al WACC para obtener EV y aplica el puente una vez. FCFE se descuenta al Ke y da patrimonio directo.', 'Regla financiera')
    add_claim('rule_capital','El rendimiento económico de las inversiones, recompras o dividendos requiere evidencia adicional. No se presume que creen valor.', 'Interpretación',links=ess)
    add_claim('rule_sustain','No extrapoles automáticamente el último ejercicio. Vigila que ingresos, margen operativo y conversión de caja sostengan la tendencia en varios cierres comparables.', 'Interpretación',links=ess)
    add_claim('rule_risk','Una exposición declarada no cuantifica el impacto futuro. Para contrastarla, combina cambios verificables en el negocio y en las métricas afectadas.', 'Interpretación',links=ess)
    add_claim('rule_recent','La fecha de presentación indica cuándo se publica el documento, no cuándo sucede cada hecho. Una presentación por sí sola no basta para valorar su impacto.', 'Límite de evidencia',links=ess)
    excerpts=excerpts or {}
    quote_ids={key:[] for key in ('business','risk')}
    for topic in quote_ids:
        for e in excerpts.get(topic,())[:8]:
            if not annual or not isinstance(e,FilingExcerpt) or e.topic!=topic or not e.url.startswith(annual[0]['url']+'#'):continue
            if not 104<=len(e.text)<=1750:continue
            sid=source(annual[0],e.url.partition('#')[2]); key=topic+'_quote_'+str(len(quote_ids[topic])+1)
            q=add_claim(key,e.text,'Extracto del informe original (inglés)',links=[sid],period=annual[0]['end'])
            quote_ids[topic].append(q)
    if years:
        lookup={x['url']:x for x in annual}
        for group, (title, keys) in METRICS.items():
            for i,y in enumerate(years,1):
                unit=_money_unit(y.get('currency'))
                if not unit:continue
                values=[round(y[k]/1e6,3) if finite(y.get(k)) and y.get('basis',{}).get(k) else None for k in keys]
                if all(v is None for v in values):continue
                basis=y['basis']; notes=[LABELS[k]+': '+basis[k] for k,v in zip(keys,values) if v is not None and k=='fcf']
                add_claim(group+'_'+str(i),title+' del ejercicio. Moneda de la publicación, sin conversión.',
                          'Hechos publicados y CFO menos CapEx calculado' if notes else 'Publicado',links=[source(lookup[y['url']])],period=y['end'],
                          values=values,unit=[unit]*len(keys),labels=[LABELS[k] for k in keys],formula='; '.join(notes) or None,dispatch=group)
        y=years[0]
        growth=rate(years,'revenue',1)
        margin=y.get('operating_margin')
        if (finite(growth) or finite(margin)) and y['url'] in lookup:
            refs=[source(lookup[row['url']]) for row in years[:2] if row['url'] in lookup]
            add_claim('movement','Variación anual de ingresos y margen operativo. No se estima una tasa si los datos no son comparables.', 'Cálculo', links=refs,period=y['end'],
                      values=[round(growth,2) if finite(growth) else None,round(margin,2) if finite(margin) else None],unit=['%','%'],
                      labels=['Variación anual de ingresos','Margen operativo'],formula='Ingresos / ingresos previos − 1; resultado operativo / ingresos')
        f=lookup[y['url']]; tax=y.get('taxonomy',''); p=y.get('parent_net'); tag={'us-gaap':'WeightedAverageNumberOfDilutedSharesOutstanding','ifrs-full':'AdjustedWeightedAverageShares'}.get(tax)
        currencies=y.get('currency'); denom=_point((raw_facts or {}).get(tax,{}),tag,f,y['start']) if tag and y.get('start') else None
        if finite(p) and p>0 and denom and _money_unit(currencies):
            for key,label,hyp in SHOCKS:
                add_claim('eps_'+key,label+': variación supuesta del beneficio atribuible y acciones medias diluidas constantes. No es una previsión ni dilución puntual.',
                    'Hipótesis ilustrativa',links=[source(f)],period=y['end'],values=[hyp,_format_eps(p,denom,hyp)],unit=['%',currencies+' por acción'],
                    labels=['Cambio supuesto de beneficio','BPA del supuesto'],formula='Beneficio atribuible × (1 + cambio) / acciones medias diluidas',dispatch='escenarios')
    events=[]
    for i,f in enumerate(docs[:4],1):
        flag=f.get('form',''); items={x.strip() for x in str(f.get('items','')).split(',')}; reported=(flag=='8-K' and '2.02' in items)
        if flag in {'10-K','20-F','40-F'}: title='Publicación de informe anual con cuentas del ejercicio.'
        elif flag=='10-Q':title='Publicación de informe trimestral. No se anualiza su resultado.'
        elif reported:title='El emisor registró un 8-K de resultados y situación financiera (Item 2.02).'
        else:title='Se publicó un documento SEC de tipo '+str(flag)[:10]+'. No se infiere el contenido.'
        events.append(add_claim('recent_'+str(i),title,'Registro SEC',links=[source(f)],period=f['filed']))
    external=[]
    for key,category,period,text,refs in pilot_records(cik,cutoff):
        sources.update({sid:{k:v for k,v in rec.items() if k!='origin'} for sid,rec in refs.items()})
        external.append(add_claim('external_'+key,text,category,period=period,links=refs))
    if cik in PILOT:
        external.append(add_claim('external_consensus_nd',MISSING,'N/D'))
    latest=list(dict.fromkeys(([cur['recent'],cur['why']] if 'recent' in cur and 'why' in cur else []) + (events[:1] or [nda['noticia']])))
    financials=[k for k in ['movement','resultados_1','balance_1','caja_1'] if k in claims] or [nda['finanzas']]
    biz=([cur['business']] if 'business' in cur else [])+quote_ids['business']; risks=([cur['risk']] if 'risk' in cur else [])+quote_ids['risk']
    segments=cur.get('segments',nda['segmentos']); peer=cur.get('competition',nda['competencia'])
    def group(title,*must,optional=(),block=None):
        out={'title':title,'allowed':list(dict.fromkeys((*must,*optional))),'required':list(dict.fromkeys(must))}
        if block is not None:out['block']=BLOCKS[block]
        return out
    def existing(keys):return [x for x in keys if x in claims]
    def hist(groupid):return existing([groupid+'_'+str(i) for i in range(10,0,-1)]) or [nda['finanzas']]
    grounding={
       'business':{'business':group('Modelo de negocio',*(['registered'] if 'registered' in claims else []),segments,*(biz[:1] or []),peer,optional=biz[1:])},
       'financial':{'financial':group('Evolución financiera',*financials,'rule_cash')},
       'risk':{'risk':group('Riesgos',*(risks[:1] or [nda['riesgo']]),'rule_risk',optional=risks[1:])},
       'recent':{'recent':group('Contexto reciente',*latest,*external,'rule_recent',optional=events[1:]+financials[:1])},
       'definitions':{'cash':group('Caja y resultado','rule_cash','rule_cash_quality'),'value':group('Valoración','rule_gordon','rule_flows'),'roic':group('Retorno sobre capital',nda['roic'])},
       'report':{
          'resumen':group('1. Resumen en 60 segundos',*(financials[:1]+latest),'rule_sustain',block=0),
          'negocio':group('2. Modelo de negocio',*(biz[:1] or existing(['registered']) or [nda['segmentos']]),optional=biz[1:],block=1),
          'segmentos':group('3. Segmentos',segments,optional=biz[:2],block=1),
          'industria':group('4. Industria y competencia',peer,optional=existing(['registered']),block=1),
          'ventaja':group('5. Ventajas y límites','rule_sustain',optional=biz[:2],block=1),
          'riesgos':group('6. Riesgos y señales a vigilar',*(risks[:1] or [nda['riesgo']]),'rule_risk',optional=risks[1:],block=2),
          'contexto':group('7. Contexto reciente',*latest,*external,'rule_recent',optional=events[1:],block=2),
          'resultados':group('8. Resultados por ejercicio',*hist('resultados'),block=3),
          'balance':group('9. Balance por ejercicio',*hist('balance'),block=3),
          'caja':group('10. Caja por ejercicio',*hist('caja'),'rule_cash',block=3),
          'rentabilidad':group('11. Rentabilidad del capital',nda['roic'],optional=existing(['movement']),block=3),
          'beneficios':group('12. Calidad de beneficios','rule_cash_quality',optional=existing(['caja_1','resultados_1']),block=3),
          'directivos':group('13. Dirección y gobierno',nda['directivos'],block=3),
          'asignacion':group('14. Asignación de capital','rule_capital',optional=existing(['caja_1']),block=3),
          'crecimiento':group('15. Motores y sostenibilidad','rule_sustain',*financials[:1],block=4),
          'intrinseco':group('16. Valoración intrínseca',nda['intrinseco'],optional=['rule_gordon','rule_flows'],block=4),
          'relativo':group('17. Valoración relativa',nda['relativo'],block=4),
          'escenarios':group('18. Cuatro escenarios ilustrativos de BPA',*(existing(['eps_'+k for k,_,_ in SHOCKS]) or [nda['bpa']]),nda['previsiones'],block=4),
          'diagnostico':group('19. Diagnóstico','rule_sustain',*financials[:1],block=5),
          'vigilar':group('20. Qué vigilar','rule_risk','rule_recent',optional=risks[:1],block=5),
          'conclusion':group('21. Conclusión y documentos',*(existing(['annual_doc']) or latest),nda['intrinseco'],optional=events[1:],block=5),
      }
    }
    selection=grounding[mode]; needed={item for section in selection.values() for item in section['allowed']}
    selected_claims={k:v for k,v in claims.items() if k in needed}
    used={sid for x in selected_claims.values() for sid in x['source']}
    allowed_hosts={'www.sec.gov','www.apple.com','www.ferrari.com','news.samsung.com'}
    if external and mode in {'recent','report'}:allowed_hosts.update(HOSTS)
    return {'issuer':name,'cutoff':cutoff.isoformat(),'sourceHosts':sorted(allowed_hosts),'sources':{k:v for k,v in sources.items() if k in used},
            'claims':selected_claims,'modes':{mode:selection}}
