"""Projectable SEC bases. Identical filing context is required for each input."""
from __future__ import annotations

from datetime import date, timedelta

from mesa_sec_native import finite, sec_date, UNIT

_FIELDS = {
    'sales': (('RevenueFromContractWithCustomerExcludingAssessedTax','Revenues','SalesRevenueNet','RevenueFromContractWithCustomerIncludingAssessedTax'), ('Revenue',)),
    'ebit': (('OperatingIncomeLoss',), ('ProfitLossFromOperatingActivities',)),
    'profit': (('ProfitLoss','NetIncomeLoss'), ('ProfitLoss',)),
    'attributable': (('NetIncomeLossAvailableToCommonStockholdersBasic','NetIncomeLoss'), ('ProfitLossAttributableToOwnersOfParent',)),
    'pbt': (('IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest',), ('ProfitLossBeforeTax',)),
    'tax': (('IncomeTaxExpenseBenefit',), ('IncomeTaxExpenseContinuingOperations','IncomeTaxExpenseIncome')),
    'da': (('DepreciationDepletionAndAmortization','DepreciationAndAmortization'), ('AdjustmentsForDepreciationAndAmortisationExpense','DepreciationAndAmortisationExpense')),
    'capex': (('PaymentsToAcquirePropertyPlantAndEquipment','PaymentsToAcquireProductiveAssets','PaymentsToAcquirePropertyAndEquipment'), ('PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities',)),
    'cfo': (('NetCashProvidedByUsedInOperatingActivities',), ('CashFlowsFromUsedInOperatingActivities',)),
    'cfi': (('NetCashProvidedByUsedInInvestingActivities',), ('CashFlowsFromUsedInInvestingActivities',)),
    'cff': (('NetCashProvidedByUsedInFinancingActivities',), ('CashFlowsFromUsedInFinancingActivities',)),
    'cash': (('CashAndCashEquivalentsAtCarryingValue','CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents'), ('CashAndCashEquivalents',)),
    'assets': (('Assets',), ('Assets',)),
    'liabilities': (('Liabilities',), ('Liabilities',)),
    'equity': (('StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest','StockholdersEquity'), ('Equity',)),
    'inventory': (('InventoryNet',), ('Inventories',)),
    'receivables': (('AccountsReceivableNetCurrent','ReceivablesNetCurrent','AccountsReceivableNet'), ('TradeReceivables',)),
    'payables': (('AccountsPayableCurrent','AccountsPayableTradeCurrent'), ('TradeAndOtherPayablesToTradeSuppliers',)),
    'shares': (('WeightedAverageNumberOfDilutedSharesOutstanding',), ('AdjustedWeightedAverageShares',)),
}
_BALANCE = {'cash','assets','liabilities','equity','inventory','receivables','payables'}
_LABEL = dict(sales='Ingresos', ebit='EBIT', profit='Beneficio consolidado', attributable='Beneficio atribuible', pbt='Beneficio antes de impuestos',
              tax='Impuesto', da='Depreciación y amortización', capex='Compras de activos productivos', cfo='Flujo operativo', cfi='Flujo de inversión',
              cff='Flujo de financiación', cash='Efectivo y equivalentes', assets='Activos', liabilities='Pasivos', equity='Patrimonio', inventory='Inventarios',
              receivables='Clientes', payables='Proveedores', shares='Acciones medias diluidas')


def _days(a, b):
    a, b = sec_date(a), sec_date(b)
    return (b-a).days if a and b else -999


