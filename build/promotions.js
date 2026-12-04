
(() => {
  const current = document.getElementById('campaign-live');
  const past = document.getElementById('campaign-expired');
  const unconfirmed = document.getElementById('campaign-unconfirmed');
  const unconfirmedList = unconfirmed.querySelector('.campaign-grid');
  const empty = document.getElementById('campaign-empty');
  const heading = document.getElementById('campaign-live-title');
  const nav = document.querySelector('.campaign-status-nav');
  const campaigns = Array.from(current.querySelectorAll('[data-campaign]'), card => ({
    card, end: Date.parse(card.dataset.endsAt), label: card.querySelector('[data-campaign-state]')
  }));
  let timer;

  function refreshCampaigns() {
    clearTimeout(timer);
    const now = Date.now();
    let next = Infinity;
    const archived = [];
    let activeCount = 0;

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
        activeCount++;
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
    empty.hidden = activeCount > 0;
    heading.textContent = '当前活动';
    nav.querySelector('[data-campaign-count=active]').textContent = activeCount;
    nav.querySelector('[data-campaign-count=unconfirmed]').textContent = unconfirmedList.childElementCount;
    nav.querySelector('[data-campaign-unconfirmed]').hidden = unconfirmed.hidden;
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
