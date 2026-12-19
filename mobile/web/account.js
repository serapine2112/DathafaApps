'use strict';

window.AccountUI = (() => {
  const el = id => document.getElementById(id);
  const adminDialog = el('admin-dialog'), pwdDialog = el('password-dialog');
  const filters = [...el('admin-filters').querySelectorAll('button')];
  const statusNames = {pending:'Menunggu', active:'Aktif', disabled:'Nonaktif'};
  const actions = {approve:'Setujui', disable:'Nonaktifkan', enable:'Aktifkan', reset:'Reset kata sandi'};
  let signedIn = null, users = [], filter = 'all', revision = 0;

  function node(tag, text, cls) {
    const item = document.createElement(tag);
    if (cls) item.className = cls;
    if (text) item.textContent = text;
    return item;
  }
  function message(id, text = '', error = false) {
    const box = el(id);
    box.textContent = text;
    box.classList.toggle('error', error);
    if (error && text) box.scrollIntoView({block:'nearest'});
  }
  function busy(form, value) {
    form.setAttribute('aria-busy',String(value));
    for (const item of form.querySelectorAll('button,input')) item.disabled = value;
  }
  function submit(formId, handler) {
    const form = el(formId);
    const id = formId === 'password-form' ? 'password-error' : 'auth-message';
    form.onsubmit = async event => {
      event.preventDefault();
      if (form.getAttribute('aria-busy') === 'true') return;
      const button = form.querySelector('button[type=submit]');
      const label = button.textContent;
      busy(form,true);
      button.textContent = 'Memproses…';
      message(id);
      try {
        await handler();
      } catch (err) {
        message(id,err.message || 'Terjadi kesalahan. Silakan coba lagi.',true);
      } finally {
        button.textContent = label;
        busy(form,false);
      }
    };
  }

  for (const input of document.querySelectorAll('.acct-form input[type=password]')) {
    input.setAttribute('autocapitalize','none');
    input.setAttribute('autocorrect','off');
    input.spellcheck = false;
    const container = node('div','','acct-password'), button = node('button');
    button.type = 'button';
    button.setAttribute('aria-controls', input.id);
    button.innerHTML = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">' +
      '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/>' +
      '<circle cx="12" cy="12" r="3"/><path class="eye-slash" d="M3 3l18 18"/></svg>';
    input.before(container);
    container.append(input,button);
    function reveal(visible) {
      input.type = visible ? 'text' : 'password';
      button.setAttribute('aria-pressed',String(visible));
      button.setAttribute('aria-label',visible ? 'Sembunyikan kata sandi' : 'Tampilkan kata sandi');
    }
    reveal(false);
    button.onclick = () => reveal(input.type === 'password');
    input.form.addEventListener('reset', () => reveal(false));
  }

  const invisibleMarks = /[\u00ad\u061c\u200b-\u200f\u2060\u2066-\u2069\ufeff]/g;
  function phoneDigits(value) {
    return value.replace(invisibleMarks, '')
      .replace(/[０-９٠-٩۰-۹]/g, c => String(c.charCodeAt(0) & 15))
      .replace(/＋/g, '+').replace(/[\s().\-（）－\u2010-\u2015\u2212]/g, '')
      .replace(/^(?:\+?620?)?8/, '08');
  }
  function displayPhone(value) {
    const digits = phoneDigits(value);
    return /^\d*$/.test(digits) ? digits.replace(/(\d{4})(?=\d)/g, '$1-') : value;
  }
  function formatPhone(input) {
    const raw = input.value, formatted = displayPhone(raw);
    if (raw === formatted) return;
    const count = phoneDigits(raw.slice(0, input.selectionStart)).length;
    const caret = count ? count + Math.floor((count - 1) / 4) : 0;
    input.value = formatted;
    input.setSelectionRange(caret, caret);
  }
  for (const input of [el('login-phone'), el('register-phone'), el('wa-to')]) {
    input.addEventListener('beforeinput', event => {
      const pos = input.selectionStart;
      if (pos !== input.selectionEnd || event.isComposing || !event.cancelable) return;
      const back = event.inputType === 'deleteContentBackward' && input.value[pos-1] === '-';
      const forward = event.inputType === 'deleteContentForward' && input.value[pos] === '-';
      if (!back && !forward) return;
      event.preventDefault();
      input.setRangeText('', back ? pos-2 : pos, back ? pos : pos+2, 'start');
      formatPhone(input);
    });
    input.addEventListener('input', event => {
      if (!event.isComposing) formatPhone(input);
    });
    input.addEventListener('compositionend', () => formatPhone(input));
    input.addEventListener('change', () => formatPhone(input));
  }

  const phoneInUsername = 'Isian nama pengguna tampak seperti nomor HP. Periksa @nama pengguna di menu Akun saya pada HP yang sudah masuk.';
  function identity(prefix) {
    const number = el(prefix+'-phone'), handle = el(prefix+'-username');
    const phone = phoneDigits(number.value);
    const username = handle.value.replace(invisibleMarks,'').trim().replace(/^[@＠]/,'').trim();
    if (!/^08[0-9]{8,11}$/.test(phone))
      throw Error('Periksa nomor HP Indonesia. Contoh 0812-3456-7890 atau +62 812-3456-7890.');
    if (!/^[a-zA-Z0-9._]{3,30}$/.test(username)) {
      if (prefix === 'login' && /^08[0-9]{8,11}$/.test(phoneDigits(username))) throw Error(phoneInUsername);
      throw Error(el('username-help').textContent);
    }
    number.value = displayPhone(phone);
    handle.value = username;
    return {phone, username:username.toLowerCase()};
  }
  function page(id) {
    for (const name of ['auth-loading','login-form','register-form','auth-required','qr-form']) {
      el(name).hidden = name !== id;
    }
    el('forgot-help').hidden = true;
    el('forgot-password').setAttribute('aria-expanded','false');
    message('auth-message');
  }
  function loginPage() {
    el('register-form').reset();
    page('login-form');
  }
  function validatePassword(prefix) {
    const password = el(prefix).value;
    const confirmId = prefix === 'password-new' ? 'password-confirm' : 'register-confirm';
    if (password.length < 8) throw Error('Gunakan kata sandi minimal 8 karakter.');
    if (password !== el(confirmId).value) throw Error('Pengulangan kata sandi belum cocok.');
    return password;
  }
  async function accept(user) {
    if (!user) return loginPage();
    signedIn = user;
    for (const id of ['login-form','register-form']) el(id).reset();
    if (user.must_change) {
      page('auth-required');
      password();
    } else {
      await Mobile.enter(user);
    }
  }
  async function start() {
    if (AccessQR.mode === 'admin') {
      loginPage();
      el('login-title').textContent = 'Masuk admin';
      el('login-help').textContent = 'Khusus admin. Masukkan nomor HP, nama pengguna, dan kata sandi setiap kali membuka QR ini.';
      el('login-submit').textContent = 'Masuk sebagai admin';
      el('remember-me').closest('.auth-options').hidden = true;
      el('show-register').parentElement.hidden = el('scan-qr').hidden = el('download-link').hidden = true;
      el('admin-back').hidden = false;
      return;
    }
    if (AccessQR.mode === 'pegawai') {
      page('qr-form');
      try {
        const {username} = await AccessQR.preview();
        el('qr-employee-info').textContent = 'Kamu akan masuk sebagai @'+username+'. Lanjutkan hanya jika ini akunmu. Sesi di browser ini akan diganti.';
        el('qr-confirm').hidden = el('qr-confirm').disabled = false;
      } catch (err) {
        el('qr-employee-info').textContent = 'Pindai ulang QR dari admin utama atau masuk secara manual.';
        message('auth-message',err.message,true);
      }
      return;
    }
    try {
      await accept(await Mobile.restore());
    } catch (err) {
      loginPage();
      message('auth-message',err.message || 'Sesi tidak dapat diperiksa. Masuk kembali.',true);
    }
  }
  el('show-login').onclick = loginPage;
  el('show-register').onclick = () => {
    el('register-phone').value = displayPhone(el('login-phone').value);
    el('register-username').value = el('login-username').value;
    el('login-form').reset();
    page('register-form');
  };
  el('forgot-password').onclick = () => {
    const help = el('forgot-help');
    help.hidden = !help.hidden;
    el('forgot-password').setAttribute('aria-expanded',String(!help.hidden));
  };
  submit('login-form', async () => {
    const {phone, username} = identity('login');
    const password = el('login-password').value;
    if (Array.from(password).length < 8 || !password.trim())
      throw Error('Periksa isian kata sandi. Gunakan minimal 8 karakter sesuai kata sandi akun.');
    const adminOnly = AccessQR.mode === 'admin';
    const user = await Mobile.login(phone, username, password, el('remember-me').checked, adminOnly).catch(err => {
      if (err.status !== 401 || /kedaluwarsa/i.test(err.message)) throw err;
      if (/^08[0-9]{8,11}$/.test(phoneDigits(username))) throw Error(phoneInUsername);
      if (password.trim() !== password || /[^\S ]/.test(password) || password.replace(invisibleMarks,'') !== password)
        throw Error('Ada spasi di ujung kata sandi, spasi khusus, atau karakter tersembunyi. Ketik ulang kata sandi persis seperti saat membuatnya.');
      if (/[‘’“”‐‑‒–—−…]/.test(password))
        throw Error('Periksa tanda baca pada kata sandi. Papan ketik bisa mengganti tanda kutip, titik, atau tanda hubung secara otomatis.');
      throw err;
    });
    if (adminOnly) history.replaceState(null,'','/app-v3');
    await accept(user);
    if (adminOnly) admin();
  });
  submit('qr-form', async () => {
    const user = await AccessQR.signIn().catch(err => {
      if (err.qrUsed) {
        el('qr-confirm').hidden = true;
        el('qr-employee-info').textContent = 'QR ini sudah digunakan. Masuk secara manual atau minta QR baru setelah masalah sesi teratasi.';
      }
      throw err;
    });
    history.replaceState(null,'','/app-v3');
    await accept(user);
  });
  submit('register-form', async () => {
    const name = el('register-name').value.trim();
    const {phone, username} = identity('register');
    if (name.length < 2) throw Error('Isi nama lengkap minimal 2 karakter.');
    await Mobile.register(name, phone, username, validatePassword('register-password'));
    loginPage();
    el('login-phone').value = displayPhone(phone);
    el('login-username').value = username;
    message('auth-message','Pendaftaran terkirim. Kamu bisa masuk setelah admin menyetujui akunmu.');
    el('auth-message').focus();
  });

  function password() {
    if (!signedIn || pwdDialog.open) return;
    const required = signedIn.must_change;
    el('password-form').reset();
    message('password-error');
    el('password-current-label').textContent = required ? 'Kata sandi sementara dari admin' : 'Kata sandi saat ini';
    el('password-info').textContent = 'Setelah mengganti kata sandi, kamu perlu masuk kembali di semua perangkat.';
    el('password-cancel').textContent = required ? 'Keluar' : 'Batal';
    pwdDialog.showModal();
  }
  async function signOut() {
    try { await Mobile.logout(); }
    catch (err) { message(pwdDialog.open ? 'password-error' : 'auth-message',err.message,true); }
  }
  el('auth-change').onclick = password;
  el('auth-signout').onclick = signOut;
  el('password-cancel').onclick = () => signedIn?.must_change ? signOut() : pwdDialog.close();
  pwdDialog.oncancel = e => {
    if (signedIn?.must_change || el('password-form').getAttribute('aria-busy') === 'true') e.preventDefault();
  };
  pwdDialog.onclose = () => el('password-form').reset();
  submit('password-form', async () => {
    const current = el('password-current').value, next = validatePassword('password-new');
    if (current === next) throw Error('Pilih kata sandi baru yang berbeda.');
    await Mobile.password(current,next);
    el('password-form').reset();
  });

  function userRow(user) {
    const row = node('div','','admin-user');
    row.dataset.userId = String(user.id);
    const initials = user.name.trim().split(/\s+/).slice(0,2).map(s => s[0]).join('').toUpperCase();
    const avatar = node('span',initials,'acct-avatar');
    avatar.setAttribute('aria-hidden','true');
    const info = node('div','','acct-info');
    const role = user.is_primary ? 'Admin utama' : user.role === 'admin' ? 'Admin' : 'Petugas';
    info.append(node('strong',user.name),
      node('small',user.username ? '@'+user.username : 'Belum ada nama pengguna',user.username ? 'acct-handle' : ''),
      node('small',user.phone+' · '+role));
    if (user.created_at) {
      const date = new Date(user.created_at);
      if (!isNaN(date)) info.append(node('small','Daftar ' + date.toLocaleDateString('id-ID',
        {day:'numeric', month:'short', year:'numeric', timeZone:'Asia/Jakarta'})));
    }
    if (user.must_change) info.append(node('small','Perlu ganti kata sandi'));
    row.append(avatar, info, node('span',statusNames[user.status],'acct-badge '+user.status));
    if (user.role === 'admin') return row;
    const group = node('div','','acct-actions');
    group.setAttribute('role','group');
    group.setAttribute('aria-label','Kelola '+user.name);
    function action(key) {
      const btn = node('button',actions[key],key === 'approve' || key === 'enable' ? 'primary' : 'outline');
      btn.type = 'button';
      btn.dataset.action = key;
      btn.onclick = () => updateUser(user,key);
      group.append(btn);
    }
    if (user.status === 'pending') action('approve');
    if (signedIn.is_primary && user.status === 'active' && user.username && !user.must_change) {
      const qr = node('button','QR pegawai','outline');
      qr.type = 'button';
      qr.dataset.action = 'qr';
      qr.onclick = () => manageQR('pegawai',user);
      group.append(qr);
      if (user.qr_pending) {
        const revoke = node('button','Cabut QR','outline');
        revoke.type = 'button';
        revoke.dataset.action = 'revoke';
        revoke.onclick = () => manageQR('revoke',user);
        group.append(revoke);
      }
    }
    if (user.status === 'active') action('reset');
    if (user.status === 'disabled') action('enable');
    else action('disable');
    row.append(group);
    return row;
  }
  function renderUsers() {
    const query = el('admin-search').value.trim().toLowerCase();
    const username = query.replace(/^@/,'');
    const digits = query.replace(/[+\s()-]/g,'').replace(/^0/,'62');
    const found = users.filter(user => {
      if (filter !== 'all' && user.status !== filter) return false;
      return user.name.toLowerCase().includes(query) || user.username?.toLowerCase().includes(username) ||
        (digits && user.phone.replace(/\D/g,'').includes(digits));
    });
    for (const button of filters) {
      const status = button.dataset.status;
      button.setAttribute('aria-pressed',String(status === filter));
      button.querySelector('strong').textContent = users.filter(u=>status==='all' || u.status===status).length;
    }
    el('admin-users').replaceChildren(...found.map(userRow));
    el('admin-empty').hidden = found.length > 0;
  }
  async function refresh(text = '') {
    const rev = ++revision;
    message('admin-message','Memuat pengguna…');
    busy(el('admin-overview'),true);
    try {
      const result = await Mobile.api('/api/admin/users');
      if (rev !== revision) return;
      users = result.users.slice().sort((a,b) => Number(b.status==='pending') - Number(a.status==='pending'));
      renderUsers();
      message('admin-message',text);
    } catch (err) {
      if (rev === revision) message('admin-message',err.message,true);
    } finally {
      if (rev === revision) busy(el('admin-overview'),false);
    }
  }
  async function updateUser(user, action) {
    const who = user.name+(user.username ? ' @'+user.username : '')+' ('+user.phone+')';
    if (action === 'disable' && !confirm('Nonaktifkan akun '+who+'? Akses pengguna akan dicabut.')) return;
    if (action === 'reset' && !confirm('Buat kata sandi sementara untuk '+who+'? Kata sandi sebelumnya tidak bisa digunakan lagi.')) return;
    const rev = ++revision;
    busy(el('admin-overview'),true);
    message('admin-message','Menyimpan perubahan…');
    try {
      const url = '/api/admin/users/'+user.id;
      if (action === 'reset') {
        const result = await Mobile.api(url+'/reset',{});
        if (rev !== revision) return;
        el('temporary-who').textContent = who;
        el('temporary-password').textContent = result.temporary_password;
        el('admin-overview').hidden = true;
        el('admin-temporary').hidden = false;
        adminDialog.setAttribute('aria-labelledby','temporary-title');
        el('temporary-title').focus();
        return;
      }
      const status = action === 'disable' ? 'disabled' : 'active';
      await Mobile.api(url+'/status',{status});
      if (rev !== revision) return;
      await refresh('Akun '+user.name+(status==='active' ? ' sudah aktif.' : ' dinonaktifkan.'));
    } catch (err) {
      if (rev === revision) message('admin-message',err.message,true);
    } finally {
      if (rev===revision) busy(el('admin-overview'),false);
    }
  }
  async function manageQR(kind,user) {
    if (!signedIn?.is_primary || !adminDialog.open) return;
    if (kind === 'pegawai' && !confirm('Sudah memeriksa identitas '+user.name+' (@'+user.username+')? QR ini membuka akun pegawai tersebut selama masih berlaku dan menggantikan QR sebelumnya.')) return;
    if (kind === 'revoke' && !confirm('Cabut QR yang belum terpakai untuk @'+user.username+'?')) return;
    const rev = ++revision;
    busy(el('admin-overview'),true);
    message('admin-message','Memproses QR…');
    try {
      if (kind === 'revoke') {
        await AccessQR.revoke(user.id);
        if (rev === revision) await refresh('QR yang belum dipakai untuk @'+user.username+' sudah dicabut.');
        return;
      }
      await AccessQR.show(kind,user);
      if (rev === revision) message('admin-message');
    } catch (err) {
      if (rev === revision) message('admin-message',err.message,true);
    } finally {
      if (rev === revision) busy(el('admin-overview'),false);
    }
  }
  el('admin-qr-login').onclick = () => manageQR('admin');
  const wa = el('wa-dialog'), config = el('wa-config');
  let waLoading = false, waOpen = false;
  function clearSecrets() {
    el('wa-token').value = el('wa-password').value = '';
  }
  function renderWhatsapp(data) {
    el('wa-content').hidden = false;
    el('wa-state').textContent = data.configured
      ? (data.active ? 'Aktif' : 'Belum aktif') + ' · ' + data.recipient : 'Belum terhubung';
    el('wa-edit-label').textContent = data.configured ? 'Ubah pengaturan atau hapus koneksi' : 'Hubungkan ke Meta';
    el('wa-controls').hidden = el('wa-remove').hidden = !data.configured;
    el('wa-toggle').hidden = !data.tested;
    el('wa-toggle').textContent = data.active ? 'Jeda notifikasi' : 'Aktifkan';
    el('wa-edit').open = !data.configured;
    if (!data.configured) el('wa-to').value = displayPhone(signedIn.phone);
    el('wa-toggle').onclick = () => {
      if (!data.active && !confirm('Pesan uji sudah diterima oleh nomor tujuan yang benar? Aktifkan notifikasi untuk setiap perubahan rekap Bersama?')) return;
      whatsapp({action:data.active ? 'pause' : 'enable',received:!data.active});
    };
    el('wa-history').hidden = !data.configured;
    const list = el('wa-events');
    list.replaceChildren();
    if (!data.events.length) list.append(node('li','Belum ada pemberitahuan kandang.'));
    for (const item of data.events) {
      const [coop,date,action,amounts] = item.parts;
      const li = node('li');
      li.append(node('strong',action+' · Kandang '+coop+' · '+date), node('div',amounts),node('small',item.message));
      if (item.retry && data.active) {
        const button = node('button','Kirim ulang','link');
        button.type = 'button';
        button.onclick = () => {
          if (confirm('Periksa WhatsApp dahulu agar pesan tidak terkirim dua kali. Kirim ulang '+action+' untuk kandang '+coop+'?'))
            whatsapp({action:'retry',id:item.id});
        };
        li.append(button);
      }
      list.append(li);
    }
  }
  async function whatsapp(body) {
    if (!signedIn?.is_primary || !waOpen || waLoading) return;
    waLoading = true;
    busy(wa,true);
    message('wa-message',body ? 'Memproses…' : 'Memeriksa pengaturan…');
    try {
      const data = await Mobile.api('/api/admin/whatsapp',body);
      if (!waOpen) return;
      config.reset();
      renderWhatsapp(data);
      const messages = {save:'Tersimpan. Kirim pesan uji untuk memeriksa nomor dan templat.',
        enable:'Pengiriman otomatis aktif.', pause:'Pengiriman dijeda.', remove:'Koneksi dihapus.',
        retry:'Periksa hasil terbaru di riwayat pengiriman.'};
      message('wa-message',data.feedback || messages[body?.action] || '');
    } catch (err) {
      message('wa-message',err.message,true);
    } finally {
      clearSecrets();
      waLoading = false;
      busy(wa,false);
    }
  }
  el('admin-wa').onclick = () => {
    if (!signedIn?.is_primary || wa.open) return;
    waOpen = true;
    wa.showModal();
    whatsapp();
  };
  el('wa-close').onclick = () => wa.close();
  el('wa-copy').onclick = async () => {
    try {
      await navigator.clipboard.writeText(el('wa-template').textContent);
      el('wa-copy').textContent = 'Templat tersalin';
    } catch {
      el('wa-copy').textContent = 'Tekan lama teks templat untuk menyalin';
    }
  };
  wa.oncancel = e => { if (waLoading) e.preventDefault(); };
  wa.onclose = () => {
    waOpen = false;
    el('wa-copy').textContent = 'Salin templat';
    config.reset();
    clearSecrets();
    el('wa-content').hidden = true;
    el('wa-events').replaceChildren();
    message('wa-message');
  };
  el('wa-refresh').onclick = () => whatsapp();
  el('wa-test').onclick = () => {
    if (confirm('Kirim satu pesan uji WhatsApp melalui Meta ke nomor yang disimpan?')) whatsapp({action:'test'});
  };
  el('wa-remove').onclick = () => {
    if (!el('wa-password').value) {
      message('wa-message','Isi kata sandi admin untuk menghapus koneksi.',true);
      el('wa-password').focus();
      return;
    }
    if (confirm('Hentikan notifikasi dan hapus token WhatsApp dari server ini?'))
      whatsapp({action:'remove',password:el('wa-password').value});
  };
  config.onsubmit = event => {
    event.preventDefault();
    if (!window.isSecureContext) {
      message('wa-message','Buka DathafaApps melalui HTTPS untuk menyimpan token.',true);
      return;
    }
    whatsapp({action:'save',sender:el('wa-sender').value.trim(),to:el('wa-to').value,
      token:el('wa-token').value.trim(),password:el('wa-password').value,consent:el('wa-consent').checked});
  };
  el('admin-qr-download').onclick = () => manageQR('unduh');
  el('qr-display').addEventListener('close', () => { if (adminDialog.open) refresh(); });
  function clearTemporary() {
    el('temporary-who').textContent = '';
    el('temporary-password').textContent = '';
    message('temporary-feedback');
    el('admin-temporary').hidden = true;
    el('admin-overview').hidden = false;
    adminDialog.setAttribute('aria-labelledby','admin-title');
  }
  el('temporary-copy').onclick = async () => {
    const rev = revision;
    try {
      await navigator.clipboard.writeText(el('temporary-password').textContent);
      if (rev === revision) message('temporary-feedback','Kata sandi disalin.');
    } catch {
      if (rev === revision) message('temporary-feedback','Tekan lama kata sandi untuk menyalinnya.');
    }
  };
  el('temporary-close').onclick = () => { clearTemporary(); refresh(); };
  for (const button of filters) button.onclick = () => {
    filter = button.dataset.status;
    renderUsers();
  };
  el('admin-search').oninput = renderUsers;
  el('admin-refresh').onclick = () => refresh();
  el('admin-close').onclick = () => adminDialog.close();
  adminDialog.oncancel = event => {
    if (el('admin-overview').getAttribute('aria-busy') === 'true') event.preventDefault();
  };
  adminDialog.onclose = () => {
    revision++;
    clearTemporary();
    users = [];
    filter = 'all';
    el('admin-search').value = '';
    renderUsers();
    message('admin-message');
  };
  function admin() {
    if (signedIn?.role !== 'admin' || signedIn.must_change || adminDialog.open) return;
    el('admin-qr-tools').hidden = !signedIn.is_primary;
    el('admin-wa').hidden = !signedIn.is_primary;
    el('admin-drive').hidden = !signedIn.is_primary;
    el('admin-empty').hidden = true;
    adminDialog.showModal();
    refresh();
  }
  document.addEventListener('DOMContentLoaded',start,{once:true});
  return {start,admin,password};
})();
