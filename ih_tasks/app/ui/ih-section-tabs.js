/* ih-section-tabs: one shared tab bar for the five "IH Tasks" pages (Tasks, Work, Runner, Jobs, Usage).
   Use: <ih-section-tabs data-current="tasks"></ih-section-tabs> right after <ih-nav>. Load after ih-ui.js.
   Each tab is a plain link to that add-on's own Home Assistant page, so no data, token or proxy is shared.
   Text is set with textContent only. */
(() => {
  const PREFIX = '/app/32c8114c_';
  const TABS = [
    { id: 'tasks', label: 'Tasks', slug: 'ih_tasks' },
    { id: 'work', label: 'Work', slug: 'ih_work' },
    { id: 'runner', label: 'Runner', slug: 'ih_work_runner' },
    { id: 'jobs', label: 'Jobs', slug: 'ih_jobs' },
    { id: 'usage', label: 'Usage', slug: 'ih_usage_trace' }
  ];
  const go = (href) => {
    if (window.IHNav && window.IHNav.goTop) window.IHNav.goTop(href);
    else window.open(href, '_top');
  };
  class IHSectionTabs extends HTMLElement {
    connectedCallback() {
      if (!this.hasAttribute('role')) this.setAttribute('role', 'navigation');
      if (!this.hasAttribute('aria-label')) this.setAttribute('aria-label', 'IH Tasks sections');
      this.setAttribute('data-ih-component', 'ih-section-tabs');
      this.render();
    }
    static get observedAttributes() { return ['data-current']; }
    attributeChangedCallback() { if (this.isConnected) this.render(); }
    render() {
      const current = this.getAttribute('data-current');
      this.textContent = '';
      for (const t of TABS) {
        const a = document.createElement('a');
        a.className = 'ih-section-tab';
        a.textContent = t.label;
        const href = PREFIX + t.slug;
        a.setAttribute('href', href);
        a.setAttribute('target', '_top');
        if (t.id === current) a.setAttribute('aria-current', 'page');
        else a.addEventListener('click', (ev) => {
          if (ev.defaultPrevented || ev.button || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
          ev.preventDefault();
          go(href);
        });
        this.appendChild(a);
      }
    }
  }
  if (!customElements.get('ih-section-tabs')) customElements.define('ih-section-tabs', IHSectionTabs);
  window.IHSectionTabs = { TABS: TABS.map((t) => Object.assign({}, t)) };
})();
