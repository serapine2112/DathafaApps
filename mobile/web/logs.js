'use strict';
window.AdminLogs = (() => {
  const el = id => document.getElementById(id);
  const panel = el('logs-page'), nav = el('logs-nav'), dialog = el('admin-dialog');
  const list = el('logs-list'), tabs = [...el('logs-tabs').querySelectorAll('button')];
  const info = el('logs-message'), prev = el('logs-prev'), next = el('logs-next');
  const cards = el('logs-devices'), status = el('devices-message');
  const captions = {
    all:'',
    login:'Jika login gagal, nama akun yang dicoba belum memastikan siapa yang mencoba masuk.',
    activity:'Laporan bersama, bukti foto, ekspor Excel, jurnal dan QR pegawai.',
    username:'Pendaftaran, penetapan username, persetujuan, status akun dan perubahan kata sandi.'
  };
  const date = new Intl.DateTimeFormat('id-ID',{day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Jakarta'});
  const clock = new Intl.DateTimeFormat('id-ID',{hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23',timeZone:'Asia/Jakarta'});
  const roles = {admin:'Admin',user:'Pegawai'};
  let category = 'all', generation = 0, cursors = [null], after = null, query;
  let selected = '', sessions = [], deviceRequest = 0, timer = null, lastUpdate = 0;
  function node(tag,text,cls) {
    const item = document.createElement(tag);
    if (text) item.textContent = text;
    if (cls) item.className = cls;
    return item;
  }
  function active() {
    return !panel.hidden && location.hash === '#log' && Mobile.user?.role === 'admin' && !Mobile.user.must_change;
  }
  function timestamp(seconds) {
    return seconds ? date.format(seconds*1000)+' · '+clock.format(seconds*1000)+' WIB' : 'Belum diketahui';
  }
  function message(item,text,error=false) {
    item.classList.toggle('error',error);
    item.textContent = text;
  }
  function selectSession(id,device,username) {
    selected = id;
    el('logs-selected').textContent = [device,username && '@'+username].filter(Boolean).join(' · ');
    el('logs-selection').hidden = false;
    for (const b of cards.querySelectorAll('button')) b.setAttribute('aria-pressed',String(b.dataset.deviceLog===id));
    el('logs-filter').reset();
    search('all');
    el('history-title').focus({preventScroll:true});
    el('history-title').scrollIntoView({block:'start'});
  }
  function eventRow(row) {
    const li = node('li'), when = new Date(row.stamp * 1000);
    const time = node('time',date.format(when));
    time.dateTime = when.toISOString();
    time.append(node('small',clock.format(when)+' WIB'));
    const body = node('div');
    const who = [];
    if (row.actor) who.push('@'+row.actor);
    if (row.actor && roles[row.role]) who.push(roles[row.role]);
    if (row.target) who.push((row.actor ? '→ ' : row.success ? '' : 'Akun yang dicoba ')+ '@'+row.target);
    if (!row.actor && !row.target) who.push('Akun tidak terverifikasi');
    if (!row.actor && roles[row.role]) who.push(roles[row.role]);
    body.append(node('strong',row.action),node('small',who.join(' · '),'log-who'));
    const details = node('small','','log-detail');
    if (row.device && row.device_id && !selected) {
      const link = node('button',row.device,'device-history');
      link.type = 'button';
      link.title = 'Lihat log sesi ini';
      link.setAttribute('aria-label','Lihat log sesi '+row.device+' pada '+timestamp(row.stamp));
      link.onclick = () => selectSession(row.device_id,row.device,row.actor || row.target);
      details.append(link);
    } else if (row.device) details.textContent = row.device;
    const duplicate = row.category === 'login' && (row.device===row.detail ||
      ['iPhone','iPad'].includes(row.device) && row.detail==='iPhone / iPad' ||
      row.device==='macOS' && row.detail==='Mac / iPad');
    if (row.detail && !duplicate) details.append((row.device ? ' · ' : '')+row.detail);
    if (details.textContent) body.append(details);
    const badge = node('span',row.success ? 'Berhasil' : 'Gagal',row.success ? 'passed' : 'failed');
    li.append(time,body,badge);
    return li;
  }
  function deviceCard(session) {
    const li = node('li','','device-card');
    const heading = node('div','','device-line');
    heading.append(node('strong',session.device || 'Perangkat tidak dikenal'),
      node('span',session.online ? 'Online' : 'Tidak aktif',session.online ? 'device-online' : 'device-idle'));
    const parts = [...new Set([session.model,session.platform,session.browser].filter(s=>s && s!==session.device))];
    const account = node('p','@'+session.username+' · '+roles[session.role],'device-owner');
    if (session.current) account.append(node('span','Sesi ini','device-current'));
    li.append(heading,account);
    if (parts.length) li.append(node('p',parts.join(' · '),'device-os'));
    if (session.started) {
      const start = node('p','Masuk','device-seen');
      start.append(node('time',timestamp(session.started)));
      li.append(start);
    }
    const at = node('p','Terakhir aktif','device-seen');
    at.append(node('time',timestamp(session.last_seen)));
    li.append(at);
    const button = node('button','Lihat log sesi →','link');
    button.type = 'button';
    button.dataset.deviceLog = session.id;
    button.setAttribute('aria-label','Lihat log sesi '+session.device+' milik @'+session.username);
    button.setAttribute('aria-pressed',String(selected === session.id));
    button.onclick = () => selectSession(session.id,session.device,session.username);
    li.append(button);
    return li;
  }
  function renderDevices() {
    const text = el('device-search').value.trim().toLowerCase().replace(/^@/,'');
    const filter = el('device-status').value;
    const shown = sessions.filter(s => (filter==='all' || s.online === (filter==='online')) &&
      [s.device,s.name,s.username,s.model,s.platform,s.browser,roles[s.role]].some(v=>v?.toLowerCase().includes(text)));
    const focused = document.activeElement?.dataset?.deviceLog;
    const offset = cards.scrollTop;
    cards.replaceChildren(...shown.map(deviceCard));
    cards.scrollTop = offset;
    if (focused) [...cards.querySelectorAll('button')].find(b=>b.dataset.deviceLog===focused)?.focus({preventScroll:true});
    if (lastUpdate) message(status,shown.length ? '' : sessions.length ? 'Tidak ada perangkat yang cocok.' : 'Belum ada sesi masuk.');
  }
  async function loadDevices() {
    const current = ++deviceRequest;
    el('logs-refresh').disabled = true;
    if (!lastUpdate) message(status,'Memuat perangkat…');
    try {
      const data = await Mobile.api('/api/admin/devices');
      if (current !== deviceRequest || !active()) return;
      lastUpdate = data.now;
      sessions = data.devices;
      el('logs-updated').textContent = 'Diperbarui '+clock.format(lastUpdate*1000)+' WIB · Otomatis setiap 30 detik';
      el('device-count').textContent = sessions.filter(s=>s.online).length+' online / '+sessions.length+' sesi';
      el('device-count').hidden = false;
      renderDevices();
    } catch (err) {
      if (current !== deviceRequest || !active()) return;
      sessions = [];
      lastUpdate = 0;
      cards.replaceChildren();
      el('device-count').hidden = true;
      el('logs-updated').textContent = 'Status perangkat belum tersedia.';
      message(status,err.message || 'Gagal memuat perangkat. Coba perbarui.',true);
    } finally {
      if (current === deviceRequest) el('logs-refresh').disabled = false;
    }
  }
  async function load(pages,silent=false) {
    const current = ++generation;
    const params = new URLSearchParams(query);
    if (pages[pages.length-1]) params.set('before',pages[pages.length-1]);
    if (!silent) {
      message(info,'Memuat log…');
      list.replaceChildren();
      prev.disabled = next.disabled = true;
      el('logs-count').textContent = '';
      el('logs-footer').hidden = true;
    }
    try {
      const data = await Mobile.api('/api/admin/logs?'+params);
      if (generation !== current || !active()) return;
      cursors = pages;
      after = data.next_before;
      message(info,data.items.length ? '' : 'Belum ada kejadian yang sesuai dengan filter ini.');
      list.replaceChildren(...data.items.map(eventRow));
      el('logs-count').textContent = 'Halaman '+pages.length+' · '+data.items.length+' kejadian';
      prev.disabled = pages.length < 2;
      next.disabled = !after;
      el('logs-footer').hidden = prev.disabled && next.disabled;
    } catch (err) {
      if (generation !== current || !active()) return;
      list.replaceChildren();
      el('logs-count').textContent = '';
      message(info,err.message || 'Log tidak dapat dimuat. Tekan Tampilkan untuk mencoba lagi.',true);
    }
  }
  function search(type) {
    category = type;
    tabs.forEach(b => b.setAttribute('aria-pressed', String(b.dataset.log===type)));
    el('logs-caption').textContent = captions[type];
    el('logs-caption').hidden = !captions[type];
    query = {category,username:el('logs-name').value.trim(),date:el('logs-day').value};
    if (el('logs-role').value) query.role = el('logs-role').value;
    if (selected) query.device = selected;
    cursors = [null];
    return load(cursors);
  }
  function deselect() {
    selected = '';
    el('logs-selection').hidden = true;
    el('logs-selected').textContent = '';
    cards.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed','false'));
  }
  function refresh() {
    if (!active() || document.hidden || el('logs-refresh').disabled) return;
    loadDevices();
    if (cursors.length===1) load(cursors,true);
  }
  function leave() {
    clearInterval(timer);
    timer = null;
    generation++;
    deviceRequest++;
    sessions = [];
    lastUpdate = 0;
    query = null;
    deselect();
    el('logs-filter').reset();
    el('device-search').value = '';
    el('device-status').value = 'all';
    el('device-count').hidden = true;
    el('logs-updated').textContent = 'Memeriksa sesi…';
    el('logs-refresh').disabled = false;
    info.textContent = status.textContent = el('logs-count').textContent = '';
    list.replaceChildren();
    cards.replaceChildren();
    panel.hidden = true;
  }
  function route() {
    const allowed = Mobile.user?.role==='admin' && !Mobile.user.must_change;
    nav.hidden = !allowed;
    nav.parentElement.classList.toggle('admin-navigation',allowed);
    if (!allowed && location.hash==='#log') history.replaceState(null,'','#skrining');
    const show = allowed && location.hash==='#log';
    if (!show) {
      nav.removeAttribute('aria-current');
      if (!panel.hidden) leave();
      return false;
    }
    nav.setAttribute('aria-current','page');
    panel.hidden = false;
    if (!timer) {
      loadDevices();
      search('all');
      timer = setInterval(refresh,30000);
    }
    return true;
  }
  el('admin-logs').onclick = () => {
    if (Mobile.user?.role!=='admin') return;
    dialog.close();
    if (location.hash==='#log') refresh();
    else location.hash = 'log';
  };
  el('logs-back').onclick = () => AccountUI.admin();
  el('device-search').oninput = renderDevices;
  el('device-status').onchange = renderDevices;
  el('logs-refresh').onclick = () => { loadDevices(); search(category); };
  tabs.forEach(b=>b.onclick = () => search(b.dataset.log));
  el('logs-filter').onsubmit = e => { e.preventDefault(); search(category); };
  el('logs-all-devices').onclick = () => { deselect(); search(category); };
  el('logs-clear').onclick = () => { deselect(); el('logs-filter').reset(); search('all'); };
  prev.onclick = () => { load(cursors.slice(0,-1)); el('history-title').scrollIntoView(); };
  next.onclick = () => { load([...cursors,after]); el('history-title').scrollIntoView(); };
  document.addEventListener('visibilitychange',refresh);
  window.addEventListener('online',refresh);
  window.addEventListener('pagehide',leave);
  return {route};
})();
