"""Opt-in explanations built from static definitions, never financial inputs or session data."""
from datetime import date
import streamlit as st
from groq_byok_view import enabled,markup

# Canonical descriptions double as hard constraints: no model prose or runtime input crosses this path.
DEFINITIONS={
 'inputs':{
  'Fecha de corte y periodos':'La fecha de corte limita las publicaciones SEC utilizables. El ejercicio FY cubre el cierre anual; TTM suma FY más YTD actual menos el comparable anterior. No se anualiza un trimestre.',
  'Precio de referencia y capitalización':'El precio aportado es una referencia para margen y potencial, no cotización automática. La capitalización es precio por acciones pertinentes o un supuesto explícito al corte.',
  'Rf (tasa libre de riesgo)':'Referencia anual para la moneda y horizonte. Una observación antigua o una tasa de otro mercado no se presenta como equivalente sin justificarla.',
  'Kd y coste de deuda después de impuestos':'Kd es el coste antes de impuestos. Al aplicar Kd × (1 − T), se supone que el ahorro fiscal se puede usar. No equivale a rendimiento de una deuda del emisor si no es observable.',
  'T (tasa impositiva)':'T expresa el supuesto de impuestos sobre beneficios. Tasa histórica efectiva, marginal y terminal pueden diferir; no deben confundirse.',
  'Caja, deuda y acciones':'El puente del FCFF suma caja pertinente y resta deuda según su alcance. El recuento de BPA es un promedio anual; no es dilución puntual ni se debe etiquetar así. En FCFE no hay puente.',
  'FCFF, FCFE y CFO menos CapEx':'FCFF corresponde a todos los financiadores y usa WACC. FCFE corresponde al accionista y usa Ke, sin un segundo puente. CFO menos CapEx es un dato histórico descriptivo, no un flujo de valoración automático.',
  'Base y flujos de los cinco años':'La base y los flujos introducidos deben corresponder al método elegido, con la moneda y unidad mostradas. Cerca de un cambio de signo, una tasa de crecimiento puede no representar recuperación; se pueden usar los flujos explícitos.',
  'Crecimiento explícito y convergencia':'Los porcentajes de años uno a cinco son hipótesis de proyección. Los escenarios de crecimiento o una tasa histórica no se interpretan como consenso. El quinto año debe ser coherente con el tramo terminal.',
  'g, Gordon y flujo terminal':'La tasa debe ser positiva y superior a g, y el flujo terminal positivo. Un g moderadamente negativo puede ser válido. Si no se cumple una condición, N/D. El diferencial pequeño aumenta la sensibilidad.',
 },
 'models':{
  'Ke y WACC':'Ke es el coste de patrimonio y se aplica a FCFE. WACC pondera costes de patrimonio y deuda en base congruente y se aplica a FCFF.',
  'CAPM, beta y ERP':'CAPM aproxima Ke como Rf más beta por prima de mercado. La beta mide la sensibilidad histórica; ERP no es el rendimiento esperado sin restar Rf.',
  'APT y primas macroeconómicas':'APT pondera sensibilidades con primas supuestas: inflación, cambios de curva de tipos, producción industrial y diferencial de crédito. Si se añade el mercado, se reporta el factor adicional; no se suma sin aclararlo.',
  'Fama-French: Mkt−RF, SMB, HML, RMW, CMA':'Mkt−RF es la prima de mercado, SMB tamaño, HML valor, RMW rentabilidad y CMA inversión. La elección de ventana de primas puede cambiar el resultado.',
  'Regresión: observaciones, R², t y p':'El modelo exige ventanas y fechas comparables. R² mide ajuste en la muestra, no capacidad de prever. Los estadísticos t y p dependen de supuestos y del tamaño muestral.',
  'Tasa manual y modelos automáticos':'La tasa manual es una hipótesis del usuario, anual y correspondiente al tipo de flujo. No valida por sí sola que los factores o la estructura de capital sean correctos.',
 },
 'outputs':{
  'EV, patrimonio y valor por acción':'En FCFF, EV es valor de las operaciones. Se pasa a patrimonio con un puente explícito y se divide por acciones de la base indicada. FCFE produce patrimonio directamente.',
  'Valor presente y peso del terminal':'Los flujos y el terminal se descuentan con la tasa del método elegido. Un peso terminal alto hace que la conclusión dependa más de las hipótesis de largo plazo.',
  'Margen de seguridad y upside':'Margen de seguridad: (valor intrínseco − precio) / valor intrínseco. Upside: (valor intrínseco − precio) / precio. Sin denominador válido o precio fechado, N/D. No es una recomendación.',
  'Sensibilidad y pasos de tasa y g':'La matriz recalcula cada par de tasa y g conforme al motor. Los pasos modifican la distancia entre casos, no la calidad de la hipótesis. Las celdas incompatibles son N/D.',
  'CSV, precios ajustados y S&P 500':'Usa cierres mensuales consecutivos, acción ajustada e índice con metodología y moneda coherentes. Evita comparar rendimiento total con un precio sin dividendos como si fueran idénticos.',
 },
 'desk':{
  'Margen bruto y margen EBIT':'Margen bruto: beneficio bruto dividido por ingresos. Margen EBIT: resultado operativo dividido por ingresos. Los gastos no operativos o financieros no se atribuyen a EBIT.',
  'Margen neto':'Beneficio neto por cada cien de ingresos. Antes de comparar, confirma si el numerador es beneficio consolidado o atribuible a la dominante.',
  'EBITDA calculado':'Resultado operativo más depreciación y amortización cuando se identifican. No es caja operativa ni un ajuste no-GAAP de la empresa.',
  'Flujo operativo y CapEx sobre ventas':'Comparan magnitudes publicadas con ventas del mismo periodo. El circulante cambia el flujo operativo y CapEx no incluye todas las inversiones posibles.',
  'Margen de CFO menos CapEx':'CFO menos compras de inmovilizado, dividido por ingresos comparables. No equivale automáticamente a FCFF ni a FCFE.',
  'Caja sobre activos y pasivos sobre activos':'Son ratios de balance con saldos del mismo cierre. Los pasivos totales no equivalen a deuda financiera ni toda la caja es excedentaria.',
  'CAGR, moneda y periodos':'CAGR compara extremos positivos separados por los intervalos indicados. No cruces moneda, definiciones, taxonomía ni ejercicios no consecutivos sin conciliación.',
  'ROIC':'NOPAT dividido por capital invertido comparable. Un margen EBIT o EBITDA no mide el mismo retorno. Si faltan los insumos, N/D.',
 },
}


