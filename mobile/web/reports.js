'use strict';

window.Reports = (() => {
  const el = id => document.getElementById(id);
  const dialog = el('proof-dialog'), consent = el('attach-photo');
  let source = null, visible = new Set(), selected = null;

  function configure(user, team) {
    const admin = user.role === 'admin';
    document.querySelector('#flock .toolbar').hidden = !admin;
    el('actions-heading').hidden = !admin;
    el('access-note').textContent = admin ?
      'Pilih Edit untuk memperbaiki atau menghapus satu catatan. Rekap akan dihitung ulang.' :
      'Kamu bisa melihat dan mengunduh rekap. Kirim laporan baru dari Skrining dan hubungi admin untuk koreksi.';
    if (!admin) el('coop-empty').textContent = 'Belum ada laporan untuk bulan dan kandang ini.';
    el('proof-option').hidden = !team || !source;
  }

  function selectPhoto(frame) {
    source = frame && !frame.example ? frame.image : null;
    if (!source) consent.checked = false;
    el('proof-option').hidden = !source || !Mobile.shared;
  }

  function thumbnail(image) {
    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d');
    for (const size of [480, 384, 280, 200]) {
      const ratio = Math.min(1, size / Math.max(image.width,image.height));
      canvas.width = Math.max(1, Math.round(image.width*ratio));
      canvas.height = Math.max(1, Math.round(image.height*ratio));
      ctx.drawImage(image,0,0,canvas.width,canvas.height);
      for (const quality of [.78, .62, .46]) {
        const jpeg = canvas.toDataURL('image/jpeg', quality);
        if (!jpeg.startsWith('data:image/jpeg;base64,')) break;
        const encoded = jpeg.split(',')[1];
        if (encoded.length < 43692) return encoded;
      }
    }
    throw Error('Foto tidak dapat diperkecil. Lepas centang lampiran untuk mengirim tanpa foto.');
  }

  function caseId() {
    return 'DA-' + Array.from(crypto.getRandomValues(new Uint8Array(4)),
      b => b.toString(16).padStart(2, '0')).join('').toUpperCase();
  }

  async function submit(values) {
    const data = {...values,case_id:values.case_id || caseId()};
    if (Mobile.shared && source && consent.checked) data.photo = thumbnail(source);
    const res = await Mobile.farmFetch('/api/reports', {method:'POST',body:JSON.stringify(data)});
    const receipt = await res.json();
    consent.checked = false;
    return receipt;
  }

  function message(receipt) {
    if (receipt?.photo_saved === false && receipt.photo_error)
      return 'Laporan tersimpan tanpa foto. ' + receipt.photo_error + ' Simpan foto aslinya dan hubungi admin.';
    if (receipt?.photo_saved && receipt.photo_storage === 'drive')
      return 'Laporan tersimpan di rekap bulanan. Bukti foto tersimpan di Google Drive admin.';
    if (receipt?.photo_saved === false)
      return 'Laporan tersimpan tanpa foto karena kuota penuh. Simpan bukti di perangkat dan hubungi admin.';
    if (receipt?.photo_saved) return 'Laporan dan bukti foto tersimpan di rekap bulanan.';
    return 'Laporan tersimpan di rekap bulanan.';
  }

  function summary(data) {
    visible = new Set(data.photos || []);
    const usage = data.photo_usage, state = el('proof-usage');
    state.hidden = !usage;
    if (!usage) return;
    const mb = bytes => (bytes/1048576).toLocaleString('id-ID',{maximumFractionDigits:2});
    state.textContent = 'Bukti foto · Server ' + mb(usage.used) + ' dari ' + mb(usage.limit) + ' MB terpakai';
    if (usage.drive_active || usage.drive_count)
      state.textContent += ' · Google Drive ' + usage.drive_count + ' foto (' + mb(usage.drive_used) + ' MB)' + (usage.drive_active ? '' : ' · Dijeda');
    if (usage.drive_pending) state.textContent += ' · ' + usage.drive_pending + ' penghapusan tertunda';
    if (!usage.drive_active && usage.limit - usage.used < 32768) state.textContent += ' · Ruang hampir habis';
  }

  function link(cell, item) {
    if (!visible.has(item.id)) return;
    const button = document.createElement('button');
    button.className = 'link show-proof';
    button.type = 'button';
    button.textContent = 'Lihat foto';
    button.onclick = () => open(item);
    cell.append(button);
  }

  async function open(item) {
    const ticket = selected = {id:item.id};
    el('proof-title').textContent = 'Bukti foto · Kandang ' + item.coop;
    el('proof-caption').textContent = [ledger.describe(item),
      item.date.split('-').reverse().join('/'),item.reporter,item.case_id].filter(Boolean).join(' · ');
    el('proof-state').textContent = 'Memuat foto…';
    el('proof-image').hidden = el('proof-remove').hidden = true;
    dialog.showModal();
    try {
      const data = await Mobile.api('/api/reports/'+item.id+'/photo');
      if (selected !== ticket) return;
      const image = el('proof-image');
      image.src = 'data:image/jpeg;base64,' + data.photo;
      await image.decode();
      if (selected !== ticket) return;
      image.hidden = false;
      el('proof-state').textContent = 'Salinan terkompresi dari foto saat laporan dibuat.';
      el('proof-remove').hidden = Mobile.user.role !== 'admin';
    } catch (error) {
      if (selected === ticket) el('proof-state').textContent = 'Foto tidak dapat ditampilkan. '+error.message;
    }
  }

  el('proof-close').onclick = () => dialog.close();
  dialog.onclose = () => {
    selected = null;
    el('proof-image').removeAttribute('src');
  };
  el('proof-remove').onclick = async () => {
    if (!selected || Mobile.user?.role !== 'admin' ||
        !confirm('Hapus bukti foto ini secara permanen dari rekap aktif? Isi laporan tetap tersimpan.')) return;
    const ticket = selected;
    el('proof-remove').disabled = true;
    try {
      const result = await Mobile.api('/api/admin/reports/'+ticket.id+'/remove-photo',{});
      if (result.photo_pending) alert('Foto dilepas dari laporan. Admin utama perlu mengulangi penghapusan di menu Google Drive.');
      if (selected === ticket) dialog.close();
      ledger.openPage();
    } catch (error) {
      if (selected === ticket) el('proof-state').textContent = error.message;
    } finally { el('proof-remove').disabled = false; }
  };

  const editor = el('entry'), entryDialog = el('entry-dialog'), confirmation = el('delete-confirm');
  let original, refreshLedger, deleting = false;
  function prepareDelete(row, refresh) {
    original = row;
    refreshLedger = refresh;
    el('entry-delete').hidden = !row || Mobile.user?.role !== 'admin';
    editor.hidden = false;
    confirmation.hidden = true;
    entryDialog.setAttribute('aria-labelledby', 'entry-title');
  }
  el('entry-delete').onclick = () => {
    if (!original || Mobile.user?.role !== 'admin' || editor.inert || deleting) return;
    const row = original;
    el('delete-detail').textContent = ['Kandang ' + row.coop,
      row.date.split('-').reverse().join('/'),ledger.describe(row),row.reporter].filter(Boolean).join(' · ');
    el('delete-effect').textContent = (visible.has(row.id)
      ? 'Catatan dan bukti fotonya akan dihapus permanen.'
      : 'Catatan ini akan dihapus permanen.') +
      ' Jumlah ayam di kandang ini akan dihitung ulang sejak tanggal laporan.';
    el('delete-error').textContent = '';
    entryDialog.setAttribute('aria-labelledby','delete-heading');
    editor.hidden = true;
    confirmation.hidden = false;
    el('delete-cancel').focus();
  };
  el('delete-cancel').onclick = () => {
    if (deleting) return;
    prepareDelete(original, refreshLedger);
    el('entry-delete').focus();
  };
  entryDialog.addEventListener('cancel', event => {
    if (confirmation.hidden) return;
    event.preventDefault();
    if (!deleting) el('delete-cancel').click();
  });
  el('delete-accept').onclick = async () => {
    if (!original || Mobile.user?.role !== 'admin' || deleting || confirmation.hidden) return;
    const row = original;
    deleting = el('delete-accept').disabled = el('delete-cancel').disabled = true;
    el('delete-accept').textContent = 'Menghapus…';
    el('delete-error').textContent = '';
    try {
      const response = await Mobile.farmFetch('/api/records/'+row.id,
        {method:'DELETE', body:JSON.stringify({previous:row})});
      const pending = (await response.json())?.photo_pending;
      entryDialog.close();
      await refreshLedger('Catatan di kandang ' + row.coop + ' dihapus.' +
        (pending ? ' Penghapusan foto di Google Drive tertunda. Hubungi admin utama.' : ''));
    } catch (error) {
      el('delete-error').textContent = error.message;
    } finally {
      deleting = el('delete-accept').disabled = el('delete-cancel').disabled = false;
      el('delete-accept').textContent = 'Ya, hapus';
    }
  };

  return {configure, selectPhoto, caseId, submit, message, summary, link, prepareDelete};
})();
