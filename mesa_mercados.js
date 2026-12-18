/* Public market charts. No contact, key, or DCF input reaches these widgets. */
const MesaMarkets = (() => {
  'use strict';
  const payload = MESA_MARKET_DATA;
  const pct = new Intl.NumberFormat('es-ES', {minimumFractionDigits: 2, maximumFractionDigits: 2});
  const dayFormat = new Intl.DateTimeFormat('es-ES', {day:'numeric', month:'short', year:'numeric', timeZone:'UTC'});
  const dateLabel = iso => dayFormat.format(new Date(iso.length === 10 ? iso + 'T12:00:00Z' : iso));
  const make = (name, text, cls) => {
    const node = document.createElement(name);
    if (text) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  const append = (target, ...nodes) => {target.append(...nodes); return target;};
  const link = (text, href) => {
    const el = make('a', text); el.href = href; el.target = '_blank'; el.rel = 'noopener noreferrer';
    return el;
  };
  const style = make('style');
  style.textContent = `
    .mk-block{display:grid;gap:14px;min-width:0}
    .mk-block h2,.mk-block h3,.mk-block p,.mk-block figure{margin:0}
    .mk-intro,.mk-note{color:var(--muted,#516377);line-height:1.44}
    .mk-panel{border:1px solid var(--line,#d8e2ef);border-radius:12px;padding:clamp(10px,2vw,19px);display:grid;gap:10px;min-width:0;background:var(--card,#fff)}
    .mk-switch{display:flex;flex-wrap:wrap;gap:7px}
    .mk-switch button{color:#164369;border:1px solid #bbcede;background:#f3f7fc;border-radius:999px;padding:.5rem .73rem;cursor:pointer;font-weight:600}
    .mk-switch button[aria-pressed=true]{background:#15365a;border-color:#15365a;color:#fff}
    .mk-frame{display:block;width:100%;height:400px;border:0;border-radius:8px;background:#fff}
    .mk-scroll{max-width:100%;overflow:auto;border:1px solid #e1e9f4;border-radius:9px}
    .mk-svg{display:block;min-width:560px;width:100%;background:#f9fbfe}
    .mk-controls{display:flex;align-items:flex-end;gap:13px;flex-wrap:wrap}
    .mk-controls label{display:grid;gap:4px;font-size:.86rem;font-weight:650;min-width:160px}
    .mk-controls select{width:100%;margin:0;border:1px solid #b9cce2;border-radius:8px;padding:7px;background:#fff;color:#13304f}
    .mk-pairs{margin:0;display:grid;gap:8px;padding:0;list-style:none}
    .mk-pairs li{display:grid;gap:3px;border-bottom:1px solid #e1e9f4;padding:0 0 7px}
    .mk-pairs li:last-child{border:0;padding-bottom:0}
    .mk-news{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:13px}
    .mk-news h4{margin:0 0 8px}.mk-news a{overflow-wrap:anywhere}.mk-news .mk-note{font-size:.82em}
    .mk-legend{display:flex;justify-content:center;gap:14px;flex-wrap:wrap;padding:5px 10px;font-size:.87em;color:#304760}
    .mk-legend span::before{content:'';display:inline-block;vertical-align:middle;width:15px;height:3px;margin-right:6px;background:#176098}
    .mk-legend span + span::before{background:#8c631d}
    .mk-table{width:100%;border-collapse:collapse}.mk-table td,.mk-table th{padding:6px;text-align:right;border-bottom:1px solid #e1e9f4}
    .mk-table th:first-child,.mk-table td:first-child{text-align:left}
    .mesa-mk-context{margin-top:18px}
    @media(max-width:690px){.mk-news{grid-template-columns:minmax(0,1fr)}.mk-frame{height:365px}.mk-controls label{min-width:142px}}
  `;
  document.head.append(style);

  function fixedCharts(config) {
    const section = make('section', '', 'mk-panel');
    const menu = make('div', '', 'mk-switch'); menu.setAttribute('role','group'); menu.setAttribute('aria-label','Elige un gráfico');
    const note = make('p', '', 'mk-note'); note.setAttribute('aria-live','polite');
    const frame = make('iframe', '', 'mk-frame');
    frame.setAttribute('sandbox','allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox');
    frame.referrerPolicy = 'no-referrer';
    const buttons = config.charts.map((chart, i) => {
      const b = make('button', chart.name); b.type = 'button'; b.onclick = () => select(i); menu.append(b); return b;
    });
    function select(i) {
      const chart = config.charts[i];
      buttons.forEach((b,j) => b.setAttribute('aria-pressed',String(j === i)));
      note.textContent = chart.note;
      frame.title = chart.name + ': gráfico oficial de TradingView'; frame.src = chart.frame;
    }
    select(0);
    return append(section, menu, note, frame);
  }

  function curve() {
    const p = payload.macro;
    const panel = append(make('section', '', 'mk-panel'), make('h3', 'Curva soberana de EE. UU.'));
    const desc = make('p', 'Rendimientos nominales de referencia en %. Frecuencia diaria, no en tiempo real. La distancia entre plazos es visual, no proporcional.', 'mk-note');
    const source = link('Fuente: ' + p.source, p.source_url);
    append(panel, desc);
    if (!p.curve.length) {
      return append(panel, make('p', 'No hay una observación completa disponible ahora. No se combinan días ni se rellenan plazos.', 'mk-note'), source);
    }
    const controls = make('div', '', 'mk-controls');
    const current = make('select'); const compare = make('select');
    for (const [i, [date]] of p.curve.entries()) {
      for (const x of [current, compare]) {
        const o = make('option', dateLabel(date)); o.value = String(i); x.append(o);
      }
    }
    const no = make('option', 'Sin comparación'); no.value = ''; compare.prepend(no);
    const reference = new Date(p.curve[0][0] + 'T12:00:00Z'); reference.setUTCDate(reference.getUTCDate()-28);
    const j = p.curve.findIndex(([date], i) => i > 0 && new Date(date + 'T12:00:00Z') <= reference);
    compare.value = j < 0 ? '' : String(j);
    append(controls, append(make('label', 'Fecha de observación'), current), append(make('label', 'Comparar con'), compare));
    const figure = make('figure'); const scroll = make('div', '', 'mk-scroll'); scroll.tabIndex=0; scroll.setAttribute('aria-label','Gráfico de la curva, desplazable');
    const legend = make('figcaption', '', 'mk-legend'); append(figure, scroll, legend);
    const table = make('details'); const tableData = make('table', '', 'mk-table'); append(table, make('summary','Ver datos por plazo'), tableData);
    const NS = 'http://www.w3.org/2000/svg';
    const svgEl = (name, attrs, label) => {
      const x = document.createElementNS(NS, name);
      Object.entries(attrs).forEach(([k,v]) => x.setAttribute(k, String(v)));
      if (label) x.textContent = label;
      return x;
    };
    const colors = ['#176098', '#8c631d'];
    function render() {
      const dates = [p.curve[Number(current.value)]];
      if (compare.value !== '' && compare.value !== current.value) dates.push(p.curve[Number(compare.value)]);
      const values = dates.flatMap(([, vals]) => vals);
      const min = Math.floor((Math.min(...values)-.08)*4)/4, max = Math.ceil((Math.max(...values)+.08)*4)/4;
      const xs = i => 66 + (668 * i / (p.tenors.length-1));
      const ys = y => 229 - ((y-min)/(max-min))*185;
      const svg = svgEl('svg',{viewBox:'0 0 774 278',class:'mk-svg',role:'img','aria-label':'Curvas para ' + dates.map(([d])=>dateLabel(d)).join(' y ')});
      for(let i=0;i<=5;i++) {
        const t=min+(max-min)*i/5;
        svg.append(svgEl('line',{x1:60,x2:742,y1:ys(t),y2:ys(t),stroke:'#d9e3f2'}),
          svgEl('text',{x:52,y:ys(t)+4,'text-anchor':'end',fill:'#38526d','font-size':14},pct.format(t)));
      }
      svg.append(svgEl('text',{x:18,y:24,fill:'#38526d','font-size':14},'%'));
      p.tenors.forEach((t,i)=>svg.append(svgEl('text',{x:xs(i),y:252,'text-anchor':'middle',fill:'#38526d','font-size':15},t)));
      dates.forEach(([date, vals], k) => {
        const points = vals.map((y,i)=>xs(i)+','+ys(y)).join(' ');
        svg.append(svgEl('polyline',{points,fill:'none',stroke:colors[k],'stroke-width':3,'stroke-linejoin':'round',
          'stroke-linecap':'round','stroke-dasharray': k ? '6 5' : ''}));
        vals.forEach((y,i)=> {
          const point = svgEl('circle',{cx:xs(i),cy:ys(y),r:3.8,fill:colors[k]});
          point.append(svgEl('title',{},`${dateLabel(date)} · ${p.tenors[i]} · ${pct.format(y)} %`));svg.append(point);
        });
      });
      scroll.replaceChildren(svg);
      legend.replaceChildren(...dates.map(([date])=>make('span',dateLabel(date))));
      const row = (names, tag) => append(make('tr'), ...names.map(n => make(tag,n)));
      const header = append(make('thead'), row(['Plazo',...dates.map(([d])=>dateLabel(d))],'th'));
      const body = append(make('tbody'), ...p.tenors.map((t,i)=>row([t,...dates.map(([,v])=>pct.format(v[i])+' %')],'td')));
      tableData.replaceChildren(header,body);
    }
    current.onchange=compare.onchange=render;render();
    return append(panel, controls, figure, table, source);
  }

  function press() {
    const panel = append(make('section', '', 'mk-panel'), make('h3','Noticias macroeconómicas'),
      make('p','Comunicados oficiales de política monetaria y economía. Titulares y enlaces en el idioma de la fuente.','mk-note'));
    const cols = make('div','','mk-news');
    for (const [name,{page,items}] of Object.entries(payload.macro.news)) {
      const part = append(make('div'), make('h4',name));
      const ul = make('ul','','mk-pairs');
      items.forEach(x=>ul.append(append(make('li'), make('span',dateLabel(x.stamp),'mk-note'),link(x.title,x.href))));
      if (items.length) part.append(ul);
      else part.append(make('p','Titulares no disponibles ahora.','mk-note'));
      part.append(link('Ver comunicados en la fuente',page)); cols.append(part);
    }
    return append(panel,cols);
  }

  function mount(container, id) {
    const config = payload.widgets[id];
    if (!config) return false;
    const root = append(make('div','','mk-block'), make('h2',config.title),make('p',config.intro,'mk-intro'),fixedCharts(config));
    if (id === 'macro' || id === 'bonos') root.append(curve());
    if (id === 'macro') root.append(press());
    container.replaceChildren(root);
    return true;
  }
  return {mount};
})();
