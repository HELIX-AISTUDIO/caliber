  const pickerSearch = document.getElementById('workspace-search');
  const pickerPlatforms = document.getElementById('workspace-platforms');
  const pickerGrid = document.getElementById('workspace-plan-grid');
  const pickerMore = document.getElementById('workspace-plan-more');
  const pickerClear = document.getElementById('workspace-search-clear');
  const onlyQualified = document.getElementById('workspace-qualified');
  const pickerShortcuts = document.getElementById('workspace-shortcuts');
  const workspacePicker = document.getElementById('workspace-picker');
  const workspaceEdit = document.getElementById('workspace-edit');
  const workspaceActions = document.getElementById('workspace-result-actions');
  const workspaceTitleCount = document.getElementById('workspace-title-count');
  const platformFilter = document.getElementById('workspace-platform-filter');
  const platformLabel = document.getElementById('workspace-platform-label');
  const resultViews = document.getElementById('workspace-result-views');
  const differencePanel = document.getElementById('workspace-difference');
  const baselineOptions = document.getElementById('workspace-baseline-options');
  const differenceValues = document.getElementById('workspace-difference-values');
  const pickerPageSize = 12;
  let workspaceEditing = picked.size < 2;
  let baselineId = data.plans.find(plan => plan.key === query.get('base'))?.id;
  let pickerPlatform = '';
  let pickerExpanded = false;
  let pickerCatalog = [];

  function workspacePlan(plan, spec) {
    return {
      plan,
      quote: plan.periods[period.value],
      allowance: allowanceAt(plan, period.value),
      reading: readingFor(plan, spec, period.value),
      offer: offerAt(plan, spec, period.value),
    };
  }

  function pickerNode(tag, className, label) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (label != null) node.textContent = label;
    if (tag === 'button') node.type = 'button';
    return node;
  }

  function syncWorkspaceView(ready) {
    const editing = workspaceEditing || !ready;
    workspacePicker.hidden = !editing;
    workspaceActions.hidden = !ready;
    workspaceEdit.textContent = editing ? '完成选档' : '调整档位';
    workspaceEdit.setAttribute('aria-expanded', String(editing));
    workspaceTitleCount.textContent = '已选 ' + picked.size + ' / ' + pickLimit;
    pickedBar.hidden = !editing || picked.size === 0;
  }

  function showWorkspaceResult() {
    if (selection.hidden) return;
    workspaceEditing = false;
    syncWorkspaceView(true);
    selectionTitle.focus({preventScroll:true});
    selection.scrollIntoView({block:'start'});
  }

  function filterResultMetrics() {
    const view = resultViews.querySelector(':checked').value;
    const topMetrics = ['pay', 'capacity', 'unit'];
    const costs = ['pay', 'unit', 'clip-cost', 'renewal', 'quoted'];
    differencePanel.hidden = view !== 'overview';
    for (const row of selectionTable.querySelectorAll('[data-metric]')) {
      row.hidden = view === 'overview' ? !topMetrics.includes(row.dataset.metric)
        : view === 'credits' && costs.includes(row.dataset.metric);
    }
    syncSelectionScroll();
  }

  function rememberComparison() {
    if (!selection.hidden) history.replaceState(null, '', stateLink(true, true));
  }

  function renderWorkspaceDifference(choices, fits, minuteCost) {
    if (!choices.some(({plan}) => plan.id === baselineId)) baselineId = choices[0].plan.id;
    const label = ({plan, quote}) => {
      const name = nameOf(plan.platform) + ' ' + plan.tier;
      return quote ? name + ' · ' + countText(quote[1]) + ' 分/月' : name;
    };
    const unitFor = ({offer}) => offer && fits(offer) ? minuteCost(offer) : null;
    const capacityFor = ({offer}) => offer ? outputMinutes(offer.capacity) : null;
    const payFor = ({quote}) => quote?.[0] ?? null;
    const moneyDelta = (value, baseline) => {
      const delta = value - baseline;
      return Math.abs(delta) < .5 ? '实付接近' : (delta > 0 ? '多 ' : '少 ') + upfrontMoney.format(Math.abs(delta));
    };
    const metrics = [
      ['首期实付', payFor, moneyDelta],
      ['月产能', capacityFor, (value, baseline) => value === baseline ? '相同' :
        (value > baseline ? '多 ' : '少 ') + minuteDuration(Math.abs(value - baseline))],
      ['每分钟成本', unitFor, (value, baseline) => Math.abs(value - baseline) < .005 ? '接近' :
        (value > baseline ? '高 ' : '低 ') + perClip.format(Math.abs(value - baseline)) + '/分钟'],
    ];
    function drawDeltas() {
      const base = choices.find(({plan}) => plan.id === baselineId);
      const reference = pickerNode('div', 'workspace-difference-base');
      const unit = unitFor(base);
      const pay = payFor(base);
      reference.append(
        pickerNode('span', 'workspace-difference-name', label(base)),
        pickerNode('strong', 'workspace-difference-number', unit !== null ? perClip.format(unit)
          : pay !== null ? upfrontMoney.format(pay) : '—'),
        pickerNode('small', '', unit !== null ? '基准每分钟成本' : '基准首期实付'),
      );
      const others = pickerNode('ul', 'workspace-difference-list');
      for (const choice of choices.filter(({plan}) => plan.id !== baselineId)) {
        const item = pickerNode('li', '');
        item.append(pickerNode('strong', '', label(choice)));
        const values = pickerNode('dl', 'workspace-delta-metrics');
        for (const [name, valueOf, format] of metrics) {
          const value = valueOf(choice), baseValue = valueOf(base);
          const pair = pickerNode('div', '');
          pair.append(pickerNode('dt', '', name), pickerNode('dd', '', value === null || baseValue === null
            ? '暂无可比值' : value === baseValue ? '相同' : format(value, baseValue)));
          values.append(pair);
        }
        item.append(values);
        others.append(item);
      }
      differenceValues.replaceChildren(reference, others);
    }
    baselineOptions.replaceChildren(...choices.map(choice => {
      const control = pickerNode('label', '');
      const radio = pickerNode('input', '');
      radio.type = 'radio';
      radio.name = 'workspace-baseline';
      radio.value = String(choice.plan.id);
      radio.checked = choice.plan.id === baselineId;
      radio.addEventListener('change', () => {
        baselineId = choice.plan.id;
        drawDeltas();
        rememberComparison();
      });
      control.append(radio, pickerNode('span', '', label(choice)));
      return control;
    }));
    drawDeltas();
  }

  function drawPickerPlatforms() {
    const counts = new Map();
    for (const {plan} of pickerCatalog) counts.set(plan.platform, (counts.get(plan.platform) || 0) + 1);
    pickerPlatforms.replaceChildren(...['', ...Object.keys(data.readings)].map(key => {
      const filter = pickerNode('button', 'workspace-platform');
      filter.dataset.workspacePlatform = key;
      filter.setAttribute('aria-pressed', String(key === pickerPlatform));
      if (key) filter.append(platformLogo({plan:{platform:key}}));
      filter.append(pickerNode('span', '', key ? nameOf(key) : '全部平台'),
        pickerNode('small', '', key ? counts.get(key) || 0 : pickerCatalog.length));
      return filter;
    }));
  }

  function drawPickerPlans() {
    const normal = text => text.normalize('NFKC').toLowerCase().replace(/[\s,，·]+/g, '');
    const keywords = pickerSearch.value.trim().split(/\s+/).map(normal).filter(Boolean);
    const matching = pickerCatalog.filter(({plan, quote, qualifies}) => {
      if (onlyQualified.checked && !onlyQualified.disabled && !qualifies) return false;
      if (pickerPlatform && plan.platform !== pickerPlatform) return false;
      const credits = quote?.[1] ?? Object.values(plan.periods)[0][1];
      const index = normal(nameOf(plan.platform) + plan.tier + credits);
      return keywords.every(keyword => index.includes(keyword));
    });
    const visible = pickerExpanded ? matching : matching.slice(0, pickerPageSize);
    document.getElementById('workspace-plan-status').textContent = matching.length
      ? (visible.length < matching.length ? '显示 ' + visible.length + ' / ' : '') + matching.length + ' 个档位'
      : '没有匹配档位。可以更换关键词或选择全部平台。';
    pickerMore.hidden = matching.length <= pickerPageSize;
    pickerClear.hidden = !keywords.length && !pickerPlatform && !onlyQualified.checked;
    pickerMore.textContent = pickerExpanded ? '收起档位列表' : '显示全部 ' + matching.length + ' 个档位';
    pickerMore.setAttribute('aria-expanded', String(pickerExpanded && !pickerMore.hidden));
    const inputValid = document.getElementById('workspace-picker-error').hidden;
    pickerGrid.replaceChildren(...visible.map(({plan, quote, allowance, reading, offer, qualifies}) => {
      const active = picked.has(plan.id);
      const card = pickerNode('button', 'workspace-plan');
      card.dataset.workspacePlan = plan.id;
      card.setAttribute('aria-pressed', String(active));
      card.disabled = !active && picked.size >= pickLimit;
      const label = pickerNode('span', 'workspace-plan-label');
      label.append(pickerNode('b', '', nameOf(plan.platform) + ' · ' + plan.tier));
      const dated = priceNote(plan, period.value);
      const availability = allowance ? allowanceText(allowance) : '无' + data.periods[period.value][0];
      const capacity = offer ? ' · ' + minutesText(offer.capacity) + '/月' : '';
      label.append(pickerNode('small', '', availability + capacity + (quote && typeof reading === 'string' ? ' · 扣分待核实' : '')));
      if (dated) label.append(pickerNode('small', '', dated));
      if (offer && !qualifies && inputValid) {
        const reason = mode.value === 'budget' ? (offer.pay > budget.valueAsNumber ? '超预算' : '额度不足') : '未达用量';
        label.append(pickerNode('small', 'workspace-shortfall', reason));
      }
      const identity = pickerNode('span', 'workspace-plan-identity');
      identity.append(platformLogo({plan}), label);
      const price = pickerNode('span', 'workspace-plan-price', quote ? upfrontMoney.format(quote[0]) : '—');
      price.setAttribute('aria-label', quote ? '首期实付 ' + upfrontMoney.format(quote[0]) : '暂无报价');
      const action = pickerNode('i', 'workspace-pick-icon');
      action.setAttribute('aria-hidden', 'true');
      card.append(identity, price, action);
      return card;
    }));
  }

  function syncWorkspaceTray(spec) {
    pickedCount.textContent = picked.size + ' / ' + pickLimit;
    pickedCount.setAttribute('aria-label', '已选 ' + picked.size + ' 档，共可选 ' + pickLimit + ' 档');
    pickedOpen.disabled = selection.hidden;
    pickedOpen.firstChild.nodeValue = picked.size < 2 ? '再选一档' : (selection.hidden ? '请检查条件' : '查看对比');
    pickedClear.hidden = picked.size === 0;
    pickedPlans.replaceChildren(...[...picked].map(id => {
      const {plan, quote, allowance} = workspacePlan(data.plans[id], spec);
      const name = nameOf(plan.platform) + ' · ' + plan.tier;
      const credits = allowance ? allowanceText(allowance) : '无' + data.periods[period.value][0];
      const meta = quote ? upfrontMoney.format(quote[0]) + ' · ' + credits : credits;
      const remove = pickerNode('button', 'workspace-tray-plan');
      remove.dataset.removePlan = id;
      remove.setAttribute('aria-label', '移除 ' + name + '，' + credits);
      const info = pickerNode('span', 'workspace-tray-plan-info');
      info.append(pickerNode('b', '', name), pickerNode('small', '', meta));
      const close = pickerNode('i', 'workspace-tray-remove');
      close.setAttribute('aria-hidden', 'true');
      remove.append(platformLogo({plan}), info, close);
      return remove;
    }));
  }

  function renderWorkspacePicker(spec, scope, byBudget, fits, issue) {
    pickerCatalog = data.plans.map(plan => workspacePlan(plan, spec))
      .map(item => ({...item, qualifies: Boolean(!issue && item.offer && fits(item.offer))}))
      .sort((a,b) => Number(b.qualifies) - Number(a.qualifies)
        || (a.quote?.[0] ?? Infinity) - (b.quote?.[0] ?? Infinity) || a.plan.id - b.plan.id);
    document.getElementById('workspace-picker-scope').textContent = scope;
    const pickerError = document.getElementById('workspace-picker-error');
    pickerError.hidden = !issue;
    pickerError.textContent = issue;
    onlyQualified.disabled = Boolean(issue);
    drawPickerPlatforms();
    drawPickerPlans();
    pickerShortcuts.replaceChildren();
    if (issue || picked.size) return;
    const eligible = pickerCatalog.filter(item => item.qualifies);
    if (byBudget) eligible.sort((a,b) => b.offer.capacity - a.offer.capacity || a.quote[0] - b.quote[0]);
    const first = eligible[0];
    const other = first && eligible.find(item => item.plan.platform !== first.plan.platform);
    const upgrade = first && eligible.find(item => item.plan.platform === first.plan.platform && item.plan.id !== first.plan.id);
    for (const [label, next] of [['比两家平台', other], ['比同平台两档', upgrade]]) {
      if (!next) continue;
      const button = pickerNode('button', 'workspace-shortcut');
      button.dataset.workspacePair = first.plan.id + ',' + next.plan.id;
      const firstName = planName(first.offer);
      const nextName = planName(next.offer);
      const description = firstName === nextName
        ? firstName + ' · ' + first.quote[1].toLocaleString('zh-CN') + ' / ' + next.quote[1].toLocaleString('zh-CN') + ' 分/月'
        : firstName + ' / ' + nextName;
      const marks = pickerNode('span', 'workspace-shortcut-marks');
      marks.append(platformLogo(first), platformLogo(next));
      const copy = pickerNode('span', 'workspace-shortcut-copy');
      copy.append(pickerNode('b', '', label), pickerNode('small', '', description));
      const arrow = pickerNode('i', 'workspace-arrow');
      arrow.setAttribute('aria-hidden', 'true');
      button.append(marks, copy, arrow);
      pickerShortcuts.append(button);
    }
    if (!pickerShortcuts.childElementCount) return;
    const manual = pickerNode('button', 'workspace-shortcut workspace-shortcut-manual');
    manual.dataset.workspaceManual = '';
    const copy = pickerNode('span', 'workspace-shortcut-copy');
    copy.append(pickerNode('b', '', '自己选档位'), pickerNode('small', '', '按平台、档位或积分搜索，最多可选 4 档。'));
    const arrow = pickerNode('i', 'workspace-arrow');
    arrow.setAttribute('aria-hidden', 'true');
    manual.append(copy, arrow);
    pickerShortcuts.append(manual);
  }

  function bindWorkspacePicker() {
    const requestedView = [...resultViews.querySelectorAll('input')].find(input => input.value === query.get('result'));
    if (requestedView) requestedView.checked = true;
    onlyQualified.addEventListener('change', () => {
      pickerExpanded = false;
      drawPickerPlans();
    });
    pickerSearch.addEventListener('input', () => {
      pickerExpanded = false;
      drawPickerPlans();
    });
    pickerPlatforms.addEventListener('click', event => {
      const filter = event.target.closest('[data-workspace-platform]');
      if (!filter) return;
      pickerPlatform = filter.dataset.workspacePlatform;
      platformLabel.textContent = pickerPlatform ? nameOf(pickerPlatform) : '全部平台';
      pickerExpanded = false;
      for (const button of pickerPlatforms.querySelectorAll('button')) {
        button.setAttribute('aria-pressed', String(button === filter));
      }
      drawPickerPlans();
      platformFilter.open = false;
      platformFilter.querySelector('summary').focus({preventScroll:true});
    });
    platformFilter.addEventListener('keydown', event => {
      if (event.key !== 'Escape' || !platformFilter.open) return;
      event.preventDefault();
      platformFilter.open = false;
      platformFilter.querySelector('summary').focus({preventScroll:true});
    });
    document.addEventListener('pointerdown', event => {
      if (platformFilter.open && !platformFilter.contains(event.target)) platformFilter.open = false;
    });
    pickerGrid.addEventListener('click', event => {
      const card = event.target.closest('[data-workspace-plan]');
      if (!card) return;
      const id = Number(card.dataset.workspacePlan);
      if (picked.has(id)) picked.delete(id);
      else if (picked.size < pickLimit) picked.add(id);
      render();
      pickerGrid.querySelector('[data-workspace-plan="' + id + '"]')?.focus({preventScroll:true});
    });
    pickerMore.addEventListener('click', () => {
      pickerExpanded = !pickerExpanded;
      drawPickerPlans();
    });
    pickerClear.addEventListener('click', () => {
      pickerSearch.value = '';
      pickerPlatform = '';
      platformLabel.textContent = '全部平台';
      onlyQualified.checked = false;
      drawPickerPlatforms();
      pickerExpanded = false;
      drawPickerPlans();
      pickerSearch.focus();
    });
    workspaceEdit.addEventListener('click', () => {
      if (workspaceEditing) {
        showWorkspaceResult();
        return;
      }
      workspaceEditing = true;
      syncWorkspaceView(true);
      workspacePicker.scrollIntoView({block:'start'});
      pickerSearch.focus({preventScroll:true});
    });
    resultViews.addEventListener('change', () => {
      filterResultMetrics();
      rememberComparison();
    });
    pickerShortcuts.addEventListener('click', event => {
      if (event.target.closest('[data-workspace-manual]')) {
        pickerSearch.focus();
        return;
      }
      const shortcut = event.target.closest('[data-workspace-pair]');
      if (!shortcut || picked.size) return;
      for (const id of shortcut.dataset.workspacePair.split(',')) picked.add(Number(id));
      render();
      pickedOpen.click();
    });
  }
