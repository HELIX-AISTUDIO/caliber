// Run after build_site.py. Requires playwright-core and Edge or CHROMIUM_PATH.
// Expected outputs come from the source records, never from the HTML calculator.
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const assert = require('node:assert/strict');
const {chromium} = require('playwright-core');
const base = path.join(__dirname, '..');
const load = file => JSON.parse(fs.readFileSync(path.join(base, 'data', file + '.json'), 'utf8'));
const plans = load('cost-seedance25');
const platforms = load('platforms');
const link = file => pathToFileURL(path.join(base, 'deploy', file + '.html')).href;
const tiers = plans.plans.flatMap(({platform, tier, credits}) => credits.map(c => ({
  platform, tier, key: [platform, tier, c.credits].join('/'), c
})));
const raw = tiers.filter(x => !x.c.modelUnsupported);
const seconds = plans.spec.secondsPerClip;
const months = {m:1, q:3, y:12};
const num = n => n.toLocaleString('zh-CN');
const yuan = n => '¥' + num(Math.round(n / 100));
const fullPrice = o => {
  const pennies = Math.floor((2 * o.fen * 60 + o.full * seconds) / (2 * o.full * seconds));
  return '¥' + (pennies / 100).toFixed(2);
};
const all = [];
let excluded = 0;
let cases = 0;
const counts = {};
for (const [period, length] of Object.entries(months)) {
  for (let spec = 0; spec < plans.canvasTests.columns.length; spec++) {
    const offers = [];
    const targets = new Set([1, 10, 30, 33, 34, 60, 10000]);
    const budgets = new Set([100, 30000, 100000, 300000]);
    for (const [id, {platform,tier,c,key}] of raw.entries()) {
      const reading = plans.canvasTests.rows[platform][spec];
      const amount = c[period === 'y' ? 'price' : period];
      if (typeof reading === 'string' || !amount || (reading.tier && reading.tier !== tier) ||
          (reading.period && reading.period !== period)) {
        excluded++;
        continue;
      }
      const fx = platforms[platform].currency === 'USD' ? Math.round(plans.fx.rate * 10000) : 10000;
      const fen = Math.floor((Math.round(amount * 100) * fx + 5000) / 10000);
      const quota = c[period+'Cr'] ?? c.credits;
      const rate = reading.credits ?? reading;
      const pooled = (platforms[platform].upfrontCreditPeriods || []).includes(period);
      const grants = pooled ? [quota * length] : Array(length).fill(quota);
      const full = grants.reduce((sum, grant) => sum + (grant - grant % rate) / rate, 0);
      const capacity = Math.floor(full / length);
      const offer = {id, key, platform, fen, capacity, full, rate, quota, total:quota * length,
        rem:quota - capacity * rate, pooled};
      offers.push(offer);
      counts[platform] = (counts[platform] || 0) + 1;
      if (capacity > 0) targets.add(capacity);
      targets.add(capacity + 1);
      budgets.add(fen);
      if (fen > 100) budgets.add(fen - 1);
    }
    const runs = [];
    for (const [byBudget, values] of [[false,targets],[true,budgets]]) {
      for (const value of values) {
        const sorted = offers.filter(o => byBudget ? o.fen <= value && o.capacity > 0 : o.capacity >= value)
          .sort((a,b) => byBudget ? b.capacity-a.capacity || a.fen-b.fen : a.fen-b.fen || b.capacity-a.capacity);
        const winners = new Map();
        for (const o of sorted) if (!winners.has(o.platform)) winners.set(o.platform,o.id);
        runs.push({byBudget,value,ids:[...winners.values()]});
        cases++;
      }
    }
    all.push({period,spec,offers,runs});
  }
}
console.log('Eligible combinations by platform',counts);
console.log('Eligible / missing or restricted / unsupported:',Object.values(counts).reduce((a,b)=>a+b,0),
  excluded, (tiers.length-raw.length)*all.length, 'Recommendations:', cases);
