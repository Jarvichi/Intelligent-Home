/* Optional IH entity picker. The host supplies the entity directory. */
(() => {
  'use strict';
  let nextId = 0;
  function attach(input, loadEntities, options = {}) {
    const list = document.createElement('div');
    const hint = document.createElement('span');
    const id = 'ih-entity-options-' + (++nextId);
    list.id = id; list.className = 'ih-entity-options'; list.hidden = true;
    list.setAttribute('role', 'listbox');
    hint.className = 'ih-entity-hint'; hint.setAttribute('role', 'status');
    input.insertAdjacentElement('afterend', list); list.insertAdjacentElement('afterend', hint);
    input.setAttribute('role', 'combobox'); input.setAttribute('aria-autocomplete', 'list');
    input.setAttribute('aria-controls', id); input.setAttribute('aria-expanded', 'false');
    input.setAttribute('autocomplete', 'off');
    let entries = [], matches = [], selected = -1, pending = null;
    function close() { list.hidden = true; input.setAttribute('aria-expanded', 'false'); input.removeAttribute('aria-activedescendant'); }
    function choose(entry) {
      input.value = entry.name; input.dataset.entityId = entry.id;
      hint.textContent = entry.id; close(); input.focus();
    }
    function update() {
      list.replaceChildren(); selected = -1;
      const q = input.value.trim().toLowerCase();
      if (input.dataset.entityId) { close(); return; }
      const hints = (options.hints || []).map(s => s.toLowerCase());
      matches = entries.filter(e => !q || (e.name + ' ' + e.id).toLowerCase().includes(q));
      matches.sort((a,b) => {
        const score = e => hints.some(h => (e.name + ' ' + e.id).toLowerCase().includes(h)) ? 0 : 1;
        return score(a)-score(b) || a.name.localeCompare(b.name) || a.id.localeCompare(b.id);
      });
      const total = matches.length; matches = matches.slice(0, 20);
      if (!total) { hint.textContent = 'No matching entities. Try another search.'; close(); return; }
      hint.textContent = total > matches.length ? 'Showing 20 of ' + total + '. Type to narrow the list.' : 'Choose an entity, or enter an entity ID.';
      matches.forEach((entry, index) => {
        const button = document.createElement('button'); button.type = 'button'; button.className = 'ih-entity-option';
        button.id = id + '-' + index; button.setAttribute('role', 'option'); button.setAttribute('aria-selected', 'false');
        const name = document.createElement('span'); name.textContent = entry.name;
        const meta = document.createElement('small'); meta.textContent = entry.id + (entry.state ? ' · ' + entry.state : '');
        button.append(name, meta); button.addEventListener('mousedown', event => event.preventDefault());
        button.addEventListener('click', () => choose(entry)); list.append(button);
      });
      list.hidden = false; input.setAttribute('aria-expanded', 'true');
    }
    async function show() {
      if (input.dataset.entityId) { close(); return; }
      hint.textContent = 'Loading Home Assistant entities…';
      try {
        if (!pending) pending = Promise.resolve().then(loadEntities);
        entries = await pending;
        if (!Array.isArray(entries)) throw new Error('Invalid entity list.');
        if (document.activeElement === input) update();
      } catch (_) { pending = null; close(); hint.textContent = 'Unable to load entities. Select the field to retry, or enter an entity ID.'; }
    }
    input.addEventListener('focus', show);
    input.addEventListener('input', () => { delete input.dataset.entityId; if (entries.length) update(); else show(); });
    input.addEventListener('blur', () => setTimeout(close, 150));
    input.addEventListener('keydown', event => {
      if (event.key === 'Escape') { close(); return; }
      if (list.hidden || !matches.length) return;
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault(); selected = selected < 0 ? (event.key === 'ArrowDown' ? 0 : matches.length - 1) : (selected + (event.key === 'ArrowDown' ? 1 : -1) + matches.length) % matches.length;
        [...list.children].forEach((button, i) => { button.classList.toggle('selected', i === selected); button.setAttribute('aria-selected', String(i === selected)); });
        input.setAttribute('aria-activedescendant', list.children[selected].id);
      } else if (event.key === 'Enter' && selected >= 0) { event.preventDefault(); choose(matches[selected]); }
    });
    return {value: () => input.dataset.entityId || input.value.trim(), close};
  }
  window.IHEntityPicker = {attach};
})();
