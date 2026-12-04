
(() => {
  if (!HTMLElement.prototype.showPopover) return;

  function node(tag, cls, text) {
    const element = document.createElement(tag);
    if (cls) element.className = cls;
    if (text) element.textContent = text;
    if (tag === 'button') element.type = 'button';
    return element;
  }

  for (const select of document.querySelectorAll('.record-filter select')) {
    const original = select.closest('label');
    const label = original.firstChild.textContent.trim();
    const wrapper = node('div', 'record-choice');
    const trigger = node('button', 'record-choice-trigger');
    const value = node('strong');
    const caret = node('i', 'record-choice-caret');
    caret.setAttribute('aria-hidden', 'true');
    trigger.append(node('span', '', label), value, caret);
    trigger.setAttribute('aria-expanded', 'false');
    trigger.setAttribute('aria-haspopup', 'dialog');

    const panel = node('div', 'record-choice-panel');
    panel.id = select.id + '-picker';
    panel.setAttribute('popover', 'auto');
    panel.setAttribute('role', 'dialog');
    const header = node('div', 'record-choice-heading');
    const heading = node('strong', '', label);
    heading.id = panel.id + '-title';
    panel.setAttribute('aria-labelledby', heading.id);
    trigger.setAttribute('aria-controls', panel.id);
    trigger.setAttribute('popovertarget', panel.id);
    const close = node('button', 'filter-popover-close');
    close.setAttribute('aria-label', '关闭' + label + '选择');
    header.append(heading, close);

    const list = node('div', 'record-choice-options');
    list.setAttribute('role', 'listbox');
    list.setAttribute('aria-labelledby', heading.id);
    const options = [...select.options].map(option => {
      const choice = node('button', 'record-choice-option');
      choice.setAttribute('role', 'option');
      choice.tabIndex = -1;
      choice.disabled = option.disabled;
      const check = node('i', 'filter-check');
      check.setAttribute('aria-hidden', 'true');
      choice.append(node('span', '', option.label), check);
      choice.addEventListener('click', () => {
        select.value = option.value;
        select.dispatchEvent(new Event('change', {bubbles: true}));
        dismiss();
      });
      list.append(choice);
      return choice;
    });
    panel.append(header, list);
    original.before(wrapper);
    wrapper.append(original, trigger, panel);
    original.hidden = true;

    function syncValue() {
      value.textContent = select.selectedOptions[0]?.label || '';
      options.forEach((item, index) => item.setAttribute('aria-selected', String(index === select.selectedIndex)));
    }

    function place() {
      if (!panel.matches(':popover-open')) return;
      const rect = trigger.getBoundingClientRect();
      const gap = 8;
      const viewportWidth = document.documentElement.clientWidth;
      const viewportHeight = document.documentElement.clientHeight;
      if (!rect.width || rect.bottom < 0 || rect.top > viewportHeight) {
        panel.hidePopover();
        return;
      }
      const below = viewportHeight - rect.bottom - 2 * gap;
      const above = rect.top - 2 * gap;
      const openAbove = below < Math.min(panel.scrollHeight, 390) && above > below;
      panel.style.maxHeight = Math.max(88, openAbove ? above : below) + 'px';
      panel.style.left = Math.max(gap, Math.min(rect.left, viewportWidth - panel.offsetWidth - gap)) + 'px';
      panel.style.top = Math.max(gap, openAbove ? rect.top - panel.offsetHeight - gap : rect.bottom + gap) + 'px';
    }

    function dismiss() {
      panel.hidePopover();
      trigger.focus({preventScroll: true});
    }

    function open() {
      if (panel.matches(':popover-open')) return;
      panel.showPopover();
    }

    trigger.addEventListener('keydown', event => {
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        open();
      }
    });
    close.addEventListener('click', dismiss);
    panel.addEventListener('toggle', () => {
      const shown = panel.matches(':popover-open');
      trigger.setAttribute('aria-expanded', String(shown));
      if (shown) {
        place();
        (options[select.selectedIndex] || options[0]).focus({preventScroll: true});
      }
    });
    panel.addEventListener('keydown', event => {
      if (event.key === 'Escape') {
        event.preventDefault();
        dismiss();
        return;
      }
      if (event.key === 'Tab') {
        dismiss();
        return;
      }
      const offset = ['ArrowUp', 'ArrowDown', 'Home', 'End'].indexOf(event.key);
      if (offset < 0) return;
      event.preventDefault();
      const available = options.filter(option => !option.disabled);
      const current = available.indexOf(document.activeElement);
      const index = [Math.max(0, current - 1), Math.min(available.length - 1, current + 1), 0, available.length - 1][offset];
      available[index]?.focus();
    });
    select.addEventListener('change', syncValue);
    select.addEventListener('record-choice-sync', syncValue);
    window.addEventListener('resize', place);
    window.addEventListener('scroll', place, {passive: true});
    syncValue();
  }
})();
