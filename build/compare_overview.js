  const overview = document.getElementById('benchmark-overview');
  const profile = document.querySelector('.benchmark-profile');
  const profileToggle = document.getElementById('profile-toggle');
  const profileCalculation = document.getElementById('profile-calculation');
  const expandOverview = document.querySelector('.overview-expand');
  expandOverview?.addEventListener('click', () => {
    const providers = document.getElementById('overview-providers');
    providers.hidden = !providers.hidden;
    expandOverview.setAttribute('aria-expanded', String(!providers.hidden));
  });
  profileToggle?.addEventListener('click', () => {
    profileCalculation.hidden = !profileCalculation.hidden;
    profileToggle.setAttribute('aria-expanded', String(!profileCalculation.hidden));
  });

  function drawProfile(leaders, byBudget, scope) {
    const sample = [...leaders.values()].slice(0, 3);
    document.getElementById('profile-title').textContent = scope.issue
      ? '调整榜单条件'
      : byBudget ? money.format(scope.amount) + ' 内的月产能'
      : '每月 ' + minuteDuration(scope.amount) + ' 的首期实付';
    const rounding = !byBudget && !scope.issue && outputMinutes(scope.targetTasks) > scope.amount
      ? ' · 按 ' + minutesText(scope.targetTasks) + ' 计' : '';
    document.getElementById('profile-scope').textContent = scope.specName + ' · ' + scope.cycle[0]
      + (!byBudget && !scope.issue ? ' · ' + countText(scope.targetTasks) + ' 条' : '') + rounding;
    const evidence = document.getElementById('profile-evidence');
    const first = sample[0];
    profileToggle.hidden = evidence.hidden = !first;
    if (first) {
      evidence.href = recordHref(first.plan);
      const count = byBudget ? first.capacity : scope.targetTasks;
      const used = count * first.creditsPerClip;
      const measurements = [
        [first.upfront ? '月均基础积分' : '每月基础积分', pointsText(first.monthlyCredits)],
        ['每分钟积分', minuteCreditsText(first.creditsPerClip)],
        [data.clipSeconds + ' 秒扣分', pointsText(first.creditsPerClip)],
        [countText(count) + ' 条的用分', pointsText(used)],
        ['按此用量余分', pointsText(first.monthlyCredits - used)],
      ];
      if (count < first.capacity) {
        measurements.push(['每月最多', minutesText(first.capacity) + '（' + countText(first.capacity) + ' 条）'],
          ['做满用分', pointsText(first.spent)]);
      }
      if (first.months > 1) {
        measurements.push(['全周期额度与产能', periodUsageText(first)]);
      }
      document.getElementById('profile-metrics').replaceChildren(...measurements.map(([key, value]) => {
        const pair = document.createElement('div');
        if (key === '全周期额度与产能') pair.className = 'profile-period-usage';
        const label = document.createElement('dt');
        const metric = document.createElement('dd');
        label.textContent = key;
        metric.textContent = value;
        pair.append(label, metric);
        return pair;
      }));
    } else {
      profileCalculation.hidden = true;
      profileToggle.setAttribute('aria-expanded', 'false');
    }
    const rows = document.getElementById('profile-rows');
    rows.replaceChildren(...sample.map((offer, index) => {
      const value = byBudget ? countText(outputMinutes(offer.capacity)) : upfrontMoney.format(offer.pay);
      const label = '查看 ' + planName(offer) + '，' + value + (byBudget ? ' 分钟/月' : '');
      const button = chartButton(offer, 'profile-row', label, revealRank);
      const identity = document.createElement('span');
      identity.className = 'profile-identity';
      const name = document.createElement('span');
      name.className = 'profile-name';
      name.append(platformLogo(offer), nameOf(offer.plan.platform));
      const tier = document.createElement('small');
      tier.textContent = [offer.plan.tier, offer.priceNote, offer.sourceLabel].filter(Boolean).join(' · ');
      identity.append(name, tier);
      const amount = document.createElement('strong');
      amount.textContent = value;
      const unit = document.createElement('span');
      unit.textContent = byBudget ? '分钟/月' : '';
      if (index > 0) {
        button.classList.add('profile-alternative');
        const rank = document.createElement('span');
        rank.className = 'profile-rank';
        rank.textContent = String(index + 1).padStart(2, '0');
        const metric = document.createElement('span');
        metric.className = 'profile-alt-metric';
        metric.append(amount, unit);
        button.append(rank, identity, metric);
        return button;
      }
      button.classList.add('profile-feature');
      const caption = document.createElement('span');
      caption.className = 'profile-caption';
      caption.textContent = byBudget ? '预算内最多可生成 · 分钟/月' : '达标最低实付';
      const used = (byBudget ? offer.capacity : scope.targetTasks) * offer.creditsPerClip;
      const gauge = document.createElement('span');
      gauge.className = 'profile-gauge';
      amount.classList.toggle('profile-wide-value', value.length > 5);
      const share = used / offer.monthlyCredits;
      const tape = document.createElement('span');
      tape.className = 'profile-credit-meter';
      tape.setAttribute('aria-hidden', 'true');
      tape.style.setProperty('--fill', share * 270 + 'deg');
      const percentage = document.createElement('small');
      percentage.className = 'profile-percent';
      percentage.textContent = '月积分用量 ' + (share * 100).toLocaleString('zh-CN', {maximumFractionDigits: 1}) + '%';
      gauge.append(tape, amount, caption, percentage);
      const credits = document.createElement('span');
      credits.className = 'profile-credit-labels';
      const consumed = document.createElement('span');
      consumed.textContent = '预计用 ' + pointsText(used);
      const rate = document.createElement('strong');
      rate.textContent = minuteCreditsText(offer.creditsPerClip);
      const granted = document.createElement('span');
      granted.textContent = allowanceText(offer);
      const minuteCost = document.createElement('span');
      minuteCost.className = 'profile-minute-cost';
      const delivered = byBudget ? offer.periodCapacity : scope.targetTasks * offer.months;
      minuteCost.textContent = perClip.format(costForClips(offer, delivered)) + '/分钟';
      credits.append(minuteCost, rate, consumed, granted);
      button.setAttribute('aria-label', label + '，' + percentage.textContent + '，' + minuteCost.textContent);
      button.append(gauge, credits, identity);
      return button;
    }));
    if (!sample.length) rows.textContent = scope.issue || '当前条件下暂无可比较的档位。';
    profile.hidden = false;
  }

  function overviewReference(platform, available, spec) {
    const price = data.priceExamples?.[platform];
    if (price) return {...price, action: '查看活动估算'};
    const standard720 = 1;
    if (platform !== 'updream' || (available.length && spec !== standard720)) return null;

    const plans = data.plans.filter(plan => plan.platform === platform);
    for (const cycle of new Set([period.value, 'm'])) {
      const alternatives = plans.map(plan => offerAt(plan, standard720, cycle)).filter(Boolean);
      if (!alternatives.length) continue;
      const counts = alternatives.map(offer => offer.capacity);
      const min = Math.min(...counts);
      const max = Math.max(...counts);
      const range = min === max ? countText(max) : countText(min) + '–' + countText(max);
      const minutes = min === max ? countText(outputMinutes(max))
        : countText(outputMinutes(min)) + '–' + countText(outputMinutes(max));
      return {
        detail: '标准版 720p · 约 ' + minutes + ' 分钟/月（' + range + ' 条）',
        href: recordHref(alternatives[0].plan, {model:'0', res:'1', period:cycle}),
        action: '查看' + data.periods[cycle][0] + '估算',
      };
    }
    return null;
  }

  function drawOverview(offers, leaders, rankBy, byBudget, scope) {
    drawProfile(leaders, byBudget, scope);
    const caseList = document.getElementById('overview-cases');
    const providerList = document.getElementById('overview-platforms');
    const measure = byBudget ? '预算' : '用量';
    const resultFor = offer => byBudget ? minutesText(offer.capacity) + '/月' : upfrontMoney.format(offer.pay);
    overview.hidden = false;
    document.getElementById('overview-usage-title').textContent = byBudget ? '常用预算' : '常用月用量';
    document.getElementById('overview-provider-title').textContent = byBudget ? '各平台预算内产能' : '各平台达标档位';
    document.getElementById('overview-scope').textContent = scope.specName + ' · ' + scope.cycle[0];

    const ordered = offers.slice().sort(rankBy);
    const choices = [...presets].map(preset => Number(byBudget ? preset.dataset.budget : preset.dataset.target)).filter(Boolean);
    caseList.replaceChildren(...choices.map(amount => {
      const best = ordered.find(offer => byBudget ? offer.capacity > 0 && offer.pay <= amount
        : offer.capacity >= tasksForMinutes(amount));
      const item = document.createElement('button');
      item.type = 'button';
      item.className = 'overview-case';
      item.setAttribute('aria-pressed', String(scope.amount === amount));
      const header = document.createElement('span');
      header.className = 'overview-case-label';
      header.textContent = byBudget ? money.format(amount) + ' 以内' : minuteDuration(amount) + ' · ' + countText(tasksForMinutes(amount)) + ' 条/月';
      const metric = document.createElement('strong');
      if (!best) metric.className = 'overview-case-empty';
      metric.textContent = best ? resultFor(best) : '暂无档位';
      const detail = document.createElement('span');
      detail.className = 'overview-case-detail';
      if (best) detail.append(platformLogo(best), planName(best));
      else detail.textContent = '查看这一' + measure + '的覆盖情况';
      item.append(header, metric, detail);
      item.addEventListener('click', () => {
        (byBudget ? budget : target).value = amount;
        rowPlans.clear();
        sort = null;
        rankView.querySelector('[value=table]').checked = true;
        render();
        result.focus({preventScroll:true});
        document.getElementById('benchmark-board').scrollIntoView();
      });
      return item;
    }));

    const providers = [...leaders.keys(), ...Object.keys(data.readings).filter(platform => !leaders.has(platform))]
      .filter(matchesPlatform);
    const availability = document.createElement('div');
    availability.className = 'overview-availability';
    providerList.replaceChildren();
    for (const platform of providers) {
      const leader = leaders.get(platform);
      const reading = data.readings[platform][scope.spec];
      const available = offers.filter(offer => offer.plan.platform === platform);
      const reference = leader ? null : overviewReference(platform, available, scope.spec);
      const item = document.createElement(leader ? 'button' : 'a');
      item.className = leader ? 'overview-platform' : 'overview-platform overview-platform-unavailable';
      const heading = document.createElement('span');
      heading.className = 'overview-platform-name';
      heading.append(platformLogo({plan: {platform}}), nameOf(platform));
      const detail = document.createElement('small');
      detail.textContent = leader
        ? [leader.plan.tier, leader.priceNote, leader.sourceLabel].filter(Boolean).join(' · ')
        : (typeof reading === 'string' ? reading : available.length
          ? (scope.issue ? '请输入有效' + measure : byBudget ? '预算内暂无可出片档位' : '暂无达标档位')
          : reading.period ? '仅' + data.periods[reading.period][0] + '有参考价' : '无此周期');
      item.append(heading);
      if (leader) {
        const metric = document.createElement('strong');
        metric.textContent = resultFor(leader);
        item.append(metric);
        item.type = 'button';
        item.addEventListener('click', () => revealRank(leader));
        providerList.append(item);
      } else {
        const quote = data.plans.find(plan => plan.platform === platform);
        item.href = reference?.href || recordHref(quote);
        if (reference) {
          item.classList.add('overview-platform-reference');
          detail.textContent = reference.detail;
          const action = document.createElement('span');
          action.className = 'overview-reference-link';
          action.textContent = reference.action;
          item.append(detail, action);
        }
        availability.append(item);
      }
      if (!reference) item.append(detail);
    }
    if (availability.childElementCount) providerList.append(availability);
    if (!providers.length) providerList.textContent = '没有匹配的平台。';
  }
