
(() => {
  const current = document.getElementById('campaign-live');
  const past = document.getElementById('campaign-expired');
  const unconfirmed = document.getElementById('campaign-unconfirmed');
  const unconfirmedList = unconfirmed.querySelector('.campaign-grid');
  const empty = document.getElementById('campaign-empty');
  const heading = document.getElementById('campaign-live-title');
  const nav = document.querySelector('.campaign-status-nav');
  const ranking = document.getElementById('promotion-ranking');
  const controls = document.getElementById('promotion-rank-controls');
  const search = document.getElementById('promotion-search');
  const filter = document.getElementById('compare-options');
  const sortMenu = document.getElementById('board-sort');
  const showAll = document.getElementById('compare-all');
  const summary = document.getElementById('promotion-summary');
  const reference = document.getElementById('promotion-reference');
  const rankTable = document.getElementById('promotion-rank-table');
  const rankStatus = document.getElementById('promotion-ranking-status');
  const rankEmpty = document.getElementById('promotion-rank-empty');
  const coverage = document.getElementById('promotion-ranking-coverage');
  const coverageLink = document.getElementById('promotion-coverage-link');
  const chart = document.getElementById('promotion-chart');
  const bars = document.getElementById('promotion-chart-bars');
  const formatPay = new Intl.NumberFormat('zh-CN', {style:'currency', currency:'CNY', maximumFractionDigits:0});
  const sortLabels = {pay:'首期实付', capacity:'月产能', rate:'积分/分钟', unit:'每分钟成本'};
  const offers = [...rankTable.querySelectorAll('[data-promotion-offer]')].map(row => ({
    ...row.dataset, row, pay: Number(row.dataset.pay), capacity: Number(row.dataset.capacity),
    unit: Number(row.dataset.unit), rate: Number(row.dataset.rate),
    payText: row.querySelector('.promotion-pay strong').textContent,
    capacityText: row.querySelector('.promotion-output strong').textContent,
    unitText: row.querySelector('.promotion-unit strong').textContent,
    tierButton: row.querySelector('.promotion-tier-toggle'),
    href: row.querySelector('.promotion-details-link').getAttribute('href'),
  }));
  const campaigns = Array.from(current.querySelectorAll('[data-campaign]'), card => ({
    card, end: Date.parse(card.dataset.endsAt), label: card.querySelector('[data-campaign-state]')
  }));
  const params = new URLSearchParams(location.search);
  let sortKey = Object.hasOwn(sortLabels, params.get('sort')) ? params.get('sort') : 'unit';
  let descending = params.get('direction') === 'desc';
  let all = params.get('all') === '1';
  let expanded = '';
  let activeIds = new Set();
  let timer;

  for (const [name, key] of [['promotion-resolution','res'], ['promotion-period','period'], ['promotion-provider','platform'], ['rank-view','view']]) {
    const requested = params.get(key);
    const option = [...controls.querySelectorAll('[name="' + name + '"]')].find(input => input.value === requested);
    if (option) option.checked = true;
  }
  search.value = params.get('q') || '';
  if (params.get('metric') === 'capacity') chart.querySelector('[value=capacity]').checked = true;
  function markSection() {
    const section = document.getElementById(location.hash.slice(1))?.closest('.campaign-page > section');
    const target = section?.id || ranking.id;
    for (const link of nav.querySelectorAll('a')) {
      if (link.hash === '#' + target) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    }
  }
  window.addEventListener('hashchange', markSection);

  function node(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text) element.textContent = text;
    return element;
  }

  function tierPanel(leader, group) {
    const row = node('tr', 'compare-tier-expansion');
    row.id = 'promotion-tier-panel';
    const cell = row.insertCell();
    cell.colSpan = 6;
    const panel = node('section', 'compare-tier-panel');
    panel.setAttribute('aria-label', leader.platformName + '活动档位');
    const heading = node('header');
    heading.append(node('h3', '', leader.platformName + ' · 活动档位'));
    const list = node('div', 'compare-tier-options');
    list.setAttribute('role', 'table');
    list.setAttribute('aria-label', leader.platformName + '活动档位明细');
    const labels = ['档位与周期', '首期实付', '月产能', '每分钟成本', '详情'];
    const headers = node('div', 'compare-tier-line compare-tier-labels');
    headers.setAttribute('role', 'row');
    headers.append(...labels.map(label => {
      const header = node('span', '', label);
      header.setAttribute('role', 'columnheader');
      return header;
    }));
    list.append(headers);
    for (const offer of group) {
      const line = node('div', 'compare-tier-line');
      line.classList.toggle('is-current', offer === leader);
      line.setAttribute('role', 'row');
      const identity = node('span', 'compare-tier-identity');
      identity.setAttribute('role', 'rowheader');
      identity.append(node('strong', 'compare-tier-name', offer.tier),
        node('span', 'compare-tier-points', (offer.billing === 'y' ? '年付' : '季付') + ' · '
          + offer.row.querySelector('.promotion-offer-window').textContent.trim()));
      line.append(identity);
      [offer.payText, offer.capacityText, offer.unitText].forEach((value, i) => {
        const metric = node('span', 'compare-tier-metric', value);
        metric.setAttribute('role', 'cell');
        metric.dataset.label = labels[i + 1];
        line.append(metric);
      });
      const more = node('span', 'compare-tier-pick');
      more.setAttribute('role', 'cell');
      const link = node('a', 'promotion-tier-source', '详情');
      link.href = offer.href;
      more.append(link);
      line.append(more);
      list.append(line);
    }
    panel.append(heading, list);
    cell.append(panel);
    return row;
  }

  function drawChart(matching) {
    const metric = chart.querySelector(':checked').value;
    const leading = matching.slice(0, 10);
    const top = Math.max(...leading.map(offer => offer[metric])) * 1.12 || 1;
    const format = metric === 'pay' ? value => formatPay.format(value)
      : value => value.toLocaleString('zh-CN', {maximumFractionDigits:1}) + ' 分钟';
    chart.querySelector('figcaption').textContent = sortLabels[metric] + (matching.length > 10 ? ' · 当前排名前 10 档' : '');
    bars.style.setProperty('--bar-count', leading.length);
    bars.dataset.barMetric = metric;
    const axis = node('div', 'compare-bar-y');
    for (let index = 0; index <= 4; index++) {
      const tick = node('span', '', format(top * (1 - index / 4)));
      tick.style.setProperty('--tick', index * 25 + '%');
      axis.append(tick);
    }
    const columns = node('div', 'compare-bar-columns');
    for (const offer of leading) {
      const link = node('a', 'compare-column');
      link.href = offer.href;
      const measure = node('span', 'compare-column-measure');
      measure.style.setProperty('--bar-height', offer[metric] * 100 / top + '%');
      measure.append(node('span', 'compare-column-value', metric === 'pay' ? offer.payText : offer.capacityText),
        node('span', 'compare-column-fill'));
      const label = node('span', 'compare-column-label');
      label.append(offer.row.querySelector('.comparison-mark').cloneNode(), node('span', '', offer.platformName),
        node('small', '', offer.tier + ' · ' + (offer.billing === 'y' ? '年付' : '季付')));
      link.append(measure, label);
      columns.append(link);
    }
    bars.replaceChildren(axis, columns);
  }

  function refreshRanking() {
    const resolution = controls.elements.namedItem('promotion-resolution').value;
    const period = controls.elements.namedItem('promotion-period').value;
    const provider = controls.elements.namedItem('promotion-provider').value;
    const view = controls.elements.namedItem('rank-view').value;
    const keyword = search.value.trim().normalize('NFKC').toLowerCase();
    const matching = offers.filter(offer => offer.resolution === resolution && activeIds.has(offer.promotionOffer)
      && (!period || offer.billing === period) && (!provider || offer.platform === provider)
      && (offer.platformName + ' ' + offer.tier).normalize('NFKC').toLowerCase().includes(keyword));
    matching.sort((a, b) => (descending ? b[sortKey] - a[sortKey] : a[sortKey] - b[sortKey]) || a.pay - b.pay);
    const groups = new Map();
    for (const offer of matching) {
      if (!groups.has(offer.platform)) groups.set(offer.platform, []);
      groups.get(offer.platform).push(offer);
    }
    const visible = all ? matching : [...groups.values()].map(group => group[0]);
    const defaultLabel = sortLabels[sortKey];
    sortMenu.querySelector('summary b').textContent = '按' + defaultLabel;
    for (const option of sortMenu.querySelectorAll('[data-order]')) {
      option.setAttribute('aria-pressed', String(option.dataset.order === sortKey && (option.dataset.direction === 'desc') === descending));
    }
    reference.textContent = reference.textContent.replace(/480p|720p/, resolution);
    filter.querySelector('#compare-filter-scope').textContent = offers.find(offer => offer.platform === provider)?.platformName || '全部平台';
    rankStatus.textContent = groups.size + ' 家上榜 · ' + matching.length + ' 档活动';
    ranking.querySelector('#promotion-order').textContent = defaultLabel + (descending ? '从高到低' : '从低到高');
    for (const button of rankTable.querySelectorAll('[data-sort]')) {
      const heading = button.closest('th');
      if (button.dataset.sort === sortKey) heading.setAttribute('aria-sort', descending ? 'descending' : 'ascending');
      else heading.removeAttribute('aria-sort');
    }
    showAll.hidden = view !== 'table' || matching.length <= groups.size;
    showAll.textContent = all ? '收起全部档位' : '查看全部 ' + matching.length + ' 个档位';
    showAll.setAttribute('aria-expanded', String(all));
    rankTable.hidden = view !== 'table' || !visible.length;
    chart.hidden = view !== 'chart' || !matching.length;
    rankEmpty.hidden = matching.length > 0;
    rankEmpty.textContent = keyword || provider || period ? '没有符合当前筛选条件的活动档位。可调整筛选或切换分辨率。'
      : '当前没有这个规格下可核算的有效活动。可切换分辨率或查看下方的活动明细。';
    summary.hidden = !matching.length;
    if (!matching.length) return;
    const best = matching.reduce((best, offer) => offer.unit < best.unit ? offer : best);
    summary.querySelector('#promotion-best-price').textContent = best.unitText + '/分钟';
    summary.querySelector('#promotion-best-plan').textContent = best.platformName + ' · ' + best.tier;
    summary.querySelector('#promotion-best-context').textContent = '首期实付 ' + best.payText + ' · 基础月产能 ' + best.capacityText;
    summary.querySelector('#promotion-best-link').href = best.href;
    if (!chart.hidden) drawChart(matching);
    const maxima = Object.fromEntries(['pay','capacity','unit'].map(key => [key, Math.max(...matching.map(offer => offer[key]))]));
    const output = [];
    visible.forEach((offer, index) => {
      const group = groups.get(offer.platform);
      const expandable = !all && group.length > 1;
      const open = expandable && expanded === offer.platform;
      offer.row.hidden = false;
      offer.row.classList.toggle('compare-tier-open', open);
      offer.row.querySelector('.promotion-position').textContent = String(index + 1).padStart(2, '0');
      offer.row.querySelector('.promotion-tier-plain').hidden = expandable;
      offer.tierButton.hidden = !expandable;
      offer.tierButton.querySelector('.compare-tier-count').textContent = '· ' + group.length + ' 个档位';
      offer.tierButton.setAttribute('aria-expanded', String(open));
      if (open) offer.tierButton.setAttribute('aria-controls', 'promotion-tier-panel');
      else offer.tierButton.removeAttribute('aria-controls');
      for (const key of Object.keys(maxima)) {
        offer.row.querySelector('[data-bar-metric="' + key + '"] i').style.width = (maxima[key] ? offer[key] / maxima[key] * 100 : 0) + '%';
      }
      output.push(offer.row);
      if (open) output.push(tierPanel(offer, group));
    });
    rankTable.tBodies[0].replaceChildren(...output);
  }

  function selectOrder(key, direction) {
    sortKey = key;
    descending = direction;
    expanded = '';
    refreshRanking();
  }

  controls.addEventListener('submit', event => event.preventDefault());
  ranking.addEventListener('change', event => {
    if (event.target === search) return;
    if (event.target.name === 'promotion-provider') {
      filter.open = false;
      filter.querySelector('summary').focus({preventScroll:true});
    }
    expanded = '';
    refreshRanking();
  });
  search.addEventListener('input', refreshRanking);
  ranking.querySelector('#promotion-reset').addEventListener('click', () => {
    controls.reset();
    chart.querySelector('[value=pay]').checked = true;
    all = false;
    selectOrder('unit', false);
    filter.open = false;
    filter.querySelector('summary').focus({preventScroll:true});
  });
  sortMenu.addEventListener('click', event => {
    const option = event.target.closest('[data-order]');
    if (!option) return;
    selectOrder(option.dataset.order, option.dataset.direction === 'desc');
    sortMenu.open = false;
    sortMenu.querySelector('summary').focus({preventScroll:true});
  });
  showAll.addEventListener('click', () => {
    all = !all;
    expanded = '';
    refreshRanking();
  });
  rankTable.addEventListener('click', event => {
    const order = event.target.closest('[data-sort]');
    if (order) {
      const key = order.dataset.sort;
      selectOrder(key, key === sortKey ? !descending : key === 'capacity');
      return;
    }
    const toggle = event.target.closest('.promotion-tier-toggle');
    if (!toggle) return;
    const provider = toggle.closest('tr').dataset.platform;
    expanded = expanded === provider ? '' : provider;
    refreshRanking();
    toggle.focus({preventScroll:true});
  });
  rankTable.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || !expanded) return;
    const toggle = rankTable.querySelector('[aria-expanded=true]');
    expanded = '';
    refreshRanking();
    toggle?.focus({preventScroll:true});
  });
  const share = ranking.querySelector('[data-share=promotion]');
  share.addEventListener('click', async () => {
    const url = new URL(location.href);
    url.hash = 'promotion-ranking';
    url.search = new URLSearchParams({
      res: controls.elements.namedItem('promotion-resolution').value,
      period: controls.elements.namedItem('promotion-period').value,
      platform: controls.elements.namedItem('promotion-provider').value,
      q: search.value.trim(),
      view: controls.elements.namedItem('rank-view').value,
      metric: chart.querySelector(':checked').value,
      sort: sortKey, direction: descending ? 'desc' : 'asc', all: all ? '1' : '0',
    });
    let result;
    try {
      await navigator.clipboard.writeText(url.href);
      result = '链接已复制';
    } catch {
      history.replaceState(null, '', url);
      result = '链接已放在地址栏';
    }
    ranking.querySelector('#promotion-share-status').textContent = result;
    share.textContent = result;
    setTimeout(() => { share.textContent = '复制榜单链接'; }, 2300);
  });

  function refreshCampaigns() {
    clearTimeout(timer);
    const now = Date.now();
    let next = Infinity;
    const archived = [];
    activeIds = new Set();

    for (const campaign of campaigns) {
      if (!Number.isFinite(campaign.end)) {
        if (campaign.card.parentElement !== unconfirmedList) unconfirmedList.append(campaign.card);
        continue;
      }
      const active = now < campaign.end;
      campaign.card.dataset.state = active ? 'active' : 'expired';
      campaign.label.textContent = active ? '有效期内' : '已结束';
      campaign.label.hidden = false;
      if (active) {
        activeIds.add(campaign.card.id);
        if (campaign.card.parentElement !== current) current.append(campaign.card);
        next = Math.min(next, campaign.end);
      } else {
        archived.push(campaign);
      }
    }

    archived.sort((a, b) => b.end - a.end).forEach(({card}, index) => {
      if (past.children[index] !== card) past.insertBefore(card, past.children[index] ?? null);
    });
    past.hidden = archived.length === 0;
    unconfirmed.hidden = unconfirmedList.childElementCount === 0;
    empty.hidden = activeIds.size > 0;
    heading.textContent = '当前活动';
    nav.querySelector('[data-campaign-count=active]').textContent = activeIds.size;
    nav.querySelector('[data-campaign-count=unconfirmed]').textContent = unconfirmedList.childElementCount;
    nav.querySelector('[data-campaign-unconfirmed]').hidden = unconfirmed.hidden;
    for (const row of coverage.querySelectorAll('[data-promotion-coverage]')) {
      const campaign = campaigns.find(item => item.card.id === row.dataset.promotionCoverage);
      row.hidden = !activeIds.has(campaign.card.id) && Number.isFinite(campaign.end);
    }
    coverageLink.hidden = coverage.hidden = !coverage.querySelector('li:not([hidden])');
    refreshRanking();
    markSection();
    if (Number.isFinite(next)) {
      timer = setTimeout(refreshCampaigns, Math.min(next - now, 2147483647));
    }
  }

  refreshCampaigns();
  window.addEventListener('pageshow', refreshCampaigns);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) refreshCampaigns();
  });
})();