def projection_base(facts, profile, *, annual_only=False, today=None):
    """Annual or annual + recent YTD − same prior YTD. Missing/ambiguous is never zero."""
    errors, notes, fields = [], [], {}
    ran = profile.get('annual', [])
    if not ran:
        return dict(fields={}, errors=['No hay un cierre anual oficial disponible.'], notes=[])
    recent = profile.get('recent', [])
    annual = ran[0]
    latest = annual if annual_only else next((f for f in recent if f['form'] in ('10-K','10-Q','20-F','40-F')), annual)
    ttm = latest['form'] == '10-Q'
    res = dict(fields=fields, errors=errors, notes=notes, latest=latest.copy(), annual=annual.copy(), ttm=ttm)
    if (latest.get('end') and latest['end']>(today or date.today()).isoformat()) or latest['filed']>(today or date.today()).isoformat():
        errors.append('El cierre o la presentación tiene una fecha futura.')
    if annual_only:
        notes.append('Base histórica: último cierre anual publicado, no los resultados más recientes ni doce meses móviles.')
    elif any(f['filed']>latest['filed'] or f['filed']==latest['filed'] and f['form'].endswith('/A') for f in recent[:8]):
        errors.append('Hay un anuncio de resultados o una enmienda posterior a la presentación estructurada. Selecciona la base anual histórica explícita o consulta la publicación oficial.')
    sic = profile.get('sic_code', '')
    if not sic.isdecimal() or 6000<=int(sic)<=6999:
        errors.append('El modelo no cubre entidades financieras o sin SIC comprobado.')
    form_pref = ('us-gaap','ifrs-full') if latest['form'] in ('10-K','10-Q') else ('ifrs-full','us-gaap')
    taxonomy = next((tx for tx in form_pref if any(tag in facts.get(tx,{}) for tag in _FIELDS['sales'][tx=='ifrs-full'])), None)
    if not taxonomy:
        errors.append('Sin taxonomía de ingresos compatible.')
        return res
    ifrs = taxonomy=='ifrs-full'
    tags = facts[taxonomy]
    sales_tags = _FIELDS['sales'][ifrs]
    res['taxonomy'] = taxonomy

    def obs(tag, unit, filing, end=None):
        end = end or filing['end']
        return [x for x in tags.get(tag,{}).get('units',{}).get(unit,[]) if x.get('accn')==filing['accession'] and x.get('end')==end
                and x.get('form')==filing['form'] and x.get('filed')==filing['filed'] and finite(x.get('val'))]

    def sale_context(filing, lo, hi, required_start=None):
        end = filing['end']
        for tag in sales_tags:
            hits = {(u,x['start']) for u in tags.get(tag,{}).get('units',{}) if UNIT.fullmatch(u) for x in obs(tag,u,filing)
                    if lo<=_days(x.get('start'),end)<=hi and (required_start is None or abs(_days(required_start,x['start']))<=1)}
            if len(hits)==1:
                return next(iter(hits))
            if hits:
                return None
        return None

    annual_ctx = sale_context(annual, 350, 380)
    if not annual_ctx:
        errors.append('No hay moneda ni periodo anual inequívocos en ingresos.')
        return res
    currency, ann_start = annual_ctx
    res.update(currency=currency, start=ann_start)
    prior_end = None
    if ttm:
        fiscal_start = (sec_date(annual['end'])+timedelta(days=1)).isoformat()
        new_ctx = sale_context(latest, 60, 300, fiscal_start)
        if not new_ctx or new_ctx[0]!=currency:
            errors.append('Sin acumulado fiscal reciente inequívoco y en la misma moneda. No se anualiza el trimestre.')
            return res
        current_start = new_ctx[1]
        candidates = {x['end'] for st in sales_tags for x in tags.get(st,{}).get('units',{}).get(currency,[]) if x.get('accn')==latest['accession']
                      and x.get('form')==latest['form'] and x.get('filed')==latest['filed'] and x.get('start')==ann_start and finite(x.get('val'))
                      and sec_date(x.get('end')) and x['end']<annual['end'] and abs(_days(ann_start,x['end'])-_days(current_start,latest['end']))<=8}
        if len(candidates)!=1:
            errors.append('No hay acumulado comparable del año anterior; no se sustituye por otro periodo.')
            return res
        prior_end = next(iter(candidates))
        res['start'] = (sec_date(prior_end)+timedelta(days=1)).isoformat()
        notes.append('TTM = anual anterior + acumulado reciente − acumulado comparable, con balance al cierre del trimestre.')
        res['bridge'] = [annual['end'],latest['end'],prior_end]
    else:
        current_start = ann_start
    if ifrs:
        notes.append('Base anual IFRS. Los 6-K no se interpretan automáticamente y pueden contener resultados más recientes.')
    res['latest']['start'] = current_start

    def same(tag, unit, filing, start, end=None):
        candidates = {x['val'] for x in obs(tag,unit,filing,end) if (x.get('start') or None)==start}
        return next(iter(candidates)) if len(candidates)==1 else None

    for field, definitions in _FIELDS.items():
        unit = 'shares' if field=='shares' else currency
        start = None if field in _BALANCE else current_start
        terms = [(latest,start,latest['end'])]
        if ttm and start and field!='shares':
            terms += [(annual,ann_start,annual['end']),(latest,ann_start,prior_end)]
        def entry(tag):
            vals = [same(tag,unit,f,a,b) for f,a,b in terms]
            if any(v is None for v in vals):
                return None
            return (vals[1]+vals[0]-vals[2] if len(vals)==3 else vals[0])
        metric = next(((v, tag) for tag in definitions[ifrs] if (v:=entry(tag)) is not None), (None,''))
        if metric[0] is None and field=='da' and not ifrs:
            if all((v:=entry(k)) is not None for k in ('Depreciation','AmortizationOfIntangibleAssets')):
                metric = (entry('Depreciation')+entry('AmortizationOfIntangibleAssets'),'Depreciation + AmortizationOfIntangibleAssets')
        if ifrs and field=='capex' and metric[0] is not None:
            intangible='PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities'
            if (extra:=entry(intangible)) is not None and extra>=0:
                metric = (metric[0]+extra,metric[1]+' + '+intangible)
            else:
                notes.append('Capex IFRS: solo compras de inmovilizado material; no hay una cifra compatible para compras de intangibles.')
        fields[field] = dict(label=_LABEL[field], tag=metric[1], value=metric[0]/1e6 if metric[0] is not None else None,
                             unit='M acciones' if field=='shares' else 'M '+currency)

    def value(key):
        return fields[key]['value']

    if value('liabilities') is None and finite(value('assets')) and finite(value('equity')):
        fields['liabilities'].update(value=value('assets')-value('equity'),tag='Activos − patrimonio (identidad; composición no verificada)')
        notes.append('Pasivos calculados como activos menos patrimonio conforme a la identidad del balance; la tabla original sigue disponible.')
    required = set(_FIELDS)-{'attributable'}
    missing = [_LABEL[x] for x in _FIELDS if x in required and value(x) is None]
    if missing:
        errors.append('Faltan cifras de la misma base: '+', '.join(missing)+'. No se sustituyen por cero.')
    if errors:
        return res
    a = {k: value(k) for k in _FIELDS}
    if min(a[k] for k in ('sales','pbt','profit','shares'))<=0 or a['ebit']<0:
        errors.append('La base con pérdidas exige el estudio de liquidez, no el modelo con PER terminal.')
    if min(a[k] for k in ('cash','assets','inventory','receivables','payables','capex','da'))<0:
        errors.append('Hay saldos o gastos con signo no compatible con la proyección.')
    if abs(a['assets']-a['liabilities']-a['equity'])>max(.01, .001*a['assets']):
        errors.append('No se pudo conciliar el balance con las etiquetas de esta presentación.')
    if abs(a['pbt']-a['tax']-a['profit'])>max(.01,.005*abs(a['profit'])):
        errors.append('El beneficio y el impuesto no concilian con las cifras de esta presentación.')
    if a['assets']-a['cash']-a['inventory']-a['receivables']<0 or a['liabilities']-a['payables']<0:
        errors.append('Las categorías de circulante no concilian con el total de balance.')
    if errors:
        return res
    parent = a['attributable']/a['profit'] if finite(a['attributable']) and 0<=a['attributable']<=a['profit'] else None
    if parent is None:
        notes.append('Atribución no validada: no se muestran BPA, dividendo por acción ni valor terminal.')
    # Public, synthetic assumptions only. Imported debt and leases stay in residual liabilities.
    res['base'] = dict(a, id='sec-'+str(int(profile['cik'])), parent=parent, name=profile.get('name'), currency=currency,
                       period=latest['end'], fcf=a['cfo']-a['capex'], lines=[['Ingresos consolidados',a['sales']]], per=20, imported=True)
    return res