def packet(group, selected, today=None):
    value=DEFINITIONS[group][selected]
    claim={'info':value,'class':'Metodología de la aplicación','source':[]}
    return {'issuer':'Glosario financiero','cutoff':(today or date.today()).isoformat(),'sourceHosts':[],'sources':{},'claims':{'definicion':claim},
           'modes':{'definitions':{'field':{'title':selected,'allowed':['definicion'],'required':['definicion']}}}}


def render_finance_help(group, slot):
    if not enabled():return
    titles={'inputs':'variables de valoración','models':'tasas y modelos','outputs':'resultados y sensibilidad','desk':'cifras y ratios de la Mesa'}
    with st.expander('IA opcional · Explicar '+titles[group]):
        q=st.checkbox('Activar explicaciones con mi clave Groq',key='groq_help_'+slot)
        if not q:
            if group=='desk' and st.checkbox('Consultar el glosario sin clave',key='glosario_'+slot):
                term=st.selectbox('Variable o ratio',tuple(DEFINITIONS[group]),key='glosario_term_'+slot)
                st.caption('Definición del glosario. No usa IA, no gasta cuota ni envía datos.')
                st.write(DEFINITIONS[group][term])
            return
        term=st.selectbox('Variable o ratio',tuple(DEFINITIONS[group]),key='groq_term_'+slot)
        st.caption('Se envía la definición de la variable elegida. No se envían tu ticker, precio, CSV, hipótesis ni resultados.')
        st.iframe(markup(packet(group,term),'definitions','Explicar una variable o ratio'),height=500,alt='Explicación financiera aislada')
