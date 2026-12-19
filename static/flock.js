'use strict';
const ledger = (() => {
  const el = id => document.getElementById(id);
  const states = {healthy:'Sehat', sick:'Sakit', dead:'Mati'};
  const amount = value => value.toLocaleString('id-ID');
  const countLabels = {sick:'sakit baru', dead:'mati', dead_sick:'di antaranya sudah sakit',
    recovered:'sembuh', healthy:'tambahan sehat'};
  const keys = Object.keys(countLabels);
  function readCounts(prefix) {
    return Object.fromEntries(keys.map(key => [key, Number(el(prefix+'-'+key).value)]));
  }
  function setCounts(prefix, values = {}) {
    for (const key of keys) el(prefix+'-'+key).value = values[key] || '';
  }
  function countError(counts) {
    if (keys.some(key => !Number.isInteger(counts[key]) || counts[key] < 0 || counts[key] > 1000000))
      return 'Masukkan jumlah ayam dalam bilangan bulat dari 0 hingga 1.000.000 ekor.';
    if (counts.dead_sick > counts.dead)
      return 'Jumlah yang sudah sakit sebelum mati tidak boleh melebihi jumlah mati.';
    if (!keys.some(key => counts[key])) return 'Isi sedikitnya satu perubahan jumlah ayam.';
    return '';
  }
  function describe(row) {
    if (!row.counts) return '1 ' + states[row.status].toLowerCase();
    return keys.filter(key => row.counts[key])
      .map(key => amount(row.counts[key]) + ' ' + countLabels[key]).join(' · ');
  }
  const pageSize = 15;
  let currentDay = document.body.dataset.today;
  let data, edit, sequence = 0, page = 0;
  const period = el('period'), filter = el('coop-filter');
  const byDate = value => value.split('-').reverse().join('/');
  const cell = (row, value) => {
    const td = row.insertCell();
    td.textContent = value;
    return td;
  };
  function feedback(text, error = false) {
    el('flock-feedback').textContent = text;
    el('flock-feedback').classList.toggle('error', error);
  }
  function dateLimits(today) {
    const roll = period.value === currentDay.slice(0,7) && today.slice(0,7) !== currentDay.slice(0,7);
    currentDay = today;
    el('batch-day').max = el('entry-day').max = today;
    period.max = today.slice(0,7);
    if (roll) period.value = period.max;
    return roll;
  }
  function setCoop(value) {
    if (value && ![...filter.options].some(o => o.value === value)) filter.add(new Option(value, value));
    filter.value = value;
  }
  function renderTables() {
    const body = el('coop-rows');
    body.replaceChildren();
    el('coop-empty').hidden = !!data.by_coop.length;
    for (const item of data.by_coop) {
      const row = body.insertRow();
      cell(row, item.coop);
      for (const key of ['healthy','sick','dead','total','ever_sick']) cell(row, amount(item[key]));
    }
    for (const key of ['healthy','sick','dead','total']) el('count-' + key).textContent = amount(data.totals[key]);
    const alive = data.totals.healthy + data.totals.sick;
    el('ever-sick').textContent = amount(alive) + ' ayam hidup tercatat. ' + amount(data.totals.ever_sick) +
      ' kasus sakit pada bulan ini, termasuk yang kemudian sembuh atau mati.';
    el('coop-codes').replaceChildren(...data.coops.map(c => new Option(c,c)));
    drawPage();
  }
  function drawPage() {
    if (!data) return;
    const search = el('query').value.trim().toLowerCase();
    const rows = data.history.filter(row =>
      !search || [row.coop, row.note, row.case_id, describe(row), row.reporter, row.corrected_by]
        .join(' ').toLowerCase().includes(search));
    const tbody = el('bird-rows');
    tbody.replaceChildren();
    page = Math.min(page, Math.max(0, Math.ceil(rows.length/pageSize) - 1));
    const start = page * pageSize;
    for (const item of rows.slice(start,start+pageSize)) {
      const row = tbody.insertRow();
      cell(row, byDate(item.date));
      cell(row, item.coop);
      for (const key of ['sick','dead']) {
        const n = item.counts ? item.counts[key] : Number(item.status === key);
        const value = cell(row, n ? '' : '—');
        if (n) {
          const pill = document.createElement('span');
          pill.className = 'condition ' + key;
          pill.textContent = amount(n);
          value.append(pill);
        }
      }
      const details = item.counts ? ['dead_sick', 'recovered', 'healthy'].filter(k => item.counts[k])
        .map(k => amount(item.counts[k]) + ' ' + countLabels[k]).join(' · ') : 'Data lama · ' + describe(item);
      const note = cell(row, '');
      if (details) {
        const condition = document.createElement('strong');
        condition.textContent = details;
        note.append(condition);
      }
      if (item.note) note.append(item.note);
      if (item.case_id) {
        const code = document.createElement('small');
        code.textContent = item.case_id;
        note.append(code);
      }
      const action = cell(row, '');
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'outline edit-record';
      button.textContent = 'Edit';
      button.setAttribute('aria-label','Edit catatan kandang ' + item.coop);
      button.onclick = () => openRecord(item,true);
      action.append(button);
    }
    el('bird-empty').hidden = !!rows.length;
    el('range').textContent = rows.length ?
      (start + 1) + '–' + Math.min(start + pageSize, rows.length) + ' dari ' + amount(rows.length) : '0 catatan';
    el('back-page').disabled = !page;
    el('next-page').disabled = start + pageSize >= rows.length;
  }
  function resetTable() {
    el('query').value = '';
    page = 0;
  }
  async function refresh(message = '') {
    const id = ++sequence;
    if (!period.value) period.value = currentDay.slice(0,7);
    const qs = new URLSearchParams({month:period.value, coop:filter.value});
    feedback(message);
    el('xls').removeAttribute('href');
    el('dashboard').setAttribute('aria-busy','true');
    try {
      const res = await fetch('/api/monthly?' + qs, {cache:'no-store'});
      const result = await res.json();
      if (id !== sequence) return;
      if (!res.ok) throw Error(result.error);
      if (dateLimits(result.today)) return refresh(message);
      data = result;
      filter.replaceChildren(new Option('Semua kandang',''), ...data.coops.map(c => new Option(c,c)));
      setCoop(data.coop);
      renderTables();
      el('dashboard').hidden = false;
      el('xls').href = '/api/monthly.xls?' + qs;
    } catch (err) {
      if (id !== sequence) return;
      el('dashboard').hidden = true;
      feedback((message ? message + ' ' : '') + 'Rekap gagal dimuat. ' + err.message, true);
    } finally {
      if (id === sequence) el('dashboard').removeAttribute('aria-busy');
    }
  }
  function showMonth(day, coop, message = '') {
    period.value = day.slice(0,7);
    setCoop(coop || '');
    resetTable();
    if (location.hash !== '#rekap') {
      location.hash = 'rekap';
      nextMessage = message;
    } else refresh(message);
  }
  let nextMessage = '';
  function openPage() {
    refresh(nextMessage);
    nextMessage = '';
  }
  function defaultDay() {
    return period.value === currentDay.slice(0,7) ? currentDay : period.value + '-01';
  }
  function openRecord(row = {}, correction = false, onSave = null, submission = false) {
    const legacy = correction && !row.counts;
    edit = {id:correction ? row.id : null, case_id:row.case_id || '', onSave, legacy, submission, bird:row.bird};
    el('entry-title').textContent = correction ? 'Koreksi catatan' : 'Catat kondisi';
    el('entry-help').textContent = correction
      ? 'Perubahan akan menghitung ulang rekap bulan terkait dan bulan berikutnya.'
      : 'Isi satu laporan untuk satu kandang. Catat hanya perubahan sejak laporan terakhir.';
    el('entry-day').value = row.date || defaultDay();
    el('entry-coop').value = row.coop || filter.value;
    el('legacy-condition').hidden = el('entry-status').disabled = !legacy;
    el('entry-counts').hidden = el('entry-counts').disabled = legacy;
    setCounts('entry',row.counts || {});
    el('entry-note').value = row.note || '';
    el('entry-status').value = row.status || '';
    el('entry').querySelector('.entry-error').textContent = '';
    el('entry-dialog').showModal();
  }
  async function save(payload, id = null, batch = false) {
    const url = batch ? '/api/population' : '/api/records' + (id ? '/' + id : '');
    const res = await fetch(url, {method:id ? 'PUT' : 'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
    const result = await res.json();
    if (!res.ok) throw Error(result.error || 'Catatan belum tersimpan.');
    return result;
  }
  function submitDialog(name, handler) {
    const form = el(name), dialog = el(name+'-dialog');
    const cancel = form.querySelector('.cancel');
    cancel.onclick = () => dialog.close();
    dialog.oncancel = event => { if (form.inert) event.preventDefault(); };
    form.onsubmit = async event => {
      event.preventDefault();
      if (form.inert) return;
      form.inert = true;
      try { await handler(dialog); }
      catch (err) { form.querySelector('.entry-error').textContent = err.message; }
      finally { form.inert = false; }
    };
  }
  submitDialog('entry', async dialog => {
    const values = {date:el('entry-day').value, coop:el('entry-coop').value.trim(),
      note:el('entry-note').value.trim(), case_id:edit.case_id};
    if (edit.legacy) {
      values.bird = edit.bird;
      values.status = el('entry-status').value;
    } else {
      values.counts = readCounts('entry');
      const error = countError(values.counts);
      if (error) throw Error(error);
    }
    await save(values,edit.id);
    dialog.close();
    if (edit.onSave) edit.onSave(values);
    else {
      if (edit.submission) {
        setCounts('screen');
        el('screen-sick').dispatchEvent(new Event('input'));
      }
      showMonth(values.date, '', (edit.id ? 'Catatan diperbarui untuk kandang ' : 'Kondisi tersimpan untuk kandang ') + values.coop + '.');
    }
  });
  el('batch-open').onclick = () => {
    el('batch').reset();
    el('batch').querySelector('.entry-error').textContent = '';
    el('batch-day').value = defaultDay();
    el('batch-coop').value = filter.value;
    el('batch-dialog').showModal();
  };
  submitDialog('batch', async dialog => {
    const values = {date:el('batch-day').value, coop:el('batch-coop').value.trim(),
      count:Number(el('batch-count').value)};
    if (!confirm('Daftarkan ' + amount(values.count) + ' ayam sehat di kandang ' + values.coop + '?')) return;
    const result = await save(values, null, true);
    dialog.close();
    showMonth(values.date, '', amount(result.count) + ' ayam sehat ditambahkan ke kandang ' + values.coop + '.');
  });
  el('record-open').onclick = () => openRecord();
  el('back-page').onclick = () => { page--; drawPage(); };
  el('next-page').onclick = () => { page++; drawPage(); };
  el('query').oninput = () => { page = 0; drawPage(); };
  period.onchange = filter.onchange = () => { resetTable(); refresh(); };
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && location.hash === '#rekap') refresh();
  });
  function wib() { return new Date(Date.now() + 7 * 3600000).toISOString().slice(0,10); }
  setInterval(() => {
    if (wib() !== currentDay && location.hash === '#rekap') refresh();
  }, 60000);
  return {openPage, showMonth, save, openRecord, states, wib, readCounts, setCounts, countError, describe};
})();
