'use strict';
window.Journals = (() => {
  const el = id => document.getElementById(id);
  const grid = document.querySelector('#library .papers');
  const dialog = el('journal-dialog'), form = el('journal-form');
  const feedback = document.createElement('p');
  feedback.id = 'journal-feedback';
  feedback.setAttribute('role','status');
  grid.before(feedback);
  const fields = ['title','journal','citation','location','doi','url'];
  let catalog, editing, requestID = 0, busy = false;

  function status(message, error = false) {
    feedback.textContent = message;
    feedback.classList.toggle('error',error);
  }
  function tag(name,text,css) {
    const item = document.createElement(name);
    if (text) item.textContent = text;
    if (css) item.className = css;
    return item;
  }
  function card(code, paper) {
    const article = tag('article',null,'card');
    const tags = tag('div',null,'tags');
    const keys = new Set(paper.passages.flatMap(([items]) => items));
    for (const key of Object.keys(signs)) {
      if (keys.has(key)) tags.append(tag('span',signs[key]));
    }
    const where = tag('p',paper.location,'hint');
    where.append(tag('br'),document.createTextNode('DOI ' + paper.doi));
    const actions = tag('div',null,'journal-actions');
    const link = tag('a','Baca artikel ↗');
    link.href = paper.url;
    link.rel = 'noopener noreferrer';
    link.target = '_blank';
    actions.append(link);
    if (Mobile.user?.role === 'admin') {
      const button = tag('button','Ubah rujukan','outline');
      button.type = 'button';
      button.dataset.editJournal = code;
      button.setAttribute('aria-label','Ubah rujukan ' + paper.name);
      button.onclick = () => edit(code);
      actions.append(button);
    }
    article.append(tag('small',paper.journal + ' · ' + paper.citation),
      tag('h2',paper.name),tag('p',paper.title),tags,where,actions);
    return article;
  }
  function apply(data) {
    const rendered = data.order.map(code => card(code, data.papers[code]));
    for (const dest of [papers,window.mobileKnowledge.papers]) {
      for (const key of Object.keys(dest)) delete dest[key];
      for (const code of data.order) dest[code] = data.papers[code];
    }
    catalog = data;
    grid.replaceChildren(...rendered);
  }
  async function refresh() {
    if (!Mobile.user || dialog.open || busy) return;
    const ticket = ++requestID;
    try {
      const data = await Mobile.api('/api/journals');
      if (ticket !== requestID || !Mobile.user || dialog.open) return;
      apply(data);
      if (feedback.classList.contains('error')) status('');
    } catch {
      if (ticket === requestID && Mobile.user)
        status('Pembaruan jurnal belum tersedia. Aplikasi menggunakan pustaka yang terakhir dimuat.',true);
    }
  }
  function edit(code) {
    if (Mobile.user?.role !== 'admin' || !catalog) return;
    ++requestID;
    const paper = catalog.papers[code];
    editing = {code,revision:catalog.revisions[code]};
    el('journal-heading').textContent = paper.name;
    for (const key of fields) el('journal-'+key).value = paper[key];
    el('journal-passages').replaceChildren(...paper.passages.map(([keys,body],index) => {
      const label = tag('label',keys.map(k => signs[k]).join(' · '),'journal-wide');
      const area = tag('textarea');
      area.required = true;
      area.rows = 4;
      area.maxLength = 750;
      area.id = 'journal-passage-' + index;
      area.value = body;
      label.append(area);
      return label;
    }));
    el('journal-error').textContent = '';
    el('journal-reset').hidden = !catalog.overrides.includes(code);
    dialog.showModal();
    dialog.scrollTop = 0;
  }
  async function submit(reset) {
    if (busy || !editing || Mobile.user?.role !== 'admin') return;
    const {code,revision} = editing;
    const changes = Object.fromEntries(fields.map(k => [k,el('journal-'+k).value.trim()]));
    changes.passages = Array.from(el('journal-passages').querySelectorAll('textarea'),
      field => field.value.replace(/[\r\n]+/g,' ').trim());
    busy = true;
    form.inert = true;
    el('journal-error').textContent = '';
    try {
      const result = await Mobile.api('/api/admin/journals/' + encodeURIComponent(code),
        reset ? {revision,reset:true} : {revision,changes}, 'PUT');
      apply(result);
      status(reset ? 'Rujukan kembali ke versi sistem.' : 'Perubahan rujukan tersimpan.');
      editing = null;
      dialog.close();
    } catch (error) {
      el('journal-error').textContent = error.message;
      el('journal-error').scrollIntoView({block:'center'});
    } finally {
      busy = false;
      form.inert = false;
    }
  }
  form.addEventListener('submit', event => { event.preventDefault(); submit(false); });
  el('journal-reset').onclick = () => {
    if (confirm('Pulihkan rujukan bawaan untuk semua pengguna? Perubahan admin pada artikel ini akan dihapus.'))
      submit(true);
  };
  el('journal-cancel').onclick = () => dialog.close();
  dialog.oncancel = event => { if (busy) event.preventDefault(); };
  dialog.addEventListener('close', () => {
    if (editing && !busy) { editing = null; refresh(); }
  });
  window.addEventListener('hashchange', () => { if (location.hash === '#pustaka') refresh(); });
  return {refresh};
})();
