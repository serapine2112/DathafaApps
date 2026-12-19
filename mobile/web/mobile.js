'use strict';
window.Mobile = (() => {
  const el = id => document.getElementById(id);
  const android = window.DathafaAndroid;
  el('source-link').hidden = !!android;
  el('download-link').hidden = !!android;
  if (!android) el('share-link').target = '_blank';
  const dialog = el('mode-dialog');
  const sessionKey = 'dathafa.signed', persistent = 'dathafa.remember';
  const logoutKey = 'dathafa.pending-logout';
  const cookieHelp = 'Browser tidak dapat menyimpan sesi. Buka situs langsung di Safari atau browser utama dan pastikan cookie situs ini diizinkan.';
  function storage(name) {
    return {
      get(key) {
        try { return window[name].getItem(key); } catch { return null; }
      },
      set(key, value) {
        try {
          if (value === null) window[name].removeItem(key);
          else window[name].setItem(key,value);
          return true;
        } catch { return false; }
      }
    };
  }
  const tab = storage('sessionStorage'), local = storage('localStorage');
  const canRemember = local.set('dathafa.storage-check','1');
  if (canRemember) local.set('dathafa.storage-check',null);
  else {
    const checkbox = el('remember-me'), label = checkbox.closest('label');
    checkbox.hidden = true;
    label.textContent = '';
    label.append(checkbox,'Ingat saya tidak tersedia di browser ini.');
  }
  let revoking;
  let user = null, team = true, leaving = false;
  local.set('dathafa.team.1',null);
  for (const box of document.querySelectorAll('dialog')) {
    if (typeof box.showModal === 'function') continue;
    box.classList.add('fallback');
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal','true');
    box.showModal = () => {
      box.open = true;
      box.setAttribute('open','');
      document.body.classList.add('modal-open');
      box.querySelector('button,input')?.focus();
    };
    box.close = (value = '') => {
      box.open = false;
      box.removeAttribute('open');
      box.returnValue = value;
      document.body.classList.remove('modal-open');
      box.dispatchEvent(new Event('close'));
    };
    for (const button of box.querySelectorAll('form[method=dialog] button')) {
      button.onclick = e => { e.preventDefault(); box.close(button.value); };
    }
  }
  const today = new Date(Date.now() + 7 * 3600000).toISOString().slice(0,10);
  document.body.dataset.today = today;
  el('period').max = el('period').value = today.slice(0,7);
  el('entry-day').max = el('batch-day').max = today;


  function clearMarkers() {
    tab.set(sessionKey,null);
    local.set(persistent,null);
  }
  function exitAccount() {
    if (leaving) return;
    leaving = true;
    DeviceSession.stop();
    user = null;
    el('app-shell').hidden = true;
    document.querySelectorAll('dialog[open]').forEach(d => d.close());
    clearMarkers();
    local.set('dathafa.signed-out', String(Date.now()));
    location.reload();
  }
  async function api(path, body, method = body === undefined ? 'GET' : 'POST') {
    const abort = new AbortController();
    const timeout = setTimeout(() => abort.abort(), 25000);
    try {
      const response = await fetch(path, {method, cache:'no-store', credentials:'same-origin',
        redirect:'error', signal:abort.signal, referrerPolicy:'same-origin',
        headers:body === undefined ? {} : {'Content-Type':'application/json'},
        body:body === undefined ? undefined : JSON.stringify(body)});
      if (response.status === 401 && user && path !== '/api/auth/login')
        exitAccount();
      if (!response.headers.get('content-type')?.includes('application/json'))
        throw Error('Server belum siap. Coba lagi setelah aplikasi diperbarui.');
      const data = await response.json();
      if (!response.ok) {
        const err = Error(data.error || 'Permintaan gagal diproses.');
        err.status = response.status;
        throw err;
      }
      return data;
    } catch (err) {
      if (err.name === 'AbortError' || err instanceof TypeError)
        throw Error('Server tidak terhubung. Periksa koneksi internet.' +
          (/^\/api\/(records|reports|population)/.test(path) && method!=='GET' ? ' Cek riwayat sebelum menyimpan ulang.' : ''));
      throw err;
    } finally { clearTimeout(timeout); }
  }
  async function finish(data, remember = false) {
    if (!data.user?.id) throw Error('Sesi tidak dikenali. Buka kembali aplikasi.');
    clearMarkers();
    const session = await api('/api/me').catch(error => {
      if (error.status === 401) throw Error(cookieHelp);
      throw error;
    });
    if (session.user?.id !== data.user.id || session.user.role !== data.user.role)
      throw Error('Akun di browser berubah. Silakan masuk kembali.');
    user = session.user;
    tab.set(sessionKey, String(user.id));
    if (remember && !user.must_change) local.set(persistent,String(user.id));
    local.set('dathafa.signed-in', String(Date.now()));
    return user;
  }
  function finishLogout(force = false) {
    if (!force && !local.get(logoutKey)) return Promise.resolve();
    if (!revoking) revoking = api('/api/auth/logout',{}).catch(err => {
      if (err.status !== 401) throw err;
    }).then(() => local.set(logoutKey,null)).finally(() => { revoking = null; });
    return revoking;
  }
  window.addEventListener('online', () => finishLogout().catch(() => {}));
  async function restore() {
    if (local.get(logoutKey)) {
      await finishLogout();
      return null;
    }
    const marker = tab.get(sessionKey) || local.get(persistent);
    if (!marker) return null;
    try {
      const result = await api('/api/me');
      if (String(result.user?.id) !== marker) throw Error('Akun di browser berubah. Silakan masuk kembali.');
      user = result.user;
      tab.set(sessionKey, String(user.id));
      return user;
    } catch (error) {
      if (error.status !== 401) throw error;
      clearMarkers();
      return null;
    }
  }
  async function login(phone,username,password,remember,adminOnly = false) {
    if (navigator.cookieEnabled === false) throw Error(cookieHelp);
    await finishLogout();
    remember = remember && !adminOnly && canRemember;
    const device = await DeviceSession.identify();
    const data = await api('/api/auth/login',{phone,username,password,remember,admin_only:adminOnly,device});
    return finish(data,remember);
  }
  async function qrLogin(token) {
    if (navigator.cookieEnabled === false) throw Error(cookieHelp);
    await finishLogout();
    const device = await DeviceSession.identify();
    const data = await api('/api/auth/qr',{token,device});
    try { return await finish(data); }
    catch (error) {
      error.qrUsed = true;
      throw error;
    }
  }
  async function password(current_password,new_password) {
    await api('/api/auth/password',{current_password,new_password});
    alert('Kata sandi tersimpan. Silakan masuk lagi.');
    exitAccount();
  }
  async function logout() {
    DeviceSession.stop();
    const queued = local.set(logoutKey, '1');
    try { await finishLogout(true); }
    catch (err) {
      if (!leaving) alert(queued ?
        'Sesi di perangkat ini ditutup. Buka aplikasi saat tersambung kembali untuk menutup sesi di server.' :
        'Server belum menerima permintaan keluar. Hapus data situs ini jika perangkat dipakai bersama.');
    }
    exitAccount();
  }
  const accountId = () => user ? location.origin + ':' + user.id + ':' + user.created_at : '';
  const modeKey = () => 'dathafa.mode.' + accountId();
  async function enter(person) {
    if (!person || person.must_change) return;
    user = person;
    await DeviceSession.start(person,accountId(),api);
    if (leaving || user !== person) return;
    team = local.get(modeKey()) !== 'private';
    const label = team ? 'Bersama' : 'Pribadi';
    el('profile-initial').textContent = user.name[0].toUpperCase();
    el('profile-name').textContent = user.name;
    el('profile-role').textContent = (user.role === 'admin' ? 'Admin' : 'Petugas') + ' · @' + user.username + ' · ' + user.phone;
    el('open-admin').hidden = user.role !== 'admin';
    el('mode-open').textContent = label;
    el('mode-open').setAttribute('aria-label', 'Akun ' + user.name + ' · ' + label);
    el('active-storage').textContent = team ?
      'Mode bersama aktif. Semua petugas dapat membaca laporan di peternakan ini. Hanya pelapor dan admin yang bisa membuka bukti foto.' :
      'Mode pribadi aktif. Catatan akun ini hanya disimpan di perangkat ini. Unduh XLS untuk arsip.';
    el('switch-mode').textContent = team ? 'Beralih ke rekap pribadi' : 'Beralih ke rekap bersama';
    el('storage-note').textContent = label + ' · ' + user.name + (team ? ' · Diperbarui tiap 15 detik' : ' · Hanya di perangkat ini');
    Reports.configure(user, team);
    el('auth-gate').hidden = true;
    el('app-shell').hidden = false;
    showPage();
    if (window.Journals) await Journals.refresh().catch(() => {});
  }
  window.addEventListener('storage', event => {
    if (event.key === 'dathafa.signed-out' || event.key === 'dathafa.signed-in') {
      DeviceSession.stop();
      tab.set(sessionKey,null);
      location.reload();
    }
  });
  window.addEventListener('pageshow', e => { if (e.persisted) location.reload(); });
  el('mode-open').onclick = () => { el('mode-error').textContent = ''; dialog.showModal(); };
  el('mode-close').onclick = () => dialog.close();
  el('open-admin').onclick = () => { dialog.close(); AccountUI.admin(); };
  el('change-password').onclick = () => { dialog.close(); AccountUI.password(); };
  el('logout').onclick = logout;
  function dirty() {
    return (!el('auth-gate').hidden && !el('qr-form').hidden) ||
      el('case-form').inert || [...document.querySelectorAll('.screen-amount')].some(field => field.value) ||
      el('onset').selectedIndex > 0 || el('note').value || el('coop').value ||
      !el('report').hidden || !el('preview').hidden || !el('video').hidden ||
      document.querySelector('#case-form input:checked:not([value="?"])') ||
      Array.from(document.querySelectorAll('#auth-gate input')).some(input => input.type!=='checkbox' && input.value);
  }
  el('switch-mode').onclick = () => {
    if (el('case-form').inert) return;
    if (dirty() && !confirm('Tutup kasus dan beralih rekap? Isian yang belum disimpan akan hilang.')) return;
    if ((!tab.get(sessionKey) && !local.get(persistent)) || !local.set(modeKey(), team ? 'private' : 'shared')) {
      el('mode-error').textContent = 'Mode tidak dapat diubah saat penyimpanan browser dibatasi.';
      return;
    }
    location.reload();
  };
  async function farmFetch(path, options = {}) {
    if (!user || user.must_change) throw Error('Masuk untuk membuka rekap.');
    const body = options.body && JSON.parse(options.body);
    const data = team ? await api(path, body, options.method || 'GET') :
      await farmDB.request(path, options.method, body);
    return {ok:true, json:async () => data};
  }
  function download(blob, name) {
    if (android) {
      const reader = new FileReader();
      reader.onload = () => android.save(name, reader.result.split(',')[1]);
      reader.onerror = () => alert('Gagal membaca berkas. Periksa ruang penyimpanan.');
      reader.readAsDataURL(blob);
    } else {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = name;
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    }
  }
  function exportXls(data) {
    const suffix = data.coop ? '-' + data.coop.replace(/[^A-Z0-9_-]/g,'_') : '';
    download(farmDB.exportXls(data), 'DathafaApps-' + (team ? 'Bersama' : 'Pribadi') + '-' + data.month + suffix + '.xls');
    if (team) api('/api/activity/export',{}).catch(() => {});
  }

  function refreshShared() {
    if (user && !user.must_change && team && !document.hidden && location.hash === '#rekap' &&
        !document.querySelector('dialog[open],#dashboard[aria-busy]')) ledger.openPage();
  }
  setInterval(refreshShared, 15000);
  window.addEventListener('online',refreshShared);
  const offline = el('offline-state');
  offline.textContent = 'Masuk dan rekap bersama memerlukan internet. Setelah masuk, mode pribadi bisa dipakai selama halaman tetap terbuka.';
  async function validateSession() {
    if (!user || document.hidden || leaving) return;
    try {
      const result = await api('/api/me');
      if (result.user.id !== user.id || result.user.role !== user.role) { location.reload(); return; }
      if (!user.must_change && !document.querySelector('dialog[open]')) await window.Journals?.refresh();
    } catch {}
  }
  document.addEventListener('visibilitychange', validateSession);
  setInterval(validateSession, 300000);

  const notice = el('update-notice'), checkButton = el('check-update'), updateStatus = el('update-status');
  document.body.append(notice);
  function reloadApp() {
    if (!dirty() || confirm('Muat ulang sekarang? Isian yang belum disimpan akan hilang.')) location.reload();
  }
  el('apply-update').onclick = reloadApp;
  let registration;
  checkButton.onclick = async () => {
    if (!notice.hidden || !registration) return reloadApp();
    checkButton.disabled = true;
    updateStatus.textContent = 'Memeriksa versi di server…';
    try {
      const reg = await registration;
      await reg.update();
      if (!notice.hidden) return;
      const worker = reg.installing || reg.waiting;
      updateStatus.textContent = worker ? 'Menyiapkan pembaruan…' : 'Aplikasi sudah memakai versi terbaru.';
      if (worker) worker.addEventListener('statechange', () => {
        if (worker.state === 'redundant' && notice.hidden)
          updateStatus.textContent = 'Pembaruan gagal dimuat. Coba lagi saat koneksi stabil.';
        if (worker.state === 'activated' && notice.hidden)
          updateStatus.textContent = 'Versi terbaru sudah siap.';
      });
    } catch {
      updateStatus.textContent = 'Tidak dapat memeriksa versi. Periksa koneksi internet.';
    } finally { checkButton.disabled = false; }
  };
  function fallbackUpdate() {
    registration = null;
    checkButton.textContent = 'Muat ulang aplikasi';
    updateStatus.textContent = 'Muat ulang saat online untuk mengambil versi baru di perangkat ini.';
  }
  let workers;
  try { workers = navigator.serviceWorker; } catch {}
  if (workers) {
    let controlled = !!workers.controller;
    workers.addEventListener('controllerchange', () => {
      if (!controlled) { controlled = true; return; }
      if (!dirty() && !document.querySelector('dialog[open]')) return location.reload();
      notice.hidden = false;
      checkButton.textContent = 'Muat versi terbaru';
      updateStatus.textContent = 'Pembaruan siap. Simpan isian sebelum memuat ulang.';
    });
    registration = Promise.resolve().then(() => workers.register('/sw.js', {updateViaCache:'none'}));
    registration.then(reg => {
      const check = () => { if (!document.hidden) reg.update().catch(() => {}); };
      window.addEventListener('online',check);
      setInterval(check,300000);
      let lastCheck = Date.now();
      document.addEventListener('visibilitychange', () => {
        if (!document.hidden && Date.now()-lastCheck>60000) { lastCheck=Date.now(); check(); }
      });
    }).catch(fallbackUpdate);
  } else fallbackUpdate();
  return {farmFetch, exportXls, download, enter, login, qrLogin, logout, restore, password, api,
    register:(name,phone,username,password) => api('/api/auth/register',{name,phone,username,password}),
    get user(){ return user; }, get accountId(){ return accountId(); }, get shared(){ return team; }};
})();
