'use strict';

(() => {
  const el = id => document.getElementById(id);
  const path = '/api/admin/drive';
  const result = el('drive-result');
  async function complete() {
    const params = new URLSearchParams(location.search);
    history.replaceState(null, '', location.pathname);
    try {
      const response = await fetch(path, {
        method:'POST', credentials:'same-origin', redirect:'error', cache:'no-store',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify({action:'complete', code:params.get('code'), state:params.get('state')})
      });
      const data = await response.json();
      result.textContent = response.ok && data.drive_active ? 'Google Drive terhubung.'
        : data.error || 'Sambungan belum aktif. Periksa dashboard admin.';
    } catch {
      result.textContent = 'Periksa koneksi internet dan status Google Drive di dashboard admin.';
    }
  }
  if (result) { complete(); return; }

  const dialog = el('drive-dialog'), form = el('drive-form'), message = el('drive-message');
  const toggle = el('drive-toggle'), remove = el('drive-remove'), clean = el('drive-clean');
  let busy = false, active = false;
  function show(data) {
    el('drive-body').hidden = false;
    active = data.drive_active;
    el('drive-uri').textContent = data.redirect_uri;
    el('drive-state').textContent = active ? 'Unggahan aktif' : data.configured ? 'Unggahan dijeda' : 'Belum terhubung';
    const usage = data.drive_count + ' foto di Google Drive · ' + data.drive_pending + ' penghapusan tertunda.';
    el('drive-usage').textContent = (data.configured ? usage + ' ' : '') +
      (active ? 'Jika unggahan gagal, laporan tetap tersimpan tanpa foto.'
        : 'Lampiran baru memakai ruang penyimpanan server.');
    toggle.hidden = !data.configured;
    toggle.textContent = active ? 'Jeda unggahan' : 'Aktifkan unggahan';
    clean.hidden = !data.drive_pending;
    remove.hidden = !data.configured || data.linked;
    el('drive-heading').textContent = !data.configured ? 'Hubungkan akun Google'
      : data.linked ? 'Perbarui izin akun yang sama' : 'Perbarui izin atau putuskan koneksi';
    el('drive-settings').open = !data.configured;
  }

  async function update(body) {
    if (busy || !dialog.open || !Mobile.user?.is_primary) return;
    busy = true;
    message.textContent = 'Memeriksa Google Drive…';
    const buttons = dialog.querySelectorAll('button:not(#drive-close)');
    buttons.forEach(b => b.disabled = true);
    try {
      if (body?.action === 'cleanup') {
        await Mobile.api(path + '/cleanup', {});
        body = undefined;
      }
      const data = await Mobile.api(path, body);
      if (!dialog.open || !Mobile.user?.is_primary) return;
      if (data.url) {
        form.reset();
        location.assign(data.url);
        return;
      }
      show(data);
      message.textContent = '';
    } catch (error) {
      message.textContent = error.message;
    } finally {
      el('drive-password').value = el('drive-secret').value = '';
      buttons.forEach(b => b.disabled = false);
      busy = false;
    }
  }
  el('admin-drive').onclick = () => {
    if (busy || !Mobile.user?.is_primary || dialog.open) return;
    dialog.showModal();
    update();
  };
  el('drive-close').onclick = () => dialog.close();
  dialog.onclose = () => {
    form.reset();
    el('drive-body').hidden = true;
    message.textContent = '';
  };
  el('admin-dialog').addEventListener('close', () => dialog.close());
  el('drive-refresh').onclick = () => update();
  toggle.onclick = () => update({action:active ? 'pause' : 'resume'});
  clean.onclick = () => update({action:'cleanup'});
  remove.onclick = () => {
    const password = el('drive-password').value;
    if (!password) {
      message.textContent = 'Masukkan kata sandi admin untuk memutuskan koneksi.';
      el('drive-password').focus();
    } else if (confirm('Hapus koneksi Google Drive dari server? Lampiran baru akan disimpan di server.')) {
      update({action:'remove', password});
    }
  };
  form.onsubmit = event => {
    event.preventDefault();
    if (!window.isSecureContext) {
      message.textContent = 'Buka DathafaApps melalui HTTPS di Safari atau Chrome.';
      return;
    }
    update({action:'connect',client_id:el('drive-client').value.trim(),
      client_secret:el('drive-secret').value.trim(), password:el('drive-password').value});
  };
})();
