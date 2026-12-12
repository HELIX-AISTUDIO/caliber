  function bindMembershipLedger(onScopeChange) {
    const controls = document.getElementById('membership-credit-controls');
    const resolution = document.getElementById('membership-credit-spec');
    const billing = document.getElementById('membership-credit-period');
    const back = document.getElementById('membership-back');
    const plans = new Map(data.plans.map(plan => [plan.key, plan]));
    const cells = [...document.querySelectorAll('[data-membership-credits]')];

    function line(cell, text, tag = 'small') {
      const value = document.createElement(tag);
      value.textContent = text;
      cell.append(value);
    }

    function render(spec = Number(resolution.value), period = billing.value) {
      resolution.value = spec;
      billing.value = period;
      resolution.dispatchEvent(new Event('record-choice-sync'));
      billing.dispatchEvent(new Event('record-choice-sync'));
      controls.hidden = false;
      if (back) {
        const query = new URLSearchParams({model:spec - spec % 2, res:spec % 2, period});
        const previous = new URLSearchParams(location.search);
        const byBudget = previous.get('mode') === 'budget';
        const key = byBudget ? 'amount' : 'minutes';
        if (previous.has(key)) {
          query.set('mode', byBudget ? 'budget' : 'target');
          query.set(key, previous.get(key));
        }
        back.href = 'index.html?' + query + '#benchmark-board';
      }
      for (const cell of cells) {
        const plan = plans.get(cell.dataset.membershipCredits);
        if (!plan) continue;
        cell.replaceChildren();
        const allowance = allowanceAt(plan, period);
        if (!allowance) {
          line(cell, '无' + data.periods[period][0] + '报价');
          continue;
        }
        const offer = offerAt(plan, spec, period);
        if (!offer) {
          line(cell, allowanceText(allowance), 'strong');
          if (allowance.upfront) line(cell, '一次到账 ' + pointsText(allowance.periodCredits));
          line(cell, readingFor(plan, spec, period));
          if (plan.videoExampleSeconds) {
            const exampleRate = allowance.monthlyCredits * data.clipSeconds / plan.videoExampleSeconds;
            const clips = Math.floor(plan.videoExampleSeconds / data.clipSeconds);
            const used = Math.round(clips * data.clipSeconds * allowance.monthlyCredits / plan.videoExampleSeconds);
            line(cell, '官网最高视频示例约 ' + minuteCreditsText(exampleRate) + '（模型未注明）');
            line(cell, '该示例折合 ' + minutesText(clips) + ' · 用约 ' + pointsText(used)
              + ' · 余约 ' + pointsText(allowance.monthlyCredits - used));
          }
          if (plan.platform === 'PixTV') {
            const link = document.createElement('a');
            link.href = 'promotions.html#pixtv-720p-offer';
            link.textContent = '查看 720p 限时秒价估算';
            cell.append(link);
          } else if (spec === 0 && plan.platform === 'updream') {
            const link = document.createElement('a');
            const query = new URLSearchParams({model:'0', res:'1', period});
            link.href = data.recordsPage + '?' + query + '#' + plan.anchor;
            link.textContent = '查看标准版 720p 会员估算';
            cell.append(link);
          }
          continue;
        }
        if (offer.upfront) {
          line(cell, '一次到账 ' + pointsText(offer.periodCredits) + ' · ' + minuteCreditsText(offer.creditsPerClip), 'strong');
          line(cell, '整期 ' + minutesText(offer.periodCapacity) + ' · 用 ' + pointsText(offer.periodSpent)
            + ' · 余 ' + pointsText(offer.periodRemaining));
          line(cell, allowanceText(offer) + (periodOnly(offer) ? ' · ' + periodOnlyText(offer)
            : ' · 每月可持续生成 ' + minutesText(offer.capacity)));
          continue;
        }
        const approx = offer.sourceLabel === '会员示例折算' ? '约 ' : '';
        line(cell, allowanceText(offer) + ' · ' + approx + minuteCreditsText(offer.creditsPerClip), 'strong');
        line(cell, data.clipSeconds + ' 秒扣 ' + pointsText(offer.creditsPerClip) + ' · ' + countText(offer.capacity) + ' 条/月');
        line(cell, '每月最多 ' + minutesText(offer.capacity) + ' · 用 '
          + pointsText(offer.spent) + ' · 余 ' + pointsText(offer.remaining));
        if (offer.months > 1) line(cell, periodUsageText(offer));
      }
    }

    controls.addEventListener('change', () => {
      if (onScopeChange) onScopeChange(Number(resolution.value), billing.value);
      else render();
    });
    return render;
  }
