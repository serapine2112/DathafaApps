'use strict';
window.AccessQR = (() => {
  const el = id => document.getElementById(id);
  const base = location.origin + '/app-v3?masuk=';
  const adminURL = base + 'admin', employeeURL = base + 'pegawai#', downloadURL = location.origin + '/unduh';
  const validToken = value => /^[A-Za-z0-9_-]{43}$/.test(value);
  const mode = location.pathname === '/app-v3' ? new URLSearchParams(location.search).get('masuk') : null;
  let ticket = '';
  if (mode === 'pegawai') {
    ticket = location.hash.slice(1);
    history.replaceState(null, '', '/app-v3?masuk=pegawai');
  }
  function draw(canvas, value) {
    const code = qrcode(0,'M');
    code.addData(value);
    code.make();
    const size = code.getModuleCount(), scale = 14;
    canvas.width = canvas.height = (size + 8) * scale;
    const pen = canvas.getContext('2d');
    pen.fillStyle = '#fff';
    pen.fillRect(0,0,canvas.width,canvas.height);
    pen.fillStyle = '#102721';
    for (let y=0; y<size; y++) {
      for (let x=0; x<size; x++) {
        if (code.isDark(y,x)) pen.fillRect((x+4)*scale,(y+4)*scale,scale,scale);
      }
    }
  }
  function saveLink(link, canvas, kind) {
    link.href = canvas.toDataURL('image/png');
    link.download = 'QR-'+kind+'-DathafaApps.png';
    link.hidden = false;
  }
  if (el('public-qr')) {
    const canvas = el('download-code');
    draw(canvas,downloadURL);
    saveLink(el('download-code-save'),canvas,'Unduh');
    el('public-qr').hidden = false;
    return;
  }
  async function preview() {
    if (!validToken(ticket)) throw Error('Kode QR tidak lengkap atau halaman telah dimuat ulang.');
    return Mobile.api('/api/auth/qr/preview',{token:ticket});
  }
  async function signIn() {
    if (!validToken(ticket)) throw Error('Pindai ulang QR dari admin utama atau masuk secara manual.');
    const user = await Mobile.qrLogin(ticket).catch(error => {
      if (error.qrUsed || error.status === 401) ticket = '';
      throw error;
    });
    ticket = '';
    return user;
  }

  const display = el('qr-display'), image = el('qr-image'), link = el('qr-save');
  const countdown = el('qr-countdown'), cancelCode = el('qr-revoke');
  const endpoint = id => '/api/admin/users/'+id+'/qr';
  const revoke = id => Mobile.api(endpoint(id)+'/revoke',{});
  let issuedFor, timer;
  function erase() {
    clearInterval(timer);
    issuedFor = null;
    image.width = image.height = 0;
    link.removeAttribute('href');
    image.hidden = link.hidden = countdown.hidden = cancelCode.hidden = true;
    el('qr-feedback').textContent = countdown.textContent = el('qr-description').textContent = '';
  }
  function showTimer(deadline) {
    const seconds = Math.ceil((deadline-Date.now())/1000);
    if (seconds <= 0) {
      erase();
      el('qr-feedback').textContent = 'QR kedaluwarsa. Buat QR baru jika pegawai masih memerlukannya.';
      return;
    }
    countdown.textContent = 'Batas waktu  '+Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0');
  }
  async function show(kind,person) {
    erase();
    if (typeof window.qrcode !== 'function') throw Error('Pembuatan QR belum siap. Muat ulang aplikasi.');
    const started = Date.now();
    const data = person ? await Mobile.api(endpoint(person.id),{}) : await Mobile.api('/api/admin/qr');
    if (!el('admin-dialog').open) return;
    image.hidden = false;
    if (person) {
      if (!validToken(data.token)) throw Error('Pembuatan QR gagal. Silakan coba lagi.');
      issuedFor = person.id;
      el('qr-title').textContent = 'QR pegawai';
      el('qr-description').textContent = 'Khusus @'+person.username+'. Tunjukkan hanya kepada pemilik akun. QR berlaku sekali selama 5 menit. Menutup tampilan ini tidak mencabut QR.';
      draw(image,employeeURL+data.token);
      cancelCode.hidden = countdown.hidden = false;
      const deadline = started + data.expires_in * 1000;
      timer = setInterval(() => showTimer(deadline), 1000);
      showTimer(deadline);
    } else {
      const admin = kind === 'admin';
      el('qr-title').textContent = admin ? 'QR admin' : 'QR unduhan';
      el('qr-description').textContent = admin ?
        'Pindai untuk membuka halaman khusus admin. Tetap masukkan nomor HP, nama pengguna, dan kata sandi.' :
        'Pindai untuk mengunduh APK Android atau melihat cara memasang aplikasi di iPhone.';
      draw(image,admin ? adminURL : downloadURL);
      if (!window.DathafaAndroid) saveLink(link,image,admin ? 'Admin' : 'Unduh');
    }
    display.showModal();
  }
  cancelCode.onclick = async () => {
    const id = issuedFor;
    if (!id) return;
    cancelCode.disabled = true;
    try {
      await revoke(id);
      if (issuedFor === id) {
        erase();
        el('qr-feedback').textContent = 'QR yang belum terpakai sudah dicabut. Sesi yang sudah masuk tetap aktif.';
      }
    } catch (err) {
      if (issuedFor === id) el('qr-feedback').textContent = err.message;
    } finally { cancelCode.disabled = false; }
  };
  el('qr-close').onclick = () => display.close();
  display.addEventListener('close',erase);

  const scanner = el('qr-scanner'), video = el('qr-video'), file = el('qr-file');
  const scanInfo = el('qr-scan-message'), camera = el('qr-camera');
  const surface = document.createElement('canvas'), ctx = surface.getContext('2d',{willReadFrequently:true});
  let library, stream, attempt = 0, frame;
  function decoder() {
    if (!library) library = new Promise((resolve,reject) => {
      const script = document.createElement('script');
      script.src = '/static/qr/jsqr.min.js';
      script.onload = resolve;
      script.onerror = () => {
        library = null;
        reject(Error('Pemindai belum siap. Muat ulang aplikasi saat terhubung ke internet.'));
      };
      document.head.append(script);
    });
    return library;
  }
  function stop() {
    attempt++;
    clearTimeout(frame);
    if (stream) stream.getTracks().forEach(t => t.stop());
    stream = video.srcObject = null;
    video.hidden = true;
    camera.hidden = camera.disabled = false;
    surface.width = surface.height = 0;
  }
  function read(source,w,h,maximum) {
    const scale = Math.min(1,maximum/Math.max(w,h));
    const width = surface.width = Math.max(1,Math.round(w*scale));
    const height = surface.height = Math.max(1,Math.round(h*scale));
    ctx.drawImage(source,0,0,width,height);
    const code = jsQR(ctx.getImageData(0,0,width,height).data,width,height,{inversionAttempts:'dontInvert'});
    if (!code) return false;
    const value = code.data;
    const employee = value.startsWith(employeeURL) && validToken(value.slice(employeeURL.length));
    if (!employee && value !== adminURL && value !== downloadURL) {
      scanInfo.textContent = 'QR ini tidak dikenali. Pakai QR dari DathafaApps di situs ini.';
      return false;
    }
    stop();
    scanner.close();
    if (employee) location.replace(value);
    else location.assign(value);
    return true;
  }
  function scanFrame(id) {
    if (id !== attempt || !scanner.open) return;
    try {
      if (video.readyState >= 2 && video.videoWidth && read(video,video.videoWidth,video.videoHeight,800)) return;
      frame = setTimeout(() => scanFrame(id),250);
    } catch {
      stop();
      scanInfo.textContent = 'Kamera tidak dapat membaca QR. Pilih gambar dari perangkat ini.';
    }
  }
  camera.onclick = async () => {
    stop();
    const id = attempt;
    camera.disabled = true;
    scanInfo.textContent = 'Izinkan kamera saat diminta.';
    try {
      await decoder();
      if (id !== attempt) return;
      const media = await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false});
      if (id !== attempt || !scanner.open) return media.getTracks().forEach(t => t.stop());
      stream = video.srcObject = media;
      video.hidden = false;
      camera.hidden = true;
      await video.play();
      if (id !== attempt) return;
      scanInfo.textContent = 'Posisikan seluruh QR di dalam bingkai.';
      scanFrame(id);
    } catch {
      if (id !== attempt) return;
      stop();
      scanInfo.textContent = 'Kamera belum tersedia. Periksa izin kamera dan koneksi HTTPS, atau pilih gambar QR.';
    }
  };
  el('qr-pick').onclick = () => { stop(); file.click(); };
  file.onchange = async () => {
    const photo = file.files[0];
    file.value = '';
    if (!photo) return;
    stop();
    const id = attempt;
    if (photo.size > 12*1024*1024) {
      scanInfo.textContent = 'Pilih gambar dengan ukuran maksimal 12 MB.';
      return;
    }
    scanInfo.textContent = 'Membaca QR di perangkat ini…';
    const src = URL.createObjectURL(photo);
    try {
      const pic = new Image();
      pic.src = src;
      await Promise.all([pic.decode(),decoder()]);
      if (id !== attempt || !scanner.open) return;
      scanInfo.textContent = '';
      if (!read(pic,pic.naturalWidth,pic.naturalHeight,1500) && !scanInfo.textContent)
        scanInfo.textContent = 'QR belum terbaca. Potong gambar agar seluruh QR terlihat lebih besar.';
    } catch {
      if (id === attempt) scanInfo.textContent = 'Gambar gagal dibaca. Pilih gambar QR lain atau gunakan kamera.';
    } finally {
      URL.revokeObjectURL(src);
      if (id === attempt) surface.width = surface.height = 0;
    }
  };
  el('scan-qr').onclick = () => { scanInfo.textContent = ''; scanner.showModal(); };
  el('qr-cancel').onclick = () => scanner.close();
  scanner.addEventListener('close',stop);
  document.addEventListener('visibilitychange', () => { if (document.hidden && stream) stop(); });
  window.addEventListener('pagehide', () => { stop(); erase(); ticket = ''; });
  return {mode, preview, signIn, show, revoke};
})();
