(() => {
  const root = document.getElementById('events-root');
  if (!root) return;

  const list = document.getElementById('events-list');
  const empty = document.getElementById('events-empty');
  const controls = document.getElementById('events-controls');
  const search = document.getElementById('events-search');
  const platformMenu = document.getElementById('events-platform-menu');
  const platformScope = document.getElementById('events-platform-scope');
  const resetBtn = document.getElementById('events-reset');
  const liveRegion = document.getElementById('events-announce');
  const matchCount = document.getElementById('events-match');
  const soon = document.getElementById('events-soon');

  const dialog = document.getElementById('event-dialog');
  const dialogCover = document.getElementById('event-dialog-cover');
  const dialogMark = document.getElementById('event-dialog-mark');
  const dialogKicker = document.getElementById('event-dialog-kicker');
  const dialogTitle = document.getElementById('event-dialog-title');
  const dialogSub = document.getElementById('event-dialog-sub');
  const dialogBody = document.getElementById('event-dialog-body');
  const dialogClose = document.getElementById('event-dialog-close');

  const URGENT_MS = 72 * 3600 * 1000;
  let activeTab = 'live';
  let timer;
  let lastTrigger = null;

  const shelfMarks = new Map();
  for (const shelf of list.querySelectorAll('[data-platform-shelf]')) {
    const mark = shelf.querySelector('.platform-shelf-mark .comparison-mark, .platform-shelf-mark .arena-ext-mark');
    if (mark) shelfMarks.set(shelf.dataset.platformShelf, mark);
  }

  const items = [...list.querySelectorAll('[data-event-card]')].map(el => ({
    el,
    id: el.id,
    order: Number(el.dataset.order || 0),
    platform: el.dataset.platform || '',
    platformName: el.dataset.platformName || '',
    provider: el.dataset.provider || '',
    catLabel: el.dataset.catLabel || '',
    format: el.dataset.format || '',
    fee: el.dataset.fee || '',
    category: el.dataset.category || '',
    title: el.dataset.title || '',
    start: el.dataset.startsAt ? Date.parse(el.dataset.startsAt) : NaN,
    end: el.dataset.endsAt ? Date.parse(el.dataset.endsAt) : NaN,
    alwaysLive: el.dataset.alwaysLive === 'true',
    ongoingLabel: el.dataset.ongoingLabel || '进行中',
    deadlineLabel: el.dataset.deadlineLabel || '',
    prize: el.dataset.prize || '',
    cover: el.dataset.cover || '',
    url: el.dataset.sourceUrl || '',
    searchText: (el.dataset.search || '').toLowerCase(),
    remain: el.querySelector('[data-event-remain]'),
    detailTpl: el.querySelector('template[data-event-detail]'),
  }));

  const params = new URLSearchParams(location.search);
  const reqStatus = params.get('status');
  if (reqStatus === 'archived' || reqStatus === 'past') {
    activeTab = 'archived';
  }
  const reqType = params.get('type') || '';
  const typeInput = [...controls.querySelectorAll('[name="event-category"]')].find(el => el.value === reqType);
  if (typeInput) typeInput.checked = true;

  const reqPlat = params.get('platform') || '';
  const platInput = [...controls.querySelectorAll('[name="event-platform"]')].find(el => el.value === reqPlat);
  if (platInput) platInput.checked = true;

  search.value = params.get('q') || '';
  soon.setAttribute('aria-pressed', String(activeTab === 'live' && params.get('soon') === '1'));

  function formatLiveStatus(ms) {
    if (ms <= 0) return '已结束';
    const totalMinutes = Math.max(1, Math.floor(ms / 60000));
    const totalHours = Math.floor(totalMinutes / 60);
    const minutes = totalMinutes % 60;
    const days = Math.floor(totalMinutes / 1440);
    const hours = Math.floor((totalMinutes % 1440) / 60);
    if (days >= 3) return '进行中 · ' + days + ' 天后结束';
    if (days >= 1) return '进行中 · 剩 ' + days + ' 天 ' + hours + ' 小时';
    if (totalHours >= 1) return '进行中 · 剩 ' + totalHours + ' 小时 ' + minutes + ' 分';
    return '进行中 · 剩 ' + totalMinutes + ' 分钟';
  }

  function formatUpcomingStatus(ms) {
    const totalMinutes = Math.max(1, Math.floor(ms / 60000));
    const totalHours = Math.floor(totalMinutes / 60);
    const days = Math.floor(totalMinutes / 1440);
    if (days >= 1) return '即将开始 · ' + days + ' 天后';
    if (totalHours >= 1) return '即将开始 · ' + totalHours + ' 小时后';
    return '即将开始 · ' + totalMinutes + ' 分钟后';
  }

  function currentCategory() {
    return controls.querySelector('[name="event-category"]:checked')?.value || '';
  }

  function currentPlatform() {
    return controls.querySelector('[name="event-platform"]:checked')?.value || '';
  }

  function matchesFilter(item, category, platform, query) {
    if (category && item.category !== category) return false;
    if (platform && item.platform !== platform) return false;
    if (query) {
      const tokens = query.split(/\s+/).filter(Boolean);
      if (!tokens.every(tok => item.searchText.includes(tok))) return false;
    }
    return true;
  }

  function refresh() {
    clearTimeout(timer);
    const now = Date.now();
    const category = currentCategory();
    const platform = currentPlatform();
    const query = search.value.trim().toLowerCase();

    const checkedPlat = controls.querySelector('[name="event-platform"]:checked');
    platformScope.textContent = checkedPlat?.dataset.label || '全部平台';
    const closingOnly = activeTab === 'live' && soon.getAttribute('aria-pressed') === 'true';
    soon.hidden = activeTab !== 'live';
    resetBtn.hidden = !(category || platform || query || closingOnly);

    const groups = { live: [], archived: [] };
    let nextTick = 60000;

    for (const item of items) {
      const hasStart = Number.isFinite(item.start);
      const hasEnd = Number.isFinite(item.end);
      let bucket = 'live';
      let state = 'active';
      let text = item.ongoingLabel;

      if (item.alwaysLive) {
        bucket = 'live';
        state = 'active';
        text = item.ongoingLabel;
      } else if (hasEnd && now >= item.end) {
        bucket = 'archived';
        state = 'expired';
        text = '已结束';
      } else if (hasStart && now < item.start) {
        bucket = 'live';
        state = 'upcoming';
        text = formatUpcomingStatus(item.start - now);
        nextTick = Math.min(nextTick, Math.max(1000, item.start - now));
      } else {
        const remain = hasEnd ? item.end - now : Infinity;
        state = remain <= URGENT_MS ? 'closing' : 'active';
        text = Number.isFinite(remain) ? formatLiveStatus(remain) : item.ongoingLabel;
        if (Number.isFinite(remain)) {
          nextTick = Math.min(nextTick, Math.max(1000, remain));
        }
      }

      item.bucket = bucket;
      item.state = state;
      item.statusText = text;
      item.el.dataset.state = state;
      if (item.remain) item.remain.textContent = text;
      groups[bucket].push(item);
    }

    root.querySelector('[data-count=live]').textContent = String(groups.live.length);
    root.querySelector('[data-count=archived]').textContent = String(groups.archived.length);

    for (const btn of controls.querySelectorAll('[data-tab]')) {
      btn.setAttribute('aria-pressed', String(btn.dataset.tab === activeTab));
    }

    const ordered = [...groups[activeTab]].sort((a, b) => {
      if (activeTab === 'archived') return (b.end || 0) - (a.end || 0);
      return a.order - b.order;
    });

    const visible = ordered.filter(it => (!closingOnly || it.state === 'closing') && matchesFilter(it, category, platform, query));
    matchCount.textContent = new Set(visible.map(it => it.platform)).size + ' 家平台 · ' + visible.length + ' 场' +
      (activeTab === 'archived' ? '往期赛事' : '当前赛事');
    const visibleSet = new Set(visible);
    const shelves = [...list.querySelectorAll('[data-platform-shelf]')];

    for (const item of items) {
      item.el.hidden = !visibleSet.has(item);
    }

    for (const shelf of shelves) {
      const pkey = shelf.dataset.platformShelf;
      const grid = shelf.querySelector('[data-shelf-grid]');
      const badge = shelf.querySelector('[data-shelf-count]');
      const shelfItems = visible.filter(it => it.platform === pkey);
      shelfItems.forEach((item, idx) => {
        if (grid.children[idx] !== item.el) {
          grid.insertBefore(item.el, grid.children[idx] ?? null);
        }
      });
      if (badge) badge.textContent = String(shelfItems.length);
      shelf.hidden = shelfItems.length === 0;
    }

    empty.hidden = visible.length > 0;
    timer = setTimeout(refresh, Math.min(nextTick, 60000));
  }

  function openDetail(item, triggerEl) {
    if (!item || !dialog) return;
    lastTrigger = triggerEl || item.el.querySelector('[data-open-event]');
    if (dialogCover && item.cover) {
      dialogCover.src = item.cover;
    }
    dialogMark.replaceChildren();
    const markNode = shelfMarks.get(item.platform);
    if (markNode) {
      dialogMark.append(markNode.cloneNode(true));
    }
    dialogKicker.textContent = [item.provider, item.catLabel, item.format].filter(Boolean).join(' · ');
    dialogTitle.textContent = item.title;
    dialogSub.textContent = [
      item.statusText,
      item.alwaysLive ? '' : '截稿 ' + item.deadlineLabel,
      item.fee ? '报名' + item.fee : '',
    ].filter(Boolean).join(' · ');

    dialogBody.replaceChildren();
    if (item.detailTpl) {
      const frag = item.detailTpl.content.cloneNode(true);
      const calBtn = frag.querySelector('.event-cal-btn');
      if (calBtn && (item.state === 'expired' || item.alwaysLive)) calBtn.hidden = true;
      dialogBody.append(frag);
    }

    if (typeof dialog.showModal === 'function') {
      if (!dialog.open) dialog.showModal();
    } else {
      dialog.setAttribute('open', '');
    }
    dialogClose.focus({ preventScroll: true });
  }

  function closeDetail() {
    if (!dialog || !dialog.open) return;
    if (typeof dialog.close === 'function') dialog.close();
    else dialog.removeAttribute('open');
    if (lastTrigger) lastTrigger.focus({ preventScroll: true });
  }

  function escapeIcs(text) {
    return String(text || '')
      .replace(/\\/g, '\\\\')
      .replace(/\r?\n/g, '\\n')
      .replace(/;/g, '\\;')
      .replace(/,/g, '\\,');
  }

  function toIcsUtc(dateMs) {
    return new Date(dateMs).toISOString().replace(/[-:]/g, '').replace(/\.\d{3}Z$/, 'Z');
  }

  function downloadIcs(item) {
    if (!Number.isFinite(item.end)) return;
    const startMs = item.end - 3600 * 1000;
    const summary = item.title + '（截稿）';
    const desc = [
      '奖池：' + item.prize,
      '截稿：' + item.deadlineLabel,
      item.url ? '官方入口：' + item.url : '',
      '来源：CALIBER 赛事活动',
    ].filter(Boolean).join('\n');
    const lines = [
      'BEGIN:VCALENDAR',
      'VERSION:2.0',
      'PRODID:-//HELIX AI Studio//CALIBER Events//ZH',
      'CALSCALE:GREGORIAN',
      'BEGIN:VEVENT',
      'UID:' + item.id + '@caliber.helix',
      'DTSTAMP:' + toIcsUtc(Date.now()),
      'DTSTART:' + toIcsUtc(startMs),
      'DTEND:' + toIcsUtc(item.end),
      'SUMMARY:' + escapeIcs(summary),
      'DESCRIPTION:' + escapeIcs(desc),
      item.url ? 'URL:' + item.url : '',
      'BEGIN:VALARM',
      'ACTION:DISPLAY',
      'DESCRIPTION:' + escapeIcs(summary + ' 还有 24 小时截稿'),
      'TRIGGER;RELATED=END:-P1D',
      'END:VALARM',
      'END:VEVENT',
      'END:VCALENDAR',
    ].filter(Boolean);

    const blob = new Blob([lines.join('\r\n') + '\r\n'], { type: 'text/calendar;charset=utf-8' });
    const href = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = href;
    a.download = item.id + '.ics';
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(href), 2000);
    if (liveRegion) liveRegion.textContent = '已导出日历提醒：' + item.title;
  }

  function openHashTarget() {
    if (location.hash.length <= 1) return;
    const targetId = location.hash.slice(1);
    const item = items.find(it => it.id === targetId);
    if (!item) return;
    if (item.bucket && item.bucket !== activeTab) {
      activeTab = item.bucket;
      refresh();
    }
    openDetail(item);
  }

  controls.addEventListener('submit', event => event.preventDefault());
  soon.addEventListener('click', () => {
    soon.setAttribute('aria-pressed', String(soon.getAttribute('aria-pressed') !== 'true'));
    refresh();
  });
  controls.addEventListener('click', event => {
    const tab = event.target.closest('[data-tab]');
    if (!tab) return;
    activeTab = tab.dataset.tab;
    soon.setAttribute('aria-pressed', 'false');
    refresh();
  });
  controls.addEventListener('change', event => {
    if (event.target.name === 'event-platform') {
      platformMenu.open = false;
      platformMenu.querySelector('summary').focus({ preventScroll: true });
    }
    refresh();
  });
  search.addEventListener('input', refresh);

  function resetFilters() {
    controls.reset();
    soon.setAttribute('aria-pressed', 'false');
    refresh();
    search.focus({preventScroll:true});
  }
  resetBtn.addEventListener('click', resetFilters);
  document.getElementById('events-clear-empty')?.addEventListener('click', resetFilters);

  list.addEventListener('click', event => {
    if (event.target.closest('.arena-go')) return;
    const trigger = event.target.closest('[data-open-event]');
    if (!trigger) return;
    const item = items.find(c => c.id === trigger.dataset.openEvent);
    if (item) openDetail(item, trigger);
  });

  dialogClose.addEventListener('click', closeDetail);
  dialog.addEventListener('click', event => {
    if (event.target === dialog) {
      closeDetail();
      return;
    }
    const calBtn = event.target.closest('[data-ics-id]');
    if (calBtn) {
      const item = items.find(c => c.id === calBtn.dataset.icsId);
      if (item) {
        downloadIcs(item);
        const orig = calBtn.textContent;
        calBtn.textContent = '已导出 .ics';
        setTimeout(() => { calBtn.textContent = orig; }, 2000);
      }
    }
  });
  dialog.addEventListener('close', () => {
    if (lastTrigger) lastTrigger.focus({ preventScroll: true });
  });

  refresh();
  openHashTarget();
  window.addEventListener('hashchange', openHashTarget);
  window.addEventListener('pageshow', refresh);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) refresh();
  });
})();
