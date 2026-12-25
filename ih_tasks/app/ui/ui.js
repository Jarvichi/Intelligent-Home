/* ih_tasks page: Kanban board + task detail. Talks to api/ on the ingress server, which always acts as the owner.
   No markup is built from text: every node is made with createElement and textContent. */
(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var state = { labels: [], flash: '', board: null, meta: null, open: null, merging: false, verifying: false, picked: {}, keep: null, dups: null };
  var hiddenColumns = [];
  try { var savedColumns = JSON.parse(localStorage.getItem('ih-tasks-hidden-columns') || '[]'); if (Array.isArray(savedColumns)) hiddenColumns = savedColumns.filter(function (x) { return typeof x === 'string'; }); } catch (_) {}

  function saveColumns() { try { localStorage.setItem('ih-tasks-hidden-columns', JSON.stringify(hiddenColumns)); } catch (_) {} }
  function renderColumnOptions() {
    var box = $('column-options'); clear(box);
    if (!state.board) return;
    state.board.columns.forEach(function (c) {
      var check = el('input', { type: 'checkbox', 'data-stage': c.stage, checked: hiddenColumns.indexOf(c.stage) < 0 });
      check.addEventListener('change', function () {
        hiddenColumns = hiddenColumns.filter(function (stage) { return stage !== c.stage; });
        if (!check.checked) hiddenColumns.push(c.stage);
        saveColumns(); renderBoard();
        Array.prototype.forEach.call(box.querySelectorAll('input'), function (next) { if (next.getAttribute('data-stage') === c.stage) next.focus(); });
      });
      box.appendChild(el('label', { 'class': 't-column-option' }, [check, el('span', { text: c.label })]));
    });
  }
  var REL_TEXT = { blocked_by: 'Blocked by', depends_on: 'Depends on', relates_to: 'Relates to', blocks: 'Blocks', needed_by: 'Needed by' };
  var WAIT_TEXT = { owner: 'Waiting for you', worker: 'With the worker', check: 'Being checked', children: 'Waiting for its child tasks', tasks: 'Waiting for other tasks', interactive: 'Needs a daytime session' };
  var KIND_TEXT = { created: 'Created', moved: 'Moved', closed: 'Closed', comment: 'Comment', asked: 'Question asked', answered: 'Answered',
    rejected: 'Plan rejected', link: 'Link added', plan: 'Plan', edited: 'Edited', imported: 'Carried over', question_withdrawn: 'Question withdrawn',
    reminder_set: 'Reminder set', reminder_fired: 'Reminder fired', child_added: 'Child task', children_finished: 'Child tasks finished', duplicate_linked: 'Duplicate', merged: 'Merged', merged_into: 'Merged', not_duplicate: 'Not a duplicate', related: 'Link added', unrelated: 'Link removed', run_now: 'Work this now', interactive: 'Needs an interactive session' };

  function el(tag, attrs, kids) {
    var n = document.createElement(tag), k;
    for (k in (attrs || {})) {
      if (k === 'text') n.textContent = attrs[k];
      else if (k === 'on') { for (var ev in attrs.on) n.addEventListener(ev, attrs.on[ev]); }
      else if (attrs[k] !== null && attrs[k] !== undefined && attrs[k] !== false) n.setAttribute(k, attrs[k] === true ? '' : attrs[k]);
    }
    (kids || []).forEach(function (c) { if (c) n.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
    return n;
  }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  function api(method, path, body) {
    return fetch('api' + path, { method: method, headers: body ? { 'Content-Type': 'application/json' } : {}, body: body ? JSON.stringify(body) : undefined, cache: 'no-store' })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (d) { if (!r.ok) throw new Error(d.error || ('Error ' + r.status)); return d; }); });
  }
  function when(iso) {
    var d = new Date(iso);
    return isNaN(d) ? iso : d.toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
  }
  function stageLabel(id) {
    var s = (state.meta ? state.meta.stages : []).filter(function (x) { return x.id === id; })[0];
    return s ? s.label : id;
  }

  /* ---- board ---- */
  function matches(t) {
    var q = $('f-search').value.trim().toLowerCase().replace(/^#/, ''), st = $('f-stage').value, w = $('f-waiting').value;
    var lb = $('f-label').value;
    if (lb && (t.labels || []).indexOf(lb) < 0) return false;
    if (st && t.stage !== st) return false;
    if (w === 'input' && (!t.needs_input || t.blocked)) return false;
    if (w === 'blocked' && !t.blocked) return false;
    if (w && w !== 'input' && w !== 'blocked' && t.waiting_on !== w) return false;
    if (q && t.title.toLowerCase().indexOf(q) < 0 && String(t.id) !== q) return false;
    return true;
  }
  function card(t) {
    var flags = [];
    if (t.waiting_on === 'tasks') flags.push(el('span', { 'class': 't-flag', text: 'Waiting for other tasks' }));
    else if (t.needs_input) flags.push(el('span', { 'class': 't-flag', 'data-tone': 'warn', text: 'Needs your input' }));
    else if (t.waiting_on === 'owner') flags.push(el('span', { 'class': 't-flag', 'data-tone': 'warn', text: t.stage === 'planning' ? 'Plan ready for you' : 'Waiting for you' }));
    if (t.run_now) flags.push(el('span', { 'class': 't-flag', 'data-tone': 'ok', text: 'Work now' }));
    if (t.interactive) flags.push(el('span', { 'class': 't-flag', 'data-tone': 'warn', text: 'Needs a daytime session' }));
    if (t.blocked && t.blocked_by) flags.push(el('span', { 'class': 't-flag', 'data-tone': 'warn', text: 'Blocked by #' + t.blocked_by }));
    if (t.stage === 'planning' && t.revise) flags.push(el('span', { 'class': 't-flag', text: 'Plan being revised' }));
    var sub = [];
    if (t.priority && t.priority !== 'normal') sub.push(t.priority === 'high' ? 'High priority' : 'Low priority');
    if (t.due) sub.push('Due ' + t.due);
    if (t.raised_by) sub.push('Raised by ' + t.raised_by);
    if (t.children_total) sub.push((t.children_total - t.children_open) + ' of ' + t.children_total + ' child tasks done');
    if (t.parent_id) sub.push('Part of #' + t.parent_id);
    if (t.remind_at) sub.push('Reminder on ' + t.remind_at);
    if (t.stage === 'closed' && t.closed_reason) sub.push(closeLabel(t.closed_reason) + (t.duplicate_of ? ' of #' + t.duplicate_of : ''));
    var body = [el('b', { text: '#' + t.id }), t.title, sub.length ? el('small', { text: sub.join(' · ') }) : null, flags.length ? el('span', { 'class': 't-flags' }, flags) : null, labelChips(t)];
    if ((state.merging && isOpen(t)) || (state.verifying && t.stage === 'verifying')) {
      /* merge mode: the whole card is the tap target of its checkbox */
      var box = el('input', { type: 'checkbox', 'aria-label': 'Select task ' + t.id + ': ' + t.title, checked: !!state.picked[t.id], on: { change: function () {
        if (box.checked) state.picked[t.id] = true; else delete state.picked[t.id];
        lab.setAttribute('data-picked', box.checked ? 'true' : 'false');
        renderMergeBar();
      } } });
      var lab = el('label', { 'class': 't-card t-pick', 'data-picked': state.picked[t.id] ? 'true' : 'false' }, [box, el('span', {}, body)]);
      return lab;
    }
    return el('button', { 'class': 't-card', type: 'button', 'aria-label': 'Task ' + t.id + ': ' + t.title, on: { click: function () { openTask(t.id); } } }, body);
  }
  /* The task's pull request as a link (only a real GitHub pull request link becomes one). A task without one shows nothing, except while it is being worked on: then a hint, because it cannot go to Verifying without one. */
  function prLine(t) {
    if (t.pr && /^https:\/\/github\.com\//.test(t.pr)) return el('p', { 'class': 't-overview-meta t-pr' }, ['Pull request: ', el('a', { href: t.pr, target: '_blank', rel: 'noopener noreferrer', text: t.pr.replace(/^https:\/\/github\.com\//, '') })]);
    if (!t.pr && (t.stage === 'implementing' || t.stage === 'approved')) return el('p', { 'class': 't-overview-meta t-pr', text: 'No pull request yet. A task cannot go to Verifying without one (add it under Details, Edit details).' });
    return null;
  }
  function labelChips(t) {
    return (t.labels || []).length ? el('span', { 'class': 't-labels' }, t.labels.map(function (x) { return el('span', { 'class': 't-label', text: x }); })) : null;
  }
  /* Label filter + suggestions come from the labels in use (GET /labels). The filter keeps its pick across a reload. */
  function loadLabels() {
    return api('GET', '/labels').then(function (d) {
      state.labels = d.labels.map(function (x) { return x.label; });
      var sel = $('f-label'), keep = sel.value;
      clear(sel); sel.appendChild(el('option', { value: '', text: 'All' }));
      state.labels.forEach(function (x) { sel.appendChild(el('option', { value: x, text: x, selected: x === keep })); });
      $('f-label-row').hidden = !state.labels.length;
    }).catch(function () {});
  }
  function closeLabel(id) {
    var r = (state.meta ? state.meta.close_reasons : []).filter(function (x) { return x.id === id; })[0];
    return r ? r.label : id;
  }
  /* Done and Closed arrive as the newest 100 only; this loads the rest (also done on its own when you search or pick Done/Closed). */
  function moreButton(c) {
    var b = el('button', { 'class': 't-button', type: 'button', text: 'Show all ' + c.count + ' (' + c.hidden + ' older)' });
    b.addEventListener('click', function () { needAll(true); });
    return b;
  }
  function needAll(force) {
    if (state.all || !state.board) return;
    var hasHidden = state.board.columns.some(function (c) { return c.hidden; });
    if (hasHidden && (force || $('f-search').value.trim() || $('f-stage').value === 'done' || $('f-stage').value === 'closed')) { state.all = true; loadBoard(); }
  }
  function renderBoard() {
    var b = state.board; if (!b) return;
    needAll(false);
    var board = $('board'), shown = 0, total = 0, only = $('f-stage').value, suppressed = 0, visibleColumns = 0, selectedHidden = false;
    clear(board);
    b.columns.forEach(function (c) {
      total += c.count != null ? c.count : c.tasks.length;
      var tasks = c.tasks.filter(matches);
      if (hiddenColumns.indexOf(c.stage) >= 0) {
        suppressed += tasks.length;
        if (only === c.stage) selectedHidden = true;
        if (c.stage === 'closed') $('closed-box').hidden = true;
        return;
      }
      shown += tasks.length;
      if (c.stage === 'closed') {
        $('closed-title').textContent = 'Closed (' + (c.hidden ? c.count : tasks.length) + (c.hidden ? ', newest ' + c.tasks.length + ' shown' : '') + ')';
        clear($('closed-list'));
        tasks.forEach(function (t) { $('closed-list').appendChild(card(t)); });
        if (c.hidden) $('closed-list').appendChild(moreButton(c));
        $('closed-box').hidden = !!only && only !== 'closed';
        if (only === 'closed') $('closed-box').open = true;
        return;
      }
      if (only && only !== c.stage) return;
      visibleColumns++;
      board.appendChild(el('section', { 'class': 't-col', 'aria-label': c.label }, [
        el('h2', {}, [c.label, el('span', { text: String(c.hidden ? c.count : tasks.length) })]),
        el('div', { 'class': 't-col-list' }, (tasks.length ? tasks.map(card) : [el('p', { 'class': 't-empty', text: 'Nothing here' })]).concat(c.hidden ? [moreButton(c)] : []))
      ]));
    });
    board.hidden = only === 'closed' || visibleColumns === 0;
    $('f-count').textContent = shown + ' of ' + total + ' tasks' + (suppressed ? ' · ' + suppressed + ' in hidden columns' : '');
    $('board-empty').hidden = shown > 0;
    $('board-empty').textContent = suppressed || selectedHidden ? 'Matching tasks may be in hidden columns. Use Tools → Columns to show them.' : 'No tasks match.';
    var filterCount = ['f-stage', 'f-waiting', 'f-label'].filter(function (id) { return !!$(id).value; }).length;
    $('filters-toggle').textContent = filterCount ? 'Filters (' + filterCount + ')' : 'Filters';
    renderColumnOptions();
  }
  /* ---- merge ---- */
  function rank(t) { var ids = (state.meta ? state.meta.stages : []).map(function (x) { return x.id; }); return ids.indexOf(t.stage); }
  function isOpen(t) { return t.stage !== 'done' && t.stage !== 'closed'; }
  /* Same rules as the server: keep the most advanced stage (then the lowest number); an Approved or later task is never merged into an earlier one. */
  function defaultKeep(tasks) {
    return tasks.slice().sort(function (a, b) { return rank(b) - rank(a) || a.id - b.id; })[0].id;
  }
  function canKeep(t, tasks) {
    var approved = rank({ stage: 'approved' });
    return tasks.every(function (o) { return o.id === t.id || rank(o) < approved || rank(o) <= rank(t); });
  }
  function short(s, n) { return s.length > n ? s.slice(0, n - 1) + '…' : s; }
  /* Keeper picker + two-tap confirm for a set of tasks. keep: {id} is shared with the caller so a pick survives a redraw. */
  function mergeControls(tasks, keep, label, done, msg) {
    if (!tasks.some(function (t) { return t.id === keep.id && canKeep(t, tasks); })) keep.id = defaultKeep(tasks);
    var wrap = el('div', { 'class': 't-merge-controls' });
    var draw = function () {
      clear(wrap);
      var sel = el('select', { 'aria-label': 'Task to keep' }, tasks.map(function (t) {
        return el('option', { value: String(t.id), selected: t.id === keep.id, disabled: !canKeep(t, tasks), text: 'Keep #' + t.id + ' · ' + stageLabel(t.stage) + ' · ' + short(t.title, 60) });
      }));
      sel.addEventListener('change', function () { keep.id = parseInt(sel.value, 10); draw(); });
      var others = tasks.filter(function (t) { return t.id !== keep.id; }).map(function (t) { return t.id; });
      var go = confirmButton(label(tasks.length, keep.id), 'primary', function () {
        go.disabled = true; msg.removeAttribute('data-tone'); msg.textContent = 'Merging…';
        api('POST', '/tasks/merge', { keep: keep.id, merge: others }).then(function () {
          done('Merged ' + others.map(function (i) { return '#' + i; }).join(', ') + ' into #' + keep.id + '. To undo, open a merged task under Closed and reopen it.');
        }).catch(function (e) { go.disabled = false; msg.setAttribute('data-tone', 'error'); msg.textContent = e.message; });
      });
      wrap.appendChild(sel); wrap.appendChild(go);
    };
    draw();
    return wrap;
  }
  var barKeep = { id: null };
  function pickedTasks() {
    var out = [];
    if (state.board) state.board.columns.forEach(function (c) { c.tasks.forEach(function (t) { if (state.picked[t.id] && (state.verifying ? t.stage === 'verifying' : isOpen(t))) out.push(t); }); });
    return out;
  }
  function renderMergeBar() {
    var bar = $('merge-bar'); clear(bar);
    bar.hidden = !(state.merging || state.verifying) || !!state.open;
    document.body.classList.toggle('t-merging', !bar.hidden);
    if (bar.hidden) return;
    if (state.verifying) { renderVerifyBar(bar); return; }
    var tasks = pickedTasks(), msg = msgLine();
    var cancel = el('button', { 'class': 't-button', type: 'button', text: 'Cancel', on: { click: function () { setMerging(false); } } });
    if (tasks.length < 2) {
      bar.appendChild(el('div', { 'class': 't-mergebar-row' }, [el('p', { 'class': 't-mergebar-text', text: tasks.length ? '1 task selected. Select 1 more to merge.' : 'Select 2 or more tasks to merge.' }), cancel]));
      return;
    }
    bar.appendChild(el('p', { 'class': 't-mergebar-text', text: 'Merge ' + tasks.length + ' tasks into one. The others close as duplicates of the task you keep.' }));
    bar.appendChild(el('div', { 'class': 't-mergebar-row' }, [mergeControls(tasks, barKeep, function (n, k) { return 'Merge ' + n + ' tasks into #' + k; }, function (text) {
      setMerging(false); $('tools-msg').textContent = text; loadBoard(); if (state.dups) loadDups();
    }, msg), cancel]));
    bar.appendChild(msg);
  }
  /* ---- bulk verify (owner only): tick Verifying tasks, confirm once, each goes to Done through the same move as the single button ---- */
  function verifyingTasks() {
    var out = [];
    if (state.board) state.board.columns.forEach(function (c) { c.tasks.forEach(function (t) { if (t.stage === 'verifying') out.push(t); }); });
    return out;
  }
  function renderVerifyBar(bar) {
    var tasks = pickedTasks(), msg = msgLine(), all = verifyingTasks();
    var cancel = el('button', { 'class': 't-button', type: 'button', text: 'Cancel', on: { click: function () { setVerifying(false); } } });
    var allBtn = el('button', { 'class': 't-button', type: 'button', text: 'Select all in Verifying (' + all.length + ')', on: { click: function () {
      all.forEach(function (t) { state.picked[t.id] = true; }); renderBoard(); renderMergeBar();
    } } });
    if (!tasks.length) {
      bar.appendChild(el('div', { 'class': 't-mergebar-row' }, [el('p', { 'class': 't-mergebar-text', text: all.length ? 'Tick the Verifying tasks you have checked.' : 'No tasks are in Verifying.' }), all.length ? allBtn : null, cancel]));
      return;
    }
    var ids = tasks.map(function (t) { return '#' + t.id; }).join(', ');
    var label = 'Mark ' + tasks.length + (tasks.length === 1 ? ' task' : ' tasks') + ' done';
    var go = confirmButton(label, 'primary', function () {
      var failed = [], finished = 0;
      go.disabled = true; msg.textContent = 'Working…';
      tasks.reduce(function (p, t) {
        return p.then(function () { return api('POST', '/tasks/' + t.id + '/move', { to: 'done' }).then(function () { finished++; }, function (e) { failed.push('#' + t.id + ' (' + e.message + ')'); }); });
      }, Promise.resolve()).then(function () {
        var text = finished + ' of ' + tasks.length + ' marked done.' + (failed.length ? ' Not finished: ' + failed.join('; ') : '');
        state.picked = {};
        if (failed.length) { $('tools-msg').textContent = text; msg.textContent = text; loadBoard().then(function () { renderMergeBar(); }); }
        else { setVerifying(false); $('tools-msg').textContent = text; loadBoard(); }
      });
    });
    bar.appendChild(el('p', { 'class': 't-mergebar-text', text: label + ': ' + ids + '. Only do this once you have checked the results yourself.' }));
    bar.appendChild(el('div', { 'class': 't-mergebar-row' }, [go, allBtn, cancel]));
    bar.appendChild(msg);
  }
  function setVerifying(on) {
    if (on && state.merging) setMerging(false);
    state.verifying = on; state.picked = {};
    $('verify-toggle').setAttribute('aria-pressed', on ? 'true' : 'false');
    $('verify-toggle').textContent = on ? 'Stop bulk verify' : 'Bulk verify';
    if (on) $('tools-msg').textContent = '';
    renderBoard(); renderMergeBar();
  }
  function setMerging(on) {
    if (on && state.verifying) setVerifying(false);
    state.merging = on; state.picked = {}; barKeep.id = null;
    $('merge-toggle').setAttribute('aria-pressed', on ? 'true' : 'false');
    $('merge-toggle').textContent = on ? 'Stop merging' : 'Merge';
    if (on) $('tools-msg').textContent = '';
    renderBoard(); renderMergeBar();
  }

  /* ---- likely duplicates ---- */
  function renderDups() {
    var box = $('dup-view'); clear(box);
    box.hidden = !state.dups;
    $('dup-toggle').setAttribute('aria-expanded', state.dups ? 'true' : 'false');
    $('dup-toggle').textContent = state.dups ? 'Hide duplicates' : 'Find duplicates';
    if (!state.dups) return;
    box.appendChild(el('h2', { text: 'Likely duplicates (' + state.dups.length + ')' }));
    if (!state.dups.length) { box.appendChild(el('p', { 'class': 'ih-empty-inline', text: 'No open tasks look the same.' })); return; }
    state.dups.forEach(function (g) {
      var msg = msgLine(), keep = { id: g.keep };
      var after = function (text) { $('tools-msg').textContent = text; loadBoard(); loadDups(); };
      var no = el('button', { 'class': 't-button', type: 'button', text: 'Not duplicates', on: { click: function () {
        no.disabled = true; msg.removeAttribute('data-tone'); msg.textContent = 'Saving…';
        api('POST', '/tasks/duplicates/dismiss', { ids: g.ids }).then(function () { after('Noted: ' + g.ids.map(function (i) { return '#' + i; }).join(', ') + ' are not duplicates.'); })
          .catch(function (e) { no.disabled = false; msg.setAttribute('data-tone', 'error'); msg.textContent = e.message; });
      } } });
      box.appendChild(el('ih-card', { 'class': 't-dup' }, [
        el('ul', { 'class': 't-dup-list' }, g.tasks.map(function (t) {
          return el('li', {}, [el('button', { 'class': 't-card', type: 'button', 'aria-label': 'Open task ' + t.id + ': ' + t.title, on: { click: function () { openTask(t.id); } } },
            [el('b', { text: '#' + t.id }), t.title, el('small', { text: [stageLabel(t.stage), t.due ? 'Due ' + t.due : '', t.needs_input ? 'Needs your input' : ''].filter(Boolean).join(' · ') })])]);
        })),
        el('div', { 'class': 't-dup-actions' }, [mergeControls(g.tasks, keep, function (n, k) { return 'Merge group into #' + k; }, after, msg), no]),
        msg
      ]));
    });
  }
  function loadDups() {
    return api('GET', '/tasks/duplicates').then(function (d) { state.dups = d.groups; renderDups(); })
      .catch(function (e) { $('tools-msg').textContent = e.message; });
  }

  function loadBoard() {
    api('GET', '/status').then(function (info) {
      var b = info.backup || {}, pending = (info.reminder_delivery || {}).pending || [];
      $('backup-info').textContent = 'Last successful backup: ' + (b.last_success || 'None recorded') + (b.error ? ' · Last attempt failed (' + b.error + '); retrying.' : '');
      var box = $('reminder-info'); clear(box);
      box.appendChild(el('p', { text: pending.length ? pending.length + ' reminder notification(s) waiting: ' + (info.reminder_delivery.configured ? 'the inbox could not be reached; retrying.' : 'inbox is not configured.') : 'No reminder notifications waiting.' }));
      pending.forEach(function (r) { box.appendChild(el('p', { text: '#' + r.id + ' · ' + r.title + ' · due ' + r.date })); });
    }).catch(function () { $('backup-info').textContent = 'Backup and reminder status unavailable.'; });
    return api('GET', state.all ? '/board?all=1' : '/board').then(function (b) {
      state.board = b;
      var s = $('service-status');
      s.setAttribute('status', b.needs_input ? 'warn' : 'ok');
      s.textContent = b.needs_input ? b.needs_input + ' need your input' : 'Up to date';
      if (b.needs_input) { s.setAttribute('role', 'button'); s.tabIndex = 0; s.title = 'Show what is waiting for me'; s.style.cursor = 'pointer'; }
      else { s.setAttribute('role', 'status'); s.removeAttribute('tabindex'); s.removeAttribute('title'); s.style.cursor = ''; }
      renderBoard(); renderMergeBar(); loadLabels();
    }).catch(function (e) {
      var s = $('service-status'); s.setAttribute('status', 'error'); s.textContent = 'Not reachable';
      $('f-count').textContent = e.message;
    });
  }

  /* ---- detail ---- */
  function msgLine() { return el('p', { 'class': 't-msg', role: 'status', 'aria-live': 'polite' }); }
  function act(msg, promise) {
    msg.removeAttribute('data-tone'); msg.textContent = 'Saving…';
    return promise.then(function (t) { state.open = t; renderDetail(); loadBoard(); })
      .catch(function (e) { msg.setAttribute('data-tone', 'error'); msg.textContent = e.message; });
  }
  /* Two taps instead of a confirm dialog (dialogs can crash the phone app). */
  function confirmButton(label, variant, run) {
    var b = el('button', { 'class': 't-button', type: 'button', 'data-variant': variant, text: label });
    var timer = null;
    b.addEventListener('click', function () {
      if (b.getAttribute('data-armed') === 'true') { clearTimeout(timer); b.removeAttribute('data-armed'); b.textContent = label; run(); return; }
      b.setAttribute('data-armed', 'true'); b.textContent = 'Tap again: ' + label;
      timer = setTimeout(function () { b.removeAttribute('data-armed'); b.textContent = label; }, 5000);
    });
    return b;
  }
  /* ---- interactive plan review (0.17.0): comment per section, Revise with the comments, versions with a diff ---- */
  function planSections(plan) {
    var out = [], cur = { title: 'Introduction', lines: [] };
    String(plan || '').split('\n').forEach(function (ln) {
      var m = /^##\s+(.+?)\s*$/.exec(ln);
      if (m) { if (cur.lines.join('').trim() || cur.title !== 'Introduction') out.push(cur); cur = { title: m[1], lines: [] }; } else cur.lines.push(ln);
    });
    if (cur.lines.join('').trim() || cur.title !== 'Introduction') out.push(cur);
    return out.map(function (x) { return { title: x.title, body: x.lines.join('\n').trim() }; });
  }
  var planDrafts = {};   /* task id -> {section: text}: comments stay a draft until Revise is pressed */
  function planReview(t) {
    var drafts = planDrafts[t.id] = planDrafts[t.id] || {};
    var msg = msgLine(), note = el('textarea', { rows: '2', placeholder: 'Optional general note for the worker' });
    var box = el('details', { 'class': 't-inline-action t-plan-review' }, [el('summary', { text: 'Review the plan section by section' })]);
    var list = el('div', { 'class': 't-plan-sections' });
    planSections(t.plan).forEach(function (sec, i) {
      var ta = el('textarea', { rows: '2', placeholder: 'Comment on "' + sec.title + '"' });
      ta.value = drafts[sec.title] || '';
      ta.addEventListener('input', function () { drafts[sec.title] = ta.value; });
      list.appendChild(el('div', { 'class': 't-plan-section' }, [el('h4', { text: sec.title }), sec.body ? window.IHTasksMarkdown.render(sec.body) : el('p', { 'class': 't-empty', text: '(empty)' }), field('Your comment', ta, 'plan-c-' + i)]));
    });
    box.appendChild(list);
    box.appendChild(field('General note', note, 'plan-note'));
    box.appendChild(el('button', { 'class': 't-button', type: 'button', text: 'Revise with these comments', on: { click: function () {
      var comments = Object.keys(drafts).filter(function (k) { return drafts[k].trim(); }).map(function (k) { return { section: k, text: drafts[k].trim() }; });
      if (!comments.length && !note.value.trim()) { msg.setAttribute('data-tone', 'error'); msg.textContent = 'Write at least one comment.'; return; }
      delete planDrafts[t.id];
      act(msg, api('POST', '/tasks/' + t.id + '/revise', { comments: comments, note: note.value.trim() }));
    } } }));
    box.appendChild(msg);
    var hist = el('div', { 'class': 't-plan-versions' }), picked = el('p', { 'class': 't-empty', text: 'Loading versions…' });
    hist.appendChild(picked);
    box.appendChild(el('h4', { text: 'Plan versions' }));
    box.appendChild(hist);
    box.addEventListener('toggle', function () {
      if (!box.open || box.getAttribute('data-loaded')) return;
      box.setAttribute('data-loaded', '1');
      api('GET', '/tasks/' + t.id + '/plan_versions').then(function (d) {
        var vs = d.versions || [];
        hist.textContent = '';
        if (vs.length < 2) { hist.appendChild(el('p', { 'class': 't-empty', text: vs.length ? 'This is version 1. Earlier versions appear after a revision.' : 'No saved versions yet.' })); return; }
        var sel = el('select', { id: 'plan-diff-from' }), out = el('div', { 'class': 't-diff' }), last = vs[vs.length - 1].v;
        vs.slice(0, -1).forEach(function (v) { sel.appendChild(el('option', { value: String(v.v), text: 'Version ' + v.v + ' (' + when(v.at) + ')' })); });
        sel.value = String(vs[vs.length - 2].v);
        function show() {
          var from = vs.filter(function (v) { return String(v.v) === sel.value; })[0];
          api('GET', '/tasks/' + t.id + '/plan_versions?a=' + sel.value + '&b=' + last).then(function (r) {
            out.textContent = '';
            if (from && from.comments.length) out.appendChild(el('ul', {}, from.comments.map(function (c) { return el('li', { text: 'Your comment on ' + c.section + ': ' + c.text }); })));
            r.diff.forEach(function (ln) { out.appendChild(el('div', { 'class': 't-diff-line', 'data-op': ln.op, text: (ln.op === 'add' ? '+ ' : ln.op === 'del' ? '- ' : '  ') + ln.text })); });
          }).catch(function (e) { out.textContent = e.message; });
        }
        sel.addEventListener('change', show);
        hist.appendChild(field('Compare version', sel, 'plan-diff-from-f'));
        hist.appendChild(el('p', { 'class': 'ih-metadata', text: 'Against the newest version (' + last + ').' }));
        hist.appendChild(out); show();
      }).catch(function (e) { hist.textContent = e.message; });
    });
    return box;
  }
  function field(label, control, id) {
    control.id = id;
    return el('div', { 'class': 't-field' }, [el('label', { 'for': id, text: label }), control]);
  }
  /* ---- the shared field list: the New task panel and the task page are BOTH built from state.meta.fields (model.TASK_FIELDS, served on /api/meta).
     To add a field to a task, add it to that list; do not add markup for it here. Each control is {f, id, node, get(), dirty()}; get() is undefined for a read-only field. ---- */
  function fieldsFor(key) { return ((state.meta && state.meta.fields) || []).filter(function (f) { return f[key]; }); }
  function allTasks() { var out = []; if (state.board) state.board.columns.forEach(function (c) { out = out.concat(c.tasks); }); return out; }
  function parseLabels(text) { var out = []; text.split(',').forEach(function (x) { x = x.trim().toLowerCase(); if (x && out.indexOf(x) < 0) out.push(x); }); return out; }
  function labelsControl(f, init, id, changed) {
    var inp = el('input', { type: 'text', maxlength: '250', autocomplete: 'off', placeholder: 'for example ih, kindle' }), sug = el('div', { 'class': 't-suggest', role: 'group', 'aria-label': 'Labels already in use' });
    inp.value = (init || []).join(', ');
    var draw = function () {
      var parts = inp.value.split(','), cur = parts[parts.length - 1].trim().toLowerCase(), have = parseLabels(inp.value);
      clear(sug);
      state.labels.filter(function (x) { return !cur || x.indexOf(cur) >= 0 || have.indexOf(x) >= 0; }).slice(0, 10).forEach(function (x) {
        var on = have.indexOf(x) >= 0;
        sug.appendChild(el('button', { 'class': 't-button', type: 'button', 'data-picked': on ? 'true' : 'false', 'aria-pressed': on ? 'true' : 'false', text: x, on: { click: function () {
          var list = inp.value.split(',').map(function (p) { return p.trim(); }).filter(Boolean), last = list.length ? list[list.length - 1].toLowerCase() : '';
          if (on) list = list.filter(function (p) { return p.toLowerCase() !== x; });
          else if (last && last !== x && have.indexOf(last) < 0 && x.indexOf(last) >= 0) list[list.length - 1] = x;     /* finish the word being typed */
          else list.push(x);
          inp.value = list.join(', '); draw(); changed();
        } } }));
      });
    };
    inp.addEventListener('input', function () { draw(); changed(); });
    inp.addEventListener('keydown', function (ev) { if (ev.key === 'Enter') ev.preventDefault(); });     /* Enter must not save the New task form half way through */
    draw();
    return { control: [inp, sug], focus: inp, get: function () { return parseLabels(inp.value); } };
  }
  function tasksControl(f, init, id, changed, selfId) {
    var picked = (init || []).slice(), list = el('ul', { 'class': 't-picked' }), box = el('input', { type: 'text', autocomplete: 'off', placeholder: 'Search by number or title' }), sug = el('div', { 'class': 't-suggest', role: 'group', 'aria-label': 'Matching tasks' });
    var titleOf = function (n) { var t = allTasks().filter(function (x) { return x.id === n; })[0]; return t ? t.title : ''; };
    var matches = function () {
      var q = box.value.trim().toLowerCase().replace(/^#/, '');
      if (!q) return [];
      return allTasks().filter(function (t) { return t.id !== selfId && picked.indexOf(t.id) < 0 && (String(t.id) === q || t.title.toLowerCase().indexOf(q) >= 0); }).slice(0, 6);
    };
    var add = function (n) { picked.push(n); box.value = ''; draw(); changed(); };
    var draw = function () {
      clear(list); clear(sug);
      picked.forEach(function (n) {
        list.appendChild(el('li', {}, [el('span', { text: '#' + n + ' ' + titleOf(n) }), el('button', { 'class': 't-button', type: 'button', text: 'Remove', 'aria-label': 'Remove link to #' + n, on: { click: function () { picked.splice(picked.indexOf(n), 1); draw(); changed(); } } })]));
      });
      matches().forEach(function (t) { sug.appendChild(el('button', { 'class': 't-button', type: 'button', text: '#' + t.id + ' ' + short(t.title, 50), on: { click: function () { add(t.id); box.focus(); } } })); });
    };
    box.addEventListener('input', draw);
    box.addEventListener('keydown', function (ev) {
      if (ev.key !== 'Enter') return;
      ev.preventDefault();      /* Enter picks the best match; it must not save the form */
      var m = matches(), exact = m.filter(function (t) { return String(t.id) === box.value.trim().replace(/^#/, ''); })[0];
      if (exact || m.length) add((exact || m[0]).id);
    });
    draw();
    box.id = id;
    return { control: [list, box, sug], focus: box, get: function () { return picked.slice(); } };
  }
  /* one control for one field of the list; `init` is the starting value, `changed` is called on every edit */
  function buildField(f, init, prefix, changed, selfId) {
    var id = prefix + f.id, c = null, get, focus = null, parts;
    if (f.type === 'labels') c = labelsControl(f, init, id, changed);
    else if (f.type === 'tasks') c = tasksControl(f, init, id, changed, selfId);
    if (c) { get = c.get; focus = c.focus; parts = c.control; if (f.type === 'labels') c.focus.id = id; }
    else if (f.type === 'readonly') { get = function () { return undefined; }; parts = [el('p', { 'class': 't-readonly', id: id, text: init || '' })]; }
    else {
      var ctl;
      if (f.type === 'textarea') ctl = el('textarea', { rows: '5' });
      else if (f.type === 'select') ctl = el('select', {}, (f.options || []).map(function (o) { return el('option', { value: o.id, text: o.label }); }));
      else ctl = el('input', { type: f.type === 'date' ? 'date' : 'text', maxlength: f.max ? String(f.max) : null, required: f.required ? true : null });
      ctl.id = id;
      ctl.value = init === undefined || init === null ? '' : init;
      ctl.addEventListener('input', changed); ctl.addEventListener('change', changed);
      get = function () { return ctl.value.trim(); }; focus = ctl; parts = [ctl];
    }
    var kids = [el('label', { 'for': id, text: f.label + (f.required ? ' (required)' : '') })].concat(parts);
    if (f.help) kids.push(el('p', { 'class': 't-help', text: f.help }));
    var start = JSON.stringify(get() === undefined ? null : get());
    return { f: f, id: f.id, node: el('div', { 'class': 't-field' }, kids), get: get, focus: focus, dirty: function () { var v = get(); return v !== undefined && JSON.stringify(v) !== start; } };
  }
  function taskValue(t, f) {
    if (f.id === 'priority') return t.priority || 'normal';
    if (f.type === 'labels') return t.labels || [];
    return t[f.id] === undefined || t[f.id] === null ? '' : t[f.id];
  }
  function canRunNow(t) { return !t.needs_input && (t.stage === 'todo' || t.stage === 'approved' || (t.stage === 'planning' && !!t.revise)); }

  /* Links to other tasks: list with a two-tap Remove (blocked by / depends on / relates to; the inverse rows are read-only here: remove them from the other task) and an Add form. */
  function linksCard(t) {
    var msg = msgLine(), rels = t.relations || [];
    var rows = rels.map(function (r) {
      var own = r.kind === 'blocked_by' || r.kind === 'depends_on' || r.kind === 'relates_to';
      var open = el('button', { 'class': 't-card', type: 'button', 'aria-label': 'Open task ' + r.task + ': ' + r.title, on: { click: function () { openTask(r.task); } } },
        [el('b', { text: '#' + r.task }), r.title, el('small', { text: stageLabel(r.stage) + (r.waiting ? ' · still open, so this task is blocked' : '') })]);
      var rm = own ? confirmButton('Remove', '', function () { act(msg, api('POST', '/tasks/' + t.id + '/unrelate', { kind: r.kind, task: r.task })); }) : null;
      if (rm) rm.setAttribute('aria-label', 'Remove link: ' + REL_TEXT[r.kind] + ' #' + r.task);
      return el('li', { 'class': 't-rel' }, [el('span', { 'class': 't-rel-kind', text: REL_TEXT[r.kind] || r.kind }), open, rm]);
    });
    var kind = el('select', {}, ['blocked_by', 'depends_on', 'relates_to'].map(function (k) { return el('option', { value: k, text: REL_TEXT[k] }); }));
    var num = el('input', { type: 'number', min: '1', step: '1', inputmode: 'numeric', placeholder: 'task number' });
    var add = el('button', { 'class': 't-button', type: 'button', text: 'Add link', on: { click: function () {
      var n = parseInt(num.value, 10);
      if (!n || n < 1) { msg.setAttribute('data-tone', 'error'); msg.textContent = 'Give the number of the other task.'; num.focus(); return; }
      act(msg, api('POST', '/tasks/' + t.id + '/relate', { kind: kind.value, task: n }));
    } } });
    return el('ih-card', { id: 'links-card' }, [el('h3', { text: 'Links to other tasks' + (t.blocked ? ' (blocked)' : '') }),
      rows.length ? el('ul', { 'class': 't-history t-rels' }, rows) : el('p', { 'class': 't-empty', text: 'No links yet.' }),
      el('div', { 'class': 't-rel-add' }, [field('Kind', kind, 'd-rel-kind'), field('Other task number', num, 'd-rel-task'), add]), msg]);
  }
  function questionForm(t, msg) {
    var q = t.question, inputs = {};
    var box = el('ih-card', {}, [el('h3', { text: 'Needs your input' })]);
    q.questions.forEach(function (qq, i) {
      var name = 'q-' + qq.id, wrap;
      if (qq.type === 'text') {
        var ta = el('textarea', { rows: '3' });
        inputs[qq.id] = function () { return ta.value.trim(); };
        wrap = field((i + 1) + '. ' + qq.text, ta, name);
      } else {
        var opts = qq.type === 'yesno' ? ['Yes', 'No'] : qq.options, boxes = [];
        var fs = el('fieldset', {}, [el('legend', { 'class': 't-legend', text: (i + 1) + '. ' + qq.text })]);
        opts.forEach(function (o, j) {
          var inp = el('input', { type: qq.type === 'multi' ? 'checkbox' : 'radio', name: name, id: name + '-' + j, value: o });
          boxes.push(inp);
          fs.appendChild(el('label', { 'class': 't-option', 'for': name + '-' + j }, [inp, o]));
        });
        inputs[qq.id] = function () {
          var picked = boxes.filter(function (x) { return x.checked; }).map(function (x) { return x.value; });
          if (qq.type === 'multi') return picked;
          if (!picked.length) return undefined;
          return qq.type === 'yesno' ? picked[0] === 'Yes' : picked[0];
        };
        wrap = el('div', { 'class': 't-field' }, [fs]);
      }
      box.appendChild(wrap);
    });
    var note = el('textarea', { rows: '2' });
    box.appendChild(field('Anything else (optional)', note, 'q-note'));
    box.appendChild(el('p', { 'class': 'ih-metadata', text: 'After you answer: ' + q.after }));
    box.appendChild(el('div', { 'class': 't-actions' }, [el('button', { 'class': 't-button', 'data-variant': 'primary', type: 'button', text: 'Submit answers', on: { click: function () {
      var answers = {}, missing = false;
      q.questions.forEach(function (qq) { var v = inputs[qq.id](); if (v === undefined || v === '') missing = true; answers[qq.id] = v; });
      if (missing) { msg.setAttribute('data-tone', 'error'); msg.textContent = 'Answer every question first.'; return; }
      act(msg, api('POST', '/tasks/' + t.id + '/answer', { answers: answers, note: note.value.trim() }));
    } } })]));
    return box;
  }
  function buildDetailSections(t) {
    var root = el('div');
    if (isOpen(t)) {
      /* Needs an interactive session: a worker cannot finish this task; set it (with a reason) or clear it */
      var mi = msgLine();
      var why = el('input', { type: 'text', 'aria-label': 'Why a worker cannot do this', placeholder: 'Why (for example: needs a restart)' });
      root.appendChild(el('ih-card', {}, [el('h3', { text: 'Needs an interactive session' }),
        el('p', { 'class': 'ih-metadata', text: t.interactive ? 'Workers skip this task. Start a daytime Claude session to finish it. A move or close clears the flag.' : 'Use this when a night worker cannot finish the task (a restart, hardware, a live change). Workers then skip it and it shows under "A daytime session".' }),
        el('div', { 'class': 't-actions' }, t.interactive
          ? [confirmButton('Clear the flag', '', function () { act(mi, api('POST', '/tasks/' + t.id + '/interactive', { on: false })); }), mi]
          : [why, confirmButton('Needs a daytime session', '', function () { act(mi, api('POST', '/tasks/' + t.id + '/interactive', { on: true, reason: why.value })); }), mi])]));
    }
    if (isOpen(t) && (t.run_now || canRunNow(t))) {
      /* Work this now: asks a worker to take this task next, ignoring pace and caps (the worker side runs on the host); two taps, no dialog */
      var mw = msgLine();
      root.appendChild(el('ih-card', {}, [el('h3', { text: 'Work this now' }),
        el('p', { 'class': 'ih-metadata', text: t.run_now ? 'A worker has been asked to take this task next. It starts when the worker next looks (the STOP switch still applies).' : 'Asks a worker to take this task next, ignoring the usual pace and daily limits. It plans a To do task and builds an Approved one; nothing is built before you approve.' }),
        el('div', { 'class': 't-actions' }, [t.run_now
          ? confirmButton('Cancel work now', '', function () { act(mw, api('POST', '/tasks/' + t.id + '/run_now', { on: false })); })
          : confirmButton('Work this now', 'primary', function () { act(mw, api('POST', '/tasks/' + t.id + '/run_now', { on: true })); })]), mw]));
    }

    if (t.parent) root.appendChild(el('ih-card', {}, [el('h3', { text: 'Part of' }), el('button', { 'class': 't-card', type: 'button', 'aria-label': 'Open task ' + t.parent.id + ': ' + t.parent.title, on: { click: function () { openTask(t.parent.id); } } },
      [el('b', { text: '#' + t.parent.id }), t.parent.title, el('small', { text: t.parent.stage_label + ' · approved together with this task' })])]));
    if ((t.children || []).length) root.appendChild(el('ih-card', {}, [el('h3', { text: 'Child tasks (' + (t.children_total - t.children_open) + ' of ' + t.children_total + ' finished)' }), el('ul', { 'class': 't-history' }, t.children.map(function (c) {
      return el('li', {}, [el('button', { 'class': 't-card', type: 'button', 'aria-label': 'Open task ' + c.id + ': ' + c.title, on: { click: function () { openTask(c.id); } } }, [el('b', { text: '#' + c.id }), c.title, el('small', { text: c.stage_label })])]);
    }))]));
    root.appendChild(linksCard(t));
    if (t.plan) root.appendChild(el('ih-card', {}, [el('h3', { text: 'Plan' + (t.revise ? ' (being revised)' : '') }), window.IHTasksMarkdown.render(t.plan)]));
    if (t.result) root.appendChild(el('ih-card', {}, [el('h3', { text: 'Result' }), window.IHTasksMarkdown.render(t.result)]));
    if (t.links.length) {
      root.appendChild(el('ih-card', {}, [el('h3', { text: 'Results and links' }), el('ul', { 'class': 't-history' }, t.links.map(function (l) {
        var safe = /^https?:\/\//.test(l.url);
        return el('li', {}, [el('time', { text: when(l.at) }), l.kind.toUpperCase() + ' ', safe ? el('a', { href: l.url, target: '_blank', rel: 'noopener noreferrer', text: l.url }) : null, l.text ? ' ' + l.text : '']);
      }))]));
    }

    if (isOpen(t)) {
      /* Remind me: a future date; the task is closed as "Reminder set" and comes back to To do (high priority) that day, with a message from Claude */
      var rd = el('input', { type: 'date' }), rn = el('input', { type: 'text', maxlength: '500', placeholder: 'what to remember (optional)' }), mr = msgLine();
      var tomorrow = new Date(Date.now() + 86400000); rd.min = tomorrow.getFullYear() + '-' + ('0' + (tomorrow.getMonth() + 1)).slice(-2) + '-' + ('0' + tomorrow.getDate()).slice(-2);
      root.appendChild(el('ih-card', {}, [el('h3', { text: 'Remind me later' }),
        el('p', { 'class': 'ih-metadata', text: 'Closes this task as "Reminder set". On that day it comes back to To do with high priority and Claude messages you.' }),
        field('Remind me on', rd, 'd-remind-date'), field('Note (optional)', rn, 'd-remind-note'),
        el('div', { 'class': 't-actions' }, [confirmButton('Set reminder and close', 'primary', function () {
          if (!rd.value) { mr.setAttribute('data-tone', 'error'); mr.textContent = 'Pick a date.'; rd.focus(); return; }
          act(mr, api('POST', '/tasks/' + t.id + '/remind', { date: rd.value, note: rn.value.trim() }));
        })]), mr]));
    }
    /* close or reopen */
    if (t.stage === 'closed' || t.stage === 'done') {
      var why = el('input', { type: 'text', maxlength: '500' }), m2 = msgLine();
      root.appendChild(el('ih-card', {}, [el('h3', { text: 'Reopen' }), field('Why reopen it', why, 'd-reopen'),
        el('div', { 'class': 't-actions' }, [confirmButton('Reopen as To do', '', function () { act(m2, api('POST', '/tasks/' + t.id + '/move', { to: 'todo', reason: why.value.trim() })); })]), m2]));
    } else {
      var sel = el('select', {}, (state.meta ? state.meta.close_reasons : []).map(function (r) { return el('option', { value: r.id, text: r.label }); }));
      var dup = el('input', { type: 'number', min: '1', step: '1', inputmode: 'numeric' }), det = el('input', { type: 'text', maxlength: '500' }), m3 = msgLine();
      var dupField = field('Duplicate of task number', dup, 'd-dup');
      var sync = function () { dupField.hidden = sel.value !== 'duplicate'; };
      sel.addEventListener('change', sync);
      root.appendChild(el('ih-card', {}, [el('h3', { text: 'Close without doing it' }), field('Reason (needed)', sel, 'd-reason'), dupField, field('Detail (optional)', det, 'd-detail'),
        el('div', { 'class': 't-actions' }, [confirmButton('Close task', 'danger', function () {
          var body = { reason: sel.value, detail: det.value.trim() };
          if (sel.value === 'duplicate') body.duplicate_of = parseInt(dup.value, 10) || 0;
          act(m3, api('POST', '/tasks/' + t.id + '/close', body));
        })]), m3]));
      sync();
    }

    root.appendChild(el('ih-card', {}, [el('h3', { text: 'History' }), el('ul', { 'class': 't-history' }, t.history.map(function (h) {
      var line = (KIND_TEXT[h.kind] || h.kind) + ' by ' + h.actor;
      if (h.kind === 'moved') line = stageLabel(h.from) + ' → ' + stageLabel(h.to) + ' by ' + h.actor;
      if ((h.kind === 'merged' || h.kind === 'merged_into') && h.data && h.data.task) line = (h.kind === 'merged' ? 'Merged in #' : 'Merged into #') + h.data.task + ' by ' + h.actor;
      if (h.kind === 'closed' && h.data && h.data.reason) line += ' (' + closeLabel(h.data.reason) + (h.data.duplicate_of ? ' of #' + h.data.duplicate_of : '') + ')';
      var extra = h.text || '';
      if (h.kind === 'answered' && h.data && h.data.answers) extra = Object.keys(h.data.answers).map(function (k) { var v = h.data.answers[k]; return k + ': ' + (v === true ? 'Yes' : v === false ? 'No' : Array.isArray(v) ? v.join(', ') : v); }).join(' | ') + (extra ? ' | ' + extra : '');
      if (h.data && h.data.result) extra += (extra ? ' | ' : '') + 'Result: ' + h.data.result;
      return el('li', {}, [el('time', { datetime: h.at, text: when(h.at) }), el('b', { text: line }), extra ? window.IHTasksMarkdown.render(extra) : null]);
    }))]));
    if (t.legacy.length) root.appendChild(el('p', { 'class': 'ih-metadata', text: 'Old ids: ' + t.legacy.map(function (l) { return l.kind.replace('_', ' ') + ' ' + l.value; }).join(', ') }));
    return root;
  }
  function renderDetail() {
    var t = state.open, container = $('detail');
    clear(container);
    if (!t) return;
    var children = Array.prototype.slice.call(buildDetailSections(t).children), sections = {};
    children.forEach(function (node) {
      var heading = node.querySelector('h3');
      if (heading) sections[heading.textContent] = node;
    });
    var root = el('div', { 'class': 't-detail t-detail-new' });
    var summary = el('section', { 'class': 't-overview' }, [
      el('div', { 'class': 't-overview-top' }, [el('span', { 'class': 't-eyebrow', text: 'TASK #' + t.id }), el('span', { 'class': 't-stage', text: t.stage_label })]),
      el('h2', { text: t.title }),
      el('p', { 'class': 't-overview-meta', text: [WAIT_TEXT[t.waiting_on] || '', (t.priority || 'normal') + ' priority', t.due ? 'Due ' + t.due : '', t.raised_by ? 'Raised by ' + t.raised_by : '', t.run_now ? 'Work now requested' : '', t.remind_at ? 'Reminder ' + t.remind_at : '', t.stage === 'closed' ? closeLabel(t.closed_reason) + (t.duplicate_of ? ' of #' + t.duplicate_of : '') + (t.closed_detail ? ': ' + t.closed_detail : '') : ''].filter(Boolean).join(' · ') }),
      prLine(t), labelChips(t), t.description ? el('p', { 'class': 't-text t-overview-description', text: t.description }) : el('p', { 'class': 't-empty', text: 'No description yet.' })]);
    root.appendChild(summary);
    var message = msgLine();
    if (t.question) {
      var questionMsg = msgLine(), question = questionForm(t, questionMsg);
      question.appendChild(questionMsg);
      root.appendChild(question);
    }
    var details = el('details', { 'class': 't-disclosure' }, [el('summary', { text: 'Details' })]);
    root.appendChild(details);
    if (sections['Plan'] || sections['Plan (being revised)'] || (t.stage === 'planning' && !t.question)) {
      var plan = sections['Plan'] || sections['Plan (being revised)'] || el('ih-card', {}, [el('h3', { text: 'Plan' }), el('p', { 'class': 't-empty', text: 'No plan yet.' })]);
      if (t.stage === 'planning' && !t.question) {
        var decisionMsg = msgLine(), reason = el('textarea', { rows: '3', placeholder: 'What would you like changed?' });
        var request = el('details', { 'class': 't-inline-action' }, [el('summary', { text: 'Request changes' }), field('What should change?', reason, 'new-reject-reason'),
          el('button', { 'class': 't-button', type: 'button', text: 'Send back for changes', on: { click: function () {
            if (!reason.value.trim()) { decisionMsg.setAttribute('data-tone', 'error'); decisionMsg.textContent = 'Describe what should change.'; reason.focus(); return; }
            act(decisionMsg, api('POST', '/tasks/' + t.id + '/reject', { comment: reason.value.trim() }));
          } } })]);
        if (t.plan && !t.revise) plan.appendChild(planReview(t));
        plan.appendChild(el('div', { 'class': 't-plan-actions' }, [confirmButton('Approve plan', 'primary', function () { act(decisionMsg, api('POST', '/tasks/' + t.id + '/move', { to: 'approved' })); }), request, decisionMsg]));
      }
      root.appendChild(plan);
    }
    if (sections['Result']) root.appendChild(sections['Result']);
    if (t.stage === 'verifying') root.appendChild(el('ih-card', {}, [el('h3', { text: 'Ready to check' }), confirmButton('I have checked it: done', 'primary', function () { act(message, api('POST', '/tasks/' + t.id + '/move', { to: 'done' })); }), message]));

    var comments = t.comments || [], commentBox = el('textarea', { rows: '3', placeholder: 'Write a comment…', maxlength: '4000' }), commentMsg = msgLine();
    var commentButton = el('button', { 'class': 't-button', 'data-variant': 'primary', type: 'button', text: 'Add comment' });
    commentButton.addEventListener('click', function () {
      var text = commentBox.value.trim();
      if (!text) { commentMsg.setAttribute('data-tone', 'error'); commentMsg.textContent = 'Write a comment first.'; commentBox.focus(); return; }
      commentButton.disabled = true; commentMsg.removeAttribute('data-tone'); commentMsg.textContent = 'Adding comment…';
      api('POST', '/tasks/' + t.id + '/comment', { text: text }).then(function (updated) {
        state.open = updated; state.flash = 'Comment added.'; renderDetail(); loadBoard();
      }).catch(function (e) { commentButton.disabled = false; commentMsg.setAttribute('data-tone', 'error'); commentMsg.textContent = e.message; });
    });
    var commentList = comments.length ? el('ol', { 'class': 't-comments' }, comments.map(function (c) {
      return el('li', {}, [el('div', { 'class': 't-comment-meta' }, [el('strong', { text: c.actor }), el('time', { datetime: c.at, text: when(c.at) })]), window.IHTasksMarkdown.render(c.text)]);
    })) : el('p', { 'class': 't-empty', text: 'No comments yet.' });
    root.appendChild(el('ih-card', { 'class': 't-comments-card' }, [el('div', { 'class': 't-section-heading' }, [el('h3', { text: 'Comments' }), el('span', { 'class': 't-count', text: String(comments.length) })]), commentList,
      el('div', { 'class': 't-comment-compose' }, [field('Add a comment', commentBox, 'new-comment'), commentButton, commentMsg])]));

    var related = el('details', { 'class': 't-disclosure' }, [el('summary', { text: 'Advanced details' })]);
    children.forEach(function (node) {
      var h = node.querySelector('h3'), title = h ? h.textContent : '';
      if (title === 'Part of' || title.indexOf('Child tasks (') === 0 || title.indexOf('Links to other tasks') === 0 || title === 'Results and links') related.appendChild(node);
    });
    if (isOpen(t)) {
      var edit = el('div', { 'class': 't-edit-details' }, [el('h3', { text: 'Edit details' })]), controls = [], editMsg = msgLine();
      var save = el('button', { 'class': 't-button', 'data-variant': 'primary', type: 'button', text: 'Save details', disabled: true });
      var sync = function () { save.disabled = !controls.some(function (c) { return c.dirty(); }); };
      fieldsFor('edit').forEach(function (f) { var c = buildField(f, taskValue(t, f), 'new-', sync, t.id); controls.push(c); edit.appendChild(c.node); });
      save.addEventListener('click', function () {
        var body = {}; controls.forEach(function (c) { if (c.dirty()) body[c.id] = c.get(); });
        if (body.title === '') { editMsg.setAttribute('data-tone', 'error'); editMsg.textContent = 'A title is needed.'; return; }
        save.disabled = true;
        api('POST', '/tasks/' + t.id + '/edit', body).then(function (updated) { state.open = updated; state.flash = 'Details saved.'; renderDetail(); loadBoard(); })
          .catch(function (e) { editMsg.setAttribute('data-tone', 'error'); editMsg.textContent = e.message; sync(); });
      });
      edit.appendChild(save); edit.appendChild(editMsg); details.appendChild(edit);
    }
    details.appendChild(related);
    var actions = el('details', { 'class': 't-disclosure' }, [el('summary', { text: 'Actions' })]);
    var actionItems = [];
    [['Work this now', 'Work now'], ['Remind me later', 'Remind me'], ['Reopen', 'Reopen'], ['Close without doing it', 'Close task']].forEach(function (entry) {
      if (sections[entry[0]]) actionItems.push({ label: entry[1], card: sections[entry[0]] });
    });
    if (t.stage === 'approved' || t.stage === 'implementing' || t.stage === 'verifying') {
      var replanNote = el('textarea', { rows: '3', placeholder: 'Optional note for the worker' }), replanMsg = msgLine();
      actionItems.push({ label: 'Replan', card: el('ih-card', {}, [el('h3', { text: 'Replan' }), field('What should the new plan consider?', replanNote, 'new-replan'),
        confirmButton('Send back to planning', '', function () {
          var why = 'Replan requested by the owner: check the CURRENT state of the house and the code first (what is already built, merged, installed or changed since the plan was written), then write a new plan for what is still needed.' + (replanNote.value.trim() ? ' Owner note: ' + replanNote.value.trim() : '');
          act(replanMsg, api('POST', '/tasks/' + t.id + '/move', { to: 'planning', reason: why }));
        }), replanMsg]) });
    }
    if (actionItems.length) {
      var tabs = el('div', { 'class': 't-action-tabs', role: 'tablist', 'aria-label': 'Task actions' }), panels = [];
      actionItems.forEach(function (item, i) {
        var tabId = 'action-tab-' + i, panelId = 'action-panel-' + i;
        item.tab = el('button', { 'class': 't-action-tab', id: tabId, type: 'button', role: 'tab', 'aria-controls': panelId, text: item.label });
        tabs.appendChild(item.tab);
        panels.push(el('div', { 'class': 't-action-panel', id: panelId, role: 'tabpanel', 'aria-labelledby': tabId }, [item.card]));
      });
      actions.appendChild(tabs);
      panels.forEach(function (panel) { actions.appendChild(panel); });
      window.IHUI.tabs(tabs, panels);
      root.insertBefore(actions, details.nextSibling);
    }
    if (sections['History']) root.appendChild(el('details', { 'class': 't-disclosure' }, [el('summary', { text: 'Activity' }), sections['History']]));
    var legacy = children[children.length - 1];
    if (legacy && legacy.tagName === 'P') root.appendChild(legacy);
    if (state.flash) {
      root.appendChild(el('p', { 'class': 'ih-metadata', role: 'status', text: state.flash }));
      state.flash = '';
    }
    clear(container); container.appendChild(root);
  }

  function openTask(id) {
    api('GET', '/tasks/' + id).then(function (t) {
      state.open = t; $('board-view').hidden = true; $('tools-menu').hidden = true; $('tools-menu').open = false; $('detail-view').hidden = false; renderDetail(); renderMergeBar(); window.scrollTo(0, 0); $('back').focus();
      trail([{ label: 'Tasks', onClick: closeTask }], 'Task ' + t.id);
    }).catch(function (e) { $('f-count').textContent = e.message; });
  }
  function closeTask() { state.open = null; $('detail-view').hidden = true; $('board-view').hidden = false; $('tools-menu').hidden = false; trail([], 'Tasks'); loadBoard(); }
  function trail(list, title) { var nav = document.querySelector('ih-nav'); if (nav && typeof nav.setTrail === 'function') nav.setTrail(list, title); }

  /* ---- start ---- */
  var toolsMenu = $('tools-menu');
  var toolsControl = window.IHUI.menu(toolsMenu, function () { $('columns-picker').open = false; });
  function closeTools(focus) { toolsControl.close(focus); }
  toolsMenu.addEventListener('toggle', function () { if (!toolsMenu.open) $('columns-picker').open = false; });
  $('filters-toggle').addEventListener('click', function () {
    var open = this.getAttribute('aria-expanded') !== 'true';
    this.setAttribute('aria-expanded', open ? 'true' : 'false'); $('filter-options').hidden = !open;
  });
  /* Tapping the 'N need your input' pill filters the board to what is waiting for me. */
  function showWaitingForMe() {
    if (!$('service-status').hasAttribute('tabindex')) return;
    if (state.open) closeTask();
    $('f-search').value = ''; $('f-stage').value = ''; $('f-label').value = ''; $('f-waiting').value = 'owner';
    $('filters-toggle').setAttribute('aria-expanded', 'true'); $('filter-options').hidden = false;
    renderBoard();
  }
  $('service-status').addEventListener('click', showWaitingForMe);
  $('service-status').addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); showWaitingForMe(); } });
  $('columns-reset').addEventListener('click', function () { hiddenColumns = []; saveColumns(); renderBoard(); });
  $('back').addEventListener('click', closeTask);
  $('merge-toggle').addEventListener('click', function () { closeTools(false); setMerging(!state.merging); });
  $('verify-toggle').addEventListener('click', function () { closeTools(false); setVerifying(!state.verifying); });
  $('dup-toggle').addEventListener('click', function () { closeTools(false); if (state.dups) { state.dups = null; renderDups(); } else { $('tools-msg').textContent = ''; loadDups(); } });
  ['f-search', 'f-stage', 'f-waiting', 'f-label'].forEach(function (id) { $(id).addEventListener('input', renderBoard); });
  $('f-clear').addEventListener('click', function () { $('f-search').value = ''; $('f-stage').value = ''; $('f-waiting').value = ''; $('f-label').value = ''; renderBoard(); });
  /* New-task panel: a hidden element, not a browser dialog (dialogs can crash the phone app). Its fields come from the shared field list. */
  var newCtl = [];
  function newBuild() {
    var box = $('new-fields'); clear(box); newCtl = [];
    fieldsFor('create').forEach(function (f) {
      var init = f.type === 'labels' || f.type === 'tasks' ? [] : f.type === 'readonly' ? (state.meta.user || 'You (filled in when it is saved)') : (f.default || '');
      var c = buildField(f, init, 'new-', function () {}, null);
      newCtl.push(c); box.appendChild(c.node);
    });
  }
  function newOpen() { newBuild(); $('new-msg').textContent = ''; $('new-msg').removeAttribute('data-tone'); $('new-modal').hidden = false; if (newCtl[0] && newCtl[0].focus) newCtl[0].focus.focus(); }
  function newClose() { $('new-modal').hidden = true; $('new-open').focus(); }
  $('new-open').addEventListener('click', newOpen);
  $('new-cancel').addEventListener('click', newClose);
  document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape' && !$('new-modal').hidden) newClose(); });
  $('new-form').addEventListener('submit', function (ev) {
    ev.preventDefault();
    var m = $('new-msg'), go = $('new-save'), body = {};
    newCtl.forEach(function (c) {
      var v = c.get();
      if (v === undefined || v === '' || (Array.isArray(v) && !v.length)) return;
      body[c.id] = v;
    });
    if (!body.title) { m.setAttribute('data-tone', 'error'); m.textContent = 'A title is needed.'; return; }
    go.disabled = true; m.removeAttribute('data-tone'); m.textContent = 'Saving…';
    api('POST', '/tasks', body).then(function (r) {
      go.disabled = false;
      newClose();
      $('add-msg').textContent = r.duplicate_of ? 'Task ' + r.task.id + ' looked the same as task ' + r.duplicate_of + ', so it was closed as a duplicate. Open it and reopen it if that is wrong.' : 'Added task ' + r.task.id + '.';
      loadBoard();
    }).catch(function (e) { go.disabled = false; m.setAttribute('data-tone', 'error'); m.textContent = e.message; });
  });
  fetch('ui.json', { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (u) {
    if (u.purpose) $('purpose').textContent = u.purpose;
    if (u.access) $('access').textContent = u.access;
  }).catch(function () {});
  api('GET', '/meta').then(function (m) {
    state.meta = m;
    m.stages.forEach(function (s) { $('f-stage').appendChild(el('option', { value: s.id, text: s.label })); });
  }).catch(function () {}).then(loadBoard);
  setInterval(function () { if (!state.open && !state.merging && document.visibilityState === 'visible') loadBoard(); }, 60000);
})();
