  const barsFigure = document.getElementById('compare-bar-figure');
  const bars = document.getElementById('compare-bars');
  const barsLabel = document.getElementById('compare-bar-label');
  const frontier = document.getElementById('compare-frontier');
  const plot = document.getElementById('compare-frontier-plot');
  const frontierList = document.getElementById('compare-frontier-list');
  const pointDetail = document.getElementById('compare-point-detail');
  const chartPlatforms = document.getElementById('compare-chart-platforms');
  const chartRoot = document.getElementById('compare-tool');
  const barFeedback = document.getElementById('compare-bar-feedback');
  const frontierFeedback = document.getElementById('compare-frontier-feedback');
  const barHelp = barFeedback?.textContent;
  const frontierHelp = frontierFeedback?.textContent;
  let currentPoints = [];
  let chartTarget = null;
  let selected = null;
  let chartPlatform = '';
  const coincidentPoints = new Map();

  function planName(offer) {
    return nameOf(offer.plan.platform) + ' ' + offer.plan.tier;
  }

  function tint(element, offer) {
    element.style.setProperty('--series', data.colors[offer.plan.platform]);
  }

  function platformLogo(offer) {
    const logo = document.createElement('i');
    logo.className = 'comparison-mark ' + data.logos[offer.plan.platform];
    logo.setAttribute('aria-hidden', 'true');
    return logo;
  }

  function axisMax(value) {
    const magnitude = 10 ** Math.floor(Math.log10(Math.max(1, value)));
    return magnitude * [1, 2, 2.5, 5, 10].find(step => step * magnitude >= value);
  }

  function clearCharts() {
    barsFigure.hidden = frontier.hidden = true;
    currentPoints = [];
  }

  function markPoint(offer) {
    const id = offer?.plan.id;
    for (const item of chartRoot.querySelectorAll('[data-chart-plan]')) {
      item.classList.toggle('compare-linked', item.dataset.chartPlan === String(id));
      if (item.tagName === 'BUTTON') {
        item.setAttribute('aria-pressed', String(item.dataset.chartPlan === String(selected?.plan.id)));
      }
    }
  }

  function revealRank(offer) {
    const selector = '[data-chart-plan="' + offer.plan.id + '"]';
    const pendingRow = !rows.querySelector(selector);
    if (table.hidden || pendingRow) {
      rankView.querySelector('[value=table]').checked = true;
      if (pendingRow) includeAll = true;
      render();
    }
    const row = rows.querySelector(selector);
    if (row) {
      drawPointDetail(offer);
      row.focus({preventScroll:true});
      row.scrollIntoView({block:'center'});
    }
  }

  function chartButton(offer, kind, label, action) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = kind;
    button.dataset.chartPlan = offer.plan.id;
    button.setAttribute('aria-label', label);
    button.setAttribute('aria-pressed', 'false');
    button.addEventListener('click', () => action(offer));
    return button;
  }

  function drawBars(ranked, byBudget) {
    bars.replaceChildren();
    barFeedback.textContent = barHelp;
    const leading = ranked.slice(0, 10);
    if (!chartView.checked || !leading.length) return;
    bars.dataset.barMetric = byBudget ? 'capacity' : 'pay';
    const valueOf = byBudget ? offer => outputMinutes(offer.capacity) : offer => offer.pay;
    const format = byBudget ? value => countText(value) + ' 分钟' : value => upfrontMoney.format(value);
    const top = axisMax(Math.max(...leading.map(valueOf)) * 1.06);
    barsLabel.textContent = (byBudget ? '每月约能生成多少分钟' : '首期实付 · 越低越省')
      + (ranked.length > leading.length ? ' · 显示前 ' + leading.length + ' 名' : '');
    const axis = document.createElement('div');
    axis.className = 'compare-bar-y';
    [top, top * .75, top * .5, top * .25, 0].forEach((value, index) => {
      const tick = document.createElement('span');
      tick.textContent = format(value);
      tick.style.setProperty('--tick', index * 25 + '%');
      axis.append(tick);
    });
    const columns = document.createElement('div');
    columns.className = 'compare-bar-columns';
    bars.style.setProperty('--bar-count', leading.length);
    leading.forEach(offer => {
      const value = valueOf(offer);
      const button = chartButton(offer, 'compare-column', planName(offer) + ' ' + format(value), revealRank);
      const measure = document.createElement('span');
      measure.className = 'compare-column-measure';
      measure.style.setProperty('--bar-height', value / top * 100 + '%');
      const exact = document.createElement('span');
      exact.className = 'compare-column-value';
      exact.textContent = format(value);
      const fill = document.createElement('span');
      fill.className = 'compare-column-fill';
      const label = document.createElement('span');
      label.className = 'compare-column-label';
      const brand = document.createElement('span');
      brand.textContent = nameOf(offer.plan.platform);
      const planTier = document.createElement('small');
      planTier.textContent = offer.plan.tier;
      label.append(platformLogo(offer), brand, planTier);
      measure.append(exact, fill);
      button.append(measure, label);
      columns.append(button);
    });
    bars.append(axis, columns);
    barsFigure.hidden = false;
  }

  function drawPointDetail(offer) {
    selected = offer;
    markPoint(offer);
    pointDetail.replaceChildren();
    pointDetail.hidden = !offer;
    if (!offer) return;
    const detail = document.createElement('div');
    const name = document.createElement('strong');
    name.append(platformLogo(offer), planName(offer));
    const summary = document.createElement('small');
    const useCost = chartTarget === null ? '' : offer.capacity < chartTarget
      ? ' · 未达每月 ' + countText(chartTarget) + ' 条'
      : ' · 按目标 ' + perClip.format(costForClips(offer, chartTarget * offer.months)) + '/分钟';
    summary.textContent = upfrontMoney.format(offer.pay) + ' 首期 · ' + minutesText(offer.capacity) + '/月'
      + useCost + ' · 满产 ' + perClip.format(fullMinuteCost(offer)) + '/分钟'
      + ' · ' + allowanceText(offer)
      + ' · ' + minuteCreditsText(offer.creditsPerClip)
      + ' · 做满用 ' + pointsText(offer.spent) + ' · 余 ' + pointsText(offer.remaining)
      + (offer.sourceLabel ? ' · ' + offer.sourceLabel + ' ' + offer.sourceDate : '');
    const link = document.createElement('button');
    link.type = 'button';
    link.textContent = '在榜单中查看';
    link.addEventListener('click', () => revealRank(offer));
    detail.append(name, summary);
    pointDetail.append(detail, link);
    const peers = coincidentPoints.get(offer.plan.id);
    if (!peers) return;
    const related = document.createElement('div');
    related.className = 'compare-point-peers';
    related.setAttribute('role', 'group');
    related.setAttribute('aria-label', '重合档位');
    const caption = document.createElement('span');
    caption.textContent = '重合档位';
    related.append(caption);
    for (const peer of peers) {
      const choice = document.createElement('button');
      choice.type = 'button';
      choice.dataset.pointPeer = peer.plan.id;
      choice.setAttribute('aria-pressed', String(peer === offer));
      choice.textContent = planName(peer);
      choice.addEventListener('click', () => {
        drawPointDetail(peer);
        pointDetail.querySelector('[data-point-peer="' + peer.plan.id + '"]')?.focus({preventScroll:true});
      });
      related.append(choice);
    }
    pointDetail.append(related);
  }

  function drawFrontier() {
    plot.replaceChildren();
    frontierList.replaceChildren();
    coincidentPoints.clear();
    frontierFeedback.textContent = frontierHelp;
    frontier.hidden = false;
    const hasPoints = currentPoints.length > 0;
    frontier.querySelector('.compare-frontier-layout').hidden = !hasPoints;
    frontier.querySelector('.compare-frontier-data').hidden = !hasPoints;
    chartPlatforms.hidden = !hasPoints;
    const note = document.getElementById('compare-frontier-note');
    if (!hasPoints) {
      drawPointDetail(null);
      note.textContent = '当前规格和周期没有可绘图的档位。';
      return;
    }
    const providers = [...new Set(currentPoints.map(offer => offer.plan.platform))];
    if (!providers.includes(chartPlatform)) chartPlatform = '';
    chartPlatforms.replaceChildren(...['', ...providers].map(platform => {
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.chartPlatform = platform;
      button.setAttribute('aria-pressed', String(platform === chartPlatform));
      button.textContent = platform ? nameOf(platform) : '全部平台';
      if (platform) button.style.setProperty('--series', data.colors[platform]);
      return button;
    }));
    const byUnit = frontier.querySelector('[name=frontier-metric]:checked').value === 'unit';
    const xValue = byUnit ? fullMinuteCost : offer => offer.pay;
    const shown = chartPlatform ? currentPoints.filter(offer => offer.plan.platform === chartPlatform) : currentPoints;
    const sorted = shown.slice().sort((a,b) => xValue(a) - xValue(b) || b.capacity - a.capacity);
    const least = xValue(sorted[0]);
    const most = xValue(sorted[sorted.length - 1]);
    const isLog = least > 0 && most / least >= 12;
    const low = isLog ? least / 1.17 : 0;
    const high = isLog ? most * 1.17 : axisMax(most * 1.05);
    const xPosition = value => (isLog ? Math.log(value / low) / Math.log(high / low) : value / high) * 100;
    const maxVolume = axisMax(Math.max(...sorted.map(offer => outputMinutes(offer.capacity))));
    const yPosition = offer => outputMinutes(offer.capacity) / maxVolume * 100;
    const leaders = [];
    for (const offer of sorted) {
      if (!leaders.length || offer.capacity > leaders[leaders.length - 1].capacity) leaders.push(offer);
    }
    note.textContent = '阶梯线表示同等支出或单价下的最高月产能。' + (chartTarget === null
      ? '单价按整期满产时长折算。' : '图中单价按满产计算，点选可对照每月 ' + countText(chartTarget) + ' 条的实际用量成本。');
    document.getElementById('compare-frontier-axis').textContent =
      (byUnit ? '满产每分钟成本（人民币）' : '首期实付（人民币）') + (isLog ? ' · 对数刻度' : '');
    document.getElementById('compare-frontier-count').textContent = '图中档位 · ' + sorted.length;
    document.getElementById('compare-frontier-y').textContent = [1, .75, .5, .25, 0].map(fraction => maxVolume * fraction).join('|');
    document.getElementById('compare-frontier-x').textContent = [0, .25, .5, .75, 1].map(fraction => {
      const tick = isLog ? low * (high / low) ** fraction : high * fraction;
      return byUnit ? perClip.format(tick) : upfrontMoney.format(tick);
    }).join('|');
    for (const id of ['compare-frontier-y', 'compare-frontier-x']) {
      const axis = document.getElementById(id);
      const ticks = axis.textContent.split('|').map((tick, index) => {
        const span = document.createElement('span');
        span.textContent = tick;
        span.style.setProperty('--tick', index * 25 + '%');
        return span;
      });
      axis.replaceChildren(...ticks);
    }
    const median = values => (values[(values.length - 1) >> 1] + values[values.length >> 1]) / 2;
    plot.style.setProperty('--mid-x', xPosition(median(sorted.map(xValue))) + '%');
    plot.style.setProperty('--mid-y', (100 - median(sorted.map(yPosition).sort((a,b) => a - b))) + '%');
    const zone = document.createElement('span');
    zone.className = 'compare-efficient-zone';
    zone.setAttribute('aria-hidden', 'true');
    if (sorted.length > 1) zone.textContent = (byUnit ? '低单价' : '低支出') + ' · 高产能';
    plot.append(zone);
    const namespace = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(namespace, 'svg');
    svg.setAttribute('viewBox', '0 0 100 100');
    svg.setAttribute('preserveAspectRatio', 'none');
    svg.setAttribute('aria-hidden', 'true');
    const line = document.createElementNS(namespace, 'path');
    line.setAttribute('vector-effect', 'non-scaling-stroke');
    const step = leaders.map((offer, index) => {
      const x = xPosition(xValue(offer));
      const y = 100 - yPosition(offer);
      return index ? 'H ' + x + ' V ' + y : 'M ' + x + ' ' + y;
    }).join(' ');
    line.setAttribute('d', step + ' H 100');
    svg.append(line);
    plot.append(svg);
    const onFrontier = new Set(leaders);
    const positions = new Map();
    for (const offer of sorted) {
      const key = xValue(offer) + '|' + offer.capacity;
      if (!positions.has(key)) positions.set(key, []);
      positions.get(key).push(offer);
    }
    for (const peers of positions.values()) {
      if (peers.length > 1) peers.forEach(offer => coincidentPoints.set(offer.plan.id, peers));
    }
    const select = offer => drawPointDetail(offer);
    for (const offer of [...sorted.filter(offer => !onFrontier.has(offer)), ...leaders]) {
      const peers = coincidentPoints.get(offer.plan.id);
      const label = planName(offer) + '，约 ' + minutesText(offer.capacity) + '/月' + (peers ? '，与其他档位重合' : '');
      const dot = chartButton(offer, 'compare-plot-point', label, select);
      tint(dot, offer);
      if (peers) dot.dataset.coincident = peers.length;
      dot.classList.toggle('compare-on-frontier', onFrontier.has(offer));
      dot.style.left = xPosition(xValue(offer)) + '%';
      dot.style.bottom = yPosition(offer) + '%';
      plot.append(dot);
    }
    for (const offer of sorted) {
      const row = chartButton(offer, 'compare-frontier-item', planName(offer) + '，约 ' + minutesText(offer.capacity) + '/月', select);
      tint(row, offer);
      const name = document.createElement('span');
      name.textContent = planName(offer);
      const values = document.createElement('span');
      values.textContent = (byUnit ? perClip.format(xValue(offer)) + '/分钟' : upfrontMoney.format(offer.pay))
        + ' · ' + minutesText(offer.capacity) + '/月';
      row.append(name, values);
      frontierList.append(row);
    }
    drawPointDetail(shown.find(offer => offer.plan.id === selected?.plan.id) || null);
  }

  function renderCharts(offers, ranked, byBudget, targetCount) {
    chartTarget = targetCount;
    currentPoints = offers.filter(monthlyViable);
    if (chartView.checked) drawBars(ranked, byBudget);
    drawFrontier();
  }

  frontier?.addEventListener('change', drawFrontier);
  chartPlatforms?.addEventListener('click', event => {
    const button = event.target.closest('[data-chart-platform]');
    if (!button) return;
    chartPlatform = button.dataset.chartPlatform;
    drawFrontier();
    chartPlatforms.querySelector('[aria-pressed=true]')?.focus({preventScroll:true});
  });
  function chartPreview(item, offer) {
    const inBars = item.matches('.compare-column');
    if (!inBars && !item.matches('.compare-plot-point,.compare-frontier-item')) return;
    const message = offer ? planName(offer) + ' · ' + upfrontMoney.format(offer.pay) + ' 首期 · '
      + minutesText(offer.capacity) + '/月 · '
      + minuteCreditsText(offer.creditsPerClip) + ' · 月满产用 ' + pointsText(offer.spent) : (inBars ? barHelp : frontierHelp);
    (inBars ? barFeedback : frontierFeedback).textContent = message;
  }

  for (const eventType of ['pointerover', 'focusin']) {
    chartRoot.addEventListener(eventType, event => {
      const item = event.target.closest('[data-chart-plan]');
      if (item) {
        const offer = currentPoints.find(offer => String(offer.plan.id) === item.dataset.chartPlan);
        if (offer) {
          markPoint(offer);
          chartPreview(item, offer);
        }
      }
    });
  }
  for (const eventType of ['pointerout', 'focusout']) {
    chartRoot.addEventListener(eventType, event => {
      const item = event.target.closest('[data-chart-plan]');
      if (item && !item.contains(event.relatedTarget) && (eventType !== 'pointerout' || !item.matches(':focus-visible'))) {
        markPoint(selected);
        chartPreview(item, null);
      }
    });
  }