async function audit(browser) {
  const p = await browser.newPage({viewport:{width:1440,height:960}, locale:'zh-CN', reducedMotion:'reduce'});
  const errors = [];
  p.on('pageerror',e=>errors.push(e.message));
  await p.goto(link('index'));
  p.setDefaultTimeout(4000);
  await p.waitForSelector('#compare-rows tr[data-chart-plan]');
  for (const group of all) {
    await p.evaluate(({spec, period, offers, runs, seconds})=>{
      const el = id => document.getElementById(id);
      const change = (name,val) => {
        const radio = document.querySelector('#compare-form input[name="'+name+'"][value="'+val+'"]');
        radio.checked=true;
        radio.dispatchEvent(new Event('change',{bubbles:true}));
      };
      const fill = (field,value) => {
        const input=el(field);
        input.value=String(value);
        input.dispatchEvent(new Event('input',{bubbles:true}));
      };
      change('mode','target');
      change('period',period);
      change('model',spec - spec%2);
      change('resolution',spec%2);
      fill('compare-clips',30);
      const ids = () => [...document.querySelectorAll('#compare-rows > tr[data-chart-plan]')].map(r=>+r.dataset.chartPlan);
      if (el('compare-all').getAttribute('aria-expanded')!=='true') el('compare-all').click();
      const actual = ids().sort((a,b)=>a-b).join();
      const expected = offers.map(o=>o.id).join();
      if (actual!==expected) throw Error([spec,period,'all plans',actual,expected].join(' '));
      for (const o of offers) {
        const row = document.querySelector('#compare-rows [data-chart-plan="'+o.id+'"]');
        const n = x => x.toLocaleString('zh-CN');
        const metric = name => row.querySelector('[data-bar-metric="'+name+'"] > span').textContent;
        if (metric('pay')!=='¥'+n(Math.round(o.fen/100)) || metric('capacity')!==n(o.capacity*seconds/60)+' 分钟'
            || !row.querySelector('.compare-rate-cell').textContent.includes(n(o.rate*60/seconds))
            || !row.querySelector('.compare-membership-total').textContent.includes(n(o.total)+' 分')) {
          throw Error([spec,period,o.key,row.textContent].join(' '));
        }
      }
      el('compare-all').click();
      let budget=false;
      for (const run of runs) {
        if (budget!==run.byBudget) {
          budget=run.byBudget;
          change('mode',budget?'budget':'target');
        }
        fill(budget?'compare-budget':'compare-clips',budget ? run.value/100 : run.value);
        if (!budget && +el('compare-target').value !== run.value*seconds/60) throw Error('Unit conversion');
        const out=ids().join();
        if (out!==run.ids.join()) throw Error([spec,period,budget?'fen':'clips',run.value,out,'wanted',run.ids].join(' '));
      }
    }, {...group,seconds});
  }
  console.log('Browser ranking and exact thresholds passed.');
  await p.goto(link('cost'));
  // Price tables also include unranked plans such as unsupported entry tiers.
  const priceRows = await p.evaluate(()=>[...document.querySelectorAll('tr[data-membership]')].map(row=>[
    row.querySelector('[data-membership-credits]').dataset.membershipCredits,
    [...row.cells].slice(3).map(cell=>[cell.firstChild.textContent.trim(),cell.textContent])
  ]));
  assert.equal(priceRows.length,tiers.length);
  for (const [i,{key,c,platform}] of tiers.entries()) {
    assert.equal(priceRows[i][0],key);
    const prefix=platforms[platform].currency==='USD'?'$':'¥';
    for (const [j,[period,field,renew]] of [['m','m','mRenewal'],['q','q','qRenewal'],['y','price','renewal']].entries()) {
      const [cash,text]=priceRows[i][1][j];
      if (c[field]==null) {
        assert.ok(text.includes('未提供'),key+period);
        continue;
      }
      assert.equal(cash,prefix+num(c[field]),key+period);
      assert.ok(text.includes(c.priceDates?.[period] || plans.platformReview[platform].priceDate),key+period);
      if (c[renew]!=null) assert.ok(text.includes('续费 '+prefix+num(c[renew])),key+period);
    }
  }
  const checked = await p.evaluate(({all,seconds})=>{
    const el = id => document.getElementById(id);
    const cells=new Map([...document.querySelectorAll('[data-membership-credits]')].map(e=>[e.dataset.membershipCredits,e]));
    let size=0;
    for (const {spec,period,offers} of all) {
      el('membership-credit-period').value=period;
      el('membership-credit-spec').value=String(spec);
      el('membership-credit-spec').dispatchEvent(new Event('change',{bubbles:true}));
      for (const [key,cell] of cells) {
        const o=offers.find(x=>x.key===key);
        const text=cell.textContent.replaceAll(',','');
        if (!o) {
          if (/每月最多|本期最多|整期 [\d.]+ 分钟/.test(text)) throw Error('Unconfirmed capacity: '+key);
          continue;
        }
        const cap = o.capacity*seconds/60;
        const spent = o.pooled ? o.full*o.rate : o.capacity*o.rate;
        const rem = o.pooled ? o.total-spent : o.rem;
        const monthlyShown = o.pooled && o.capacity===0 ? text.includes('无法每月生成 1 条') : text.includes(cap+' 分钟');
        if (!monthlyShown || !text.includes(o.rate*60/seconds+' 积分/分钟') ||
            !text.includes('用 '+spent+' 分') || !text.includes('余 '+rem+' 分') ||
            (period!=='m' && !text.includes(o.full*seconds/60+' 分钟'))) throw Error([key,spec,period,text].join(' '));
        size++;
      }
    }
    return size;
  },{all,seconds});
  assert.equal(checked,all.reduce((n,g)=>n+g.offers.length,0));
  console.log('Membership ledger verified:',checked);
  const costs = await p.evaluate(({all,seconds})=>{
    const el=id=>document.getElementById(id);
    const countText=n=>n.toLocaleString('zh-CN');
    el('member-amount').value='1000000';
    el('member-amount').dispatchEvent(new Event('input',{bubbles:true}));
    let compared=0;
    for(const {spec,period,offers} of all){
      el('membership-credit-period').value=period;
      el('membership-credit-spec').value=String(spec);
      el('membership-credit-spec').dispatchEvent(new Event('change',{bubbles:true}));
      const expand=el('member-expand');
      if (!expand.hidden && expand.getAttribute('aria-expanded')!=='true') expand.click();
      const rows = [...el('member-plans').querySelectorAll('[data-member-plan]')];
      const possible=offers.filter(o=>o.capacity>0);
      if(rows.length!==possible.length) throw Error('membership budget coverage '+[spec,period,rows.length,possible.length]);
      for(const o of possible){
        const row=rows.find(r=>+r.dataset.memberPlan===o.id);
        const expected= Math.floor((o.fen*60*2+o.full*seconds)/(2*o.full*seconds));
        const cents=row?.querySelector('.member-minute-cost').textContent;
        const correct='¥'+countText(Math.floor(expected/100))+'.'+String(expected%100).padStart(2,'0')+'/分钟';
        if(cents!==correct)throw Error([o.key,spec,period,cents,correct].join(' '));
        compared++;
      }
      if(offers.some(o=>o.pooled && o.full && !o.capacity) && !el('member-status').textContent.includes('无法每月生成 1 条')) throw Error('Missing explanation of pooled allowance');
    }
    for(const row of document.querySelectorAll('.pt tr[data-p]')) {
      const cny=row.querySelector('td[data-l$="实付"]');
      const display='¥'+Math.floor(Number(row.dataset.p)+.5).toLocaleString('zh-CN');
      if(cny && cny.textContent.includes('$') && !cny.textContent.includes(display)) throw Error('Inconsistent rounding '+row.dataset.p+' '+cny.textContent);
    }
    return compared;
  },{all,seconds});
  console.log('Whole-clip budget estimates and unit prices verified:',costs);
  await p.goto(link('cycles'));
  for (const group of all.filter(g=>g.spec===0)) {
    for (const unit of ['m','p']) {
      const values=await p.evaluate(({period,unit})=>{
        document.querySelector('#cycSeg [data-k="'+period+'"]').click();
        document.querySelector('#capSeg2 [data-cap="'+unit+'"]').click();
        return [...document.querySelectorAll('#cycle-matrix tr.crow')].map(el=>[
          el.dataset.plat,...['pay','cap','cost'].map(name=>el.querySelector('[data-cycle-metric="'+name+'"] .cycle-number').textContent)]);
      },{period:group.period,unit});
      const arr=group.offers.map(o=>[o.platform,yuan(o.fen),num((unit==='m'?o.capacity:o.full)*seconds/60)+' 分钟',
        fullPrice(o)]);
      assert.deepEqual(values.sort(),arr.sort());
    }
  }
  console.log('Period rankings verified.');
  const ladder = await p.locator('#ladder tbody tr').evaluateAll(rows=>rows.map(row=>[...row.cells].map(td=>td.textContent.trim())));
  const years = all.find(g=>g.spec===0 && g.period==='y').offers;
  let previous=0;
  for (const [range,name,price,cap,unit] of ladder) {
    const [lower,upper=lower]=range.match(/\d+/g).map(Number);
    assert.equal(lower,previous+1,'Annual thresholds must not overlap or skip a clip');
    for (let n=lower;n<=upper;n++) {
      const winner=years.filter(o=>o.quota>=o.rate*n).sort((a,b)=>a.fen-b.fen||b.capacity-a.capacity)[0];
      assert.ok(winner && name.includes(winner.platform) && name.includes(raw[winner.id].tier),range+' '+name);
      assert.equal(price,yuan(winner.fen),range);
      assert.equal(cap,winner.capacity+' 条 · '+num(winner.capacity*seconds/60)+' 分钟');
      assert.equal(unit,fullPrice(winner));
    }
    previous=upper;
  }
  assert.equal(previous,Math.max(...years.map(o=>o.capacity)));
  console.log('Annual lowest cost for 1 through '+previous+' monthly clips verified.');

  const firstQuota = async () => {
    const id = await p.locator('#compare-rows [data-chart-plan]').first().getAttribute('data-chart-plan');
    return raw[Number(id)].c.credits;
  };
  await p.goto(link('index')+'?platform=Higgsfield&amount=30#benchmark-board');
  assert.equal(await firstQuota(),3000);
  await p.locator('#compare-options > summary').click();
  await p.locator('#tab-amount').click();
  const input = p.locator('#compare-clips');
  const mins = p.locator('#compare-target');
  assert.equal(await input.inputValue(),'30');
  assert.equal(await mins.inputValue(),'15');
  const chartId=raw.findIndex(o=>o.platform==='Higgsfield' && o.c.credits===3000);
  await p.locator('#compare-frontier-plot [data-chart-plan="'+chartId+'"]').evaluate(node=>node.click());
  const point = await p.locator('#compare-point-detail').textContent();
  const hg=all.find(g=>g.period==='m'&&g.spec===0).offers.find(o=>o.id===chartId);
  assert.ok(point.includes('按目标 '+fullPrice({...hg,full:30})+'/分钟') && point.includes('满产 '+fullPrice(hg)+'/分钟'),point);
  if (!await input.isVisible()) {
    await p.locator('#compare-options > summary').click();
    await p.locator('#tab-amount').click();
  }
  for (const value of ['', '0', '0.5', '10001']) {
    await input.fill(value);
    assert.equal(await mins.inputValue(),'');
    assert.equal(await p.locator('#compare-rows [data-chart-plan]').count(),0);
    assert.ok(await p.locator('#compare-amount-error').isVisible());
  }
  await input.fill('30');
  assert.equal(await firstQuota(),3000);
  await input.fill('33');
  assert.equal(await firstQuota(),3000);
  await input.fill('34');
  assert.equal(await firstQuota(),6000);
  await mins.fill('16.51');
  assert.equal(await input.inputValue(),'34');
  await mins.fill('30');
  assert.equal(await input.inputValue(),'60');
  assert.equal(await firstQuota(),6000);
  await p.locator('#compare-options > summary').click();
  await p.locator('#compare-grid [data-sort=capacity]').click();
  assert.equal(await firstQuota(),6000);
  await p.locator('[data-tier-toggle=Higgsfield]').click();
  const goal = p.locator('.compare-tier-expansion:not([hidden])');
  assert.match(await goal.innerText(), /5,400 分/);
  assert.match(await goal.innerText(), /还差 2,400 分/);
  const record = await p.locator('.compare-result-name').first().getAttribute('href');
  await p.goto(new URL(record,p.url()).href);
  const back = await p.locator('#membership-back').getAttribute('href');
  assert.equal(new URL(back,p.url()).searchParams.get('minutes'),'30');
  const workspace = new URL(link('compare'));
  for (const q of [3000,6000]) workspace.searchParams.append('plan','Higgsfield/Ultra/'+q);
  workspace.searchParams.set('minutes','30');
  await p.goto(workspace.href);
  assert.equal(await input.inputValue(),'60');
  assert.match(await p.locator('tr[data-metric=target-spent]').textContent(),/5,400/);
  assert.match(await p.locator('tr[data-metric=renewal]').textContent(),/129.*250/);
  await p.goto(link('index')+'?minutes=30#benchmark-board');
  const xyq = p.locator('#compare-rows > tr[data-chart-plan]').filter({hasText:'小云雀'});
  assert.match(await xyq.innerText(),/27,720/);
  assert.match(await xyq.innerText(),/720/);
  await p.locator('[data-tier-toggle=小云雀]').click();
  assert.match(await goal.innerText(),/21,600 分/);
  assert.match(await goal.innerText(),/还差 3,120 分/);
  for (const width of [360,390,540,541,768,1340]) {
    await p.setViewportSize({width,height:870});
    const panel=goal.locator('.compare-tier-panel');
    const fraction=await panel.evaluate(el=>el.offsetWidth/el.closest('table').offsetWidth);
    assert.ok(fraction>.90,'Narrow expanded table at '+width);
    assert.ok(await panel.evaluate(el=>[...el.querySelectorAll('.compare-tier-metric,.compare-tier-pick')].every(m=>m.scrollWidth<=m.clientWidth+1)), 'Overflow at '+width);
  }
  console.log('Verified clips, minutes, invalid input, ranking, ledger return trip, comparison and mobile expansion.');
  await p.goto(link('cost')+'?minutes=30&period=y#membership-higgsfield');
  assert.equal(await p.locator('#nv').inputValue(),'30');
  assert.equal(await p.locator('#segA .on').getAttribute('data-k'),'y');
  for (const {period,offers} of all.filter(g=>g.spec===0)) {
    // Independent enumeration by SKU and remaining demand (bounded to four accounts per SKU).
    let cheapest = Array(201).fill(Infinity);
    cheapest[0]=0;
    for(const o of offers){
      const last=cheapest.slice();
      for(let n=1;n<=200;n++) for(let k=1;k<=4;k++){
        cheapest[n]=Math.min(cheapest[n],last[Math.max(0,n-k*o.capacity)]+k*o.fen);
      }
    }
    const comparison=await p.evaluate(({period,seconds})=>{
      document.querySelector('#segA [data-k="'+period+'"]').click();
      const input=document.getElementById('nv');
      return Array.from({length:200},(_,index)=>{
        input.value=(index+1)*seconds/60;
        input.dispatchEvent(new Event('change',{bubbles:true}));
        const [one,multi]=document.querySelectorAll('#rec tr');
        return [one.textContent,multi.cells[2].textContent,multi.cells[1].textContent];
      });
    },{period,seconds});
    for (let count=1;count<=200;count++) {
      const [txt,combined,items]=comparison[count-1];
      assert.equal(combined,yuan(cheapest[count]),period+' '+count+' '+items);
      for (const multi of items.matchAll(/×\s*(\d+)\s*个账号/g)) assert.ok(Number(multi[1])<=4,items);
      const best=offers.filter(o=>o.capacity>=count).sort((a,b)=>a.fen-b.fen)[0];
      assert.ok(best ? (txt.includes(yuan(best.fen)) && txt.includes(best.platform)) : txt.includes('超出单账号产能'),period+count+txt);
    }
  }
  console.log('Advanced membership calculator verified for all 600 single and multi-account targets.');
  const deals = load('promotions').campaigns;
  for (const when of ['2026-12-12T12:00:00+08:00','2026-12-13T00:00:00+08:00','2026-12-15T00:00:00+08:00']) {
    await p.clock.setFixedTime(new Date(when));
    await p.goto(link('promotions'));
    for (const [col,res] of ['480p','720p'].entries()) {
      const available=deals.filter(d=>d.quotes && Date.parse(d.endsAt)>Date.parse(when));
      for (const period of ['', 'y','q']) {
        const unique=new Set();
        let count=0;
        for (const d of available) {
          const r=plans.canvasTests.rows[d.platform][col];
          if(typeof r==='string')continue;
          for (const quote of d.quotes) for (const [key,pay] of [['y','annual'],['q','quarterly']]) {
            if((period && period!==key) || !quote[pay] || (r.period && r.period!==key) || (r.tier && r.tier!==quote.tier))continue;
            count++;
            unique.add(d.platform);
          }
        }
        const message=await p.evaluate(({period,res})=>{
          for(const [field,value] of [['resolution',res],['period',period]]) {
            document.querySelector('input[name="promotion-'+field+'"][value="'+value+'"]').click();
          }
          return document.getElementById('promotion-ranking-status').textContent;
        },{period,res});
        assert.equal(message,unique.size+' 家上榜 · '+count+' 档活动',when+period+res+' '+message);
      }
    }
  }
  console.log('Promotion expiry dates and period filters verified.');
  assert.deepEqual(errors,[]);
  await p.close();
}
(async()=>{
  const b=await chromium.launch({executablePath:process.env.CHROMIUM_PATH || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  try {await audit(b);} finally {await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
