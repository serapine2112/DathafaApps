'use strict';
const $ = id => document.getElementById(id);
const {signs, papers} = JSON.parse($('catalog').textContent);
const form = $('case-form'), video = $('video'), canvas = $('canvas');
const labels = {yes: 'Ya', no: 'Tidak', '?': 'Tidak tahu'};
let revision = 0, stream = null, frame = null, report = null, processing = false;
let requestNumber = 0, noteRequest = 0;

function node(tag, text) {
  const el = document.createElement(tag);
  el.textContent = text;
  return el;
}
async function post(url, payload) {
  const options = payload instanceof FormData
    ? {body: payload} : {body: JSON.stringify(payload), headers:{'Content-Type':'application/json'}};
  const response = await fetch(url, {method:'POST', ...options});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw Error(data.error || 'Permintaan gagal. Coba lagi.');
  return data;
}
function showPage() {
  const library = location.hash === '#pustaka';
  $('library').hidden = !library;
  const monthly = location.hash === '#rekap';
  $('screen').hidden = library || monthly;
  $('flock').hidden = !monthly;
  $('flock-nav').toggleAttribute('aria-current', monthly);
  if (monthly) ledger.openPage();
  $('library-nav').toggleAttribute('aria-current', library);
  $('screen-nav').toggleAttribute('aria-current', !library && !monthly);
  if ((library || monthly) && stream) stopCamera();
  window.scrollTo(0, 0);
}
window.addEventListener('hashchange', showPage);
$('research-shortcut').addEventListener('click', event => {
  event.preventDefault();
  $('research-list').focus({preventScroll:true});
  $('research-list').scrollIntoView({block:'start'});
});
showPage();

function message(text, error = false) {
  $('status').textContent = text;
  $('status').classList.toggle('error', error);
}
function markBusy(value) {
  processing = value;
  $('submit').disabled = value || !!stream;
  if (!value) syncStatusLabel();
}
function resetVision() {
  $('vision-review').hidden = true;
  $('vision-crop').width = $('vision-crop').height = 1;
  $('vision-nav').hidden = true;
  for (const id of ['vision-label','vision-index','vision-size','vision-quality','vision-advice','vision-legend','detections'])
    $(id).replaceChildren();
}
function clearPhoto() {
  revision++;
  if (stream) stream.getTracks().forEach(track => track.stop());
  video.srcObject = null;
  stream = frame = null;
  video.hidden = true;
  $('live').querySelector('span').textContent = 'Kamera langsung';
  $('freeze').hidden = $('preview').hidden = true;
  $('drop').hidden = false;
  resetVision();
  canvas.width = canvas.height = 1;
  markBusy(false);
  message('Gunakan foto yang terang dan fokus pada satu ayam.');
  return revision;
}

function reviewPixels({data, width, height}, small, atEdge) {
  let sum = 0, edges = 0;
  const row = new Uint8Array(width);
  for (let y = 0, i = 0; y < height; y++) {
    let prev = 0;
    for (let x = 0; x < width; x++, i += 4) {
      const lum = Math.round(.299*data[i] + .587*data[i+1] + .114*data[i+2]);
      sum += lum;
      if ((x && Math.abs(lum-prev) >= 20) || (y && Math.abs(lum-row[x]) >= 20)) edges++;
      prev = row[x] = lum;
    }
  }
  const mean = sum / (width * height), advice = [];
  let light = 'Cahaya cukup', detail = 'Detail terlihat';
  if (mean < 50) {
    light = 'Gelap';
    advice.push('Coba tambah cahaya dari depan.');
  } else if (mean > 215) {
    light = 'Sangat terang';
    advice.push('Hindari sorotan langsung dan pantulan cahaya.');
  }
  if (small) {
    detail = 'Area kecil';
    advice.push('Ambil foto lebih dekat agar bagian ini tampak lebih besar.');
  } else if (edges / (width * height) < .02) {
    detail = 'Detail terbatas';
    advice.push('Stabilkan kamera dan ketuk bagian ini untuk mengatur fokus.');
  }
  if (atEdge) advice.push('Sisakan ruang di tepi foto agar bagian ini terlihat utuh.');
  return {quality:light + ' · ' + detail, advice:advice.join(' ')};
}

function reviewRegion(index) {
  const {image, items} = frame;
  const item = items[index], count = items.length;
  paintBoxes(image,items,index);
  const [l,t,r,b] = item?.xyxy || [0,0,1,1];
  const x = Math.floor(l * image.width), y = Math.floor(t * image.height);
  const w = Math.max(1, Math.ceil(r * image.width) - x);
  const h = Math.max(1, Math.ceil(b * image.height) - y);
  const crop = $('vision-crop'), scale = Math.min(1, 320 / Math.max(w,h));
  crop.width = Math.max(1,Math.round(w * scale));
  crop.height = Math.max(1,Math.round(h * scale));
  const ctx = crop.getContext('2d',{willReadFrequently:true});
  ctx.drawImage(image,x,y,w,h,0,0,crop.width,crop.height);
  const small = item && Math.min(w,h) * Math.min(1,640 / Math.max(image.width,image.height)) < 24;
  const atEdge = item && Math.min(l,t,1-r,1-b) <= .01;
  const check = reviewPixels(ctx.getImageData(0,0,crop.width,crop.height), small, atEdge);
  $('vision-title').textContent = item ? 'Area ' + (index+1) + ' · YOLO11n' : 'Kualitas foto';
  $('vision-nav').hidden = count <= 1 || !!stream;
  if (count > 1) {
    $('vision-index').textContent = (index+1) + ' / ' + count;
    $('vision-prev').onclick = () => reviewRegion((index+count-1) % count);
    $('vision-next').onclick = () => reviewRegion((index+1) % count);
  }
  $('vision-label').textContent = item ? item.label + ' · ' + Math.round(item.score*100) + '%' : 'Seluruh foto';
  $('vision-size').textContent = (item ? 'Cuplikan ' : 'Gambar ') + w + ' × ' + h + ' piksel';
  $('vision-quality').textContent = check.quality;
  $('vision-advice').textContent = check.advice;
  $('vision-legend').textContent = item ?
    'Skor menunjukkan kecocokan pola visual. Skor ini tidak menyatakan peluang penyakit.' :
    'Tidak ada pola target yang terdeteksi. Tetap isi pengamatan sesuai kondisi ayam.';
  crop.hidden = !item;
  crop.setAttribute('aria-label',item ? 'Cuplikan tanpa penanda untuk ' + item.label : 'Foto utuh');
  $('vision-review').hidden = false;
}

function paintBoxes(source, items, selected) {
  canvas.width = source.width;
  canvas.height = source.height;
  const ctx = canvas.getContext('2d');
  ctx.drawImage(source, 0, 0);
  const radius = Math.max(9, Math.round(Math.max(source.width,source.height)/39));
  ctx.font = 'bold ' + Math.floor(radius * 1.15) + 'px system-ui';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  const markers = [];
  for (const [index,{xyxy}] of items.entries()) {
    const [x,y,r,b] = xyxy.map((n,i) => n * (i%2 ? source.height : source.width));
    const color = index === selected ? '#ffdb63' : '#fff';
    ctx.strokeStyle = '#15372e';
    ctx.lineWidth = radius * (index === selected ? .38 : .24);
    ctx.strokeRect(x,y,r-x,b-y);
    ctx.strokeStyle = color;
    ctx.lineWidth = radius * (index === selected ? .26 : .13);
    ctx.strokeRect(x,y,r-x,b-y);
    const options = [[x,y],[r,y],[x,b],[r,b]].map(([u,v]) =>
      [Math.min(source.width-radius,Math.max(radius,u)),Math.min(source.height-radius,Math.max(radius,v))]);
    const pos = options.find(([u,v]) => markers.every(m => (m.x-u)**2 + (m.y-v)**2 > (2*radius)**2));
    if (pos || index === selected) {
      const [mx,my] = pos || options[0];
      markers.push({index,x:mx,y:my,color});
    }
  }
  for (const {x,y,index,color} of markers.sort((a,b) => Number(a.index===selected)-Number(b.index===selected))) {
    ctx.beginPath();
    ctx.arc(x,y,radius,0,Math.PI*2);
    ctx.lineWidth = radius * .11;
    ctx.strokeStyle = '#15372e';
    ctx.fillStyle = color;
    ctx.fill();
    ctx.stroke();
    ctx.fillStyle = '#15372e';
    ctx.fillText(String(index+1),x,y,radius*1.6);
  }
}
function areaSummary(items) {
  const groups = new Map();
  for (const [i, {label}] of items.entries()) {
    if (!groups.has(label)) groups.set(label, []);
    groups.get(label).push(i+1);
  }
  return Array.from(groups,([label,numbers]) => label + ' · area ' + numbers.join(', '));
}
function draw(items) {
  $('detections').replaceChildren(...areaSummary(items).map(text => node('span',text)));
  $('preview').hidden = false;
  $('drop').hidden = true;
  message(items.length ? (stream ? 'Gunakan bingkai ini untuk meninjau tiap area.' :
    'Cocokkan kotak kuning dengan cuplikan tanpa penanda.') :
    'Tidak ada tanda target yang terdeteksi. Ayam belum tentu sehat.');
}

async function analyze(source, width, height, rev, example = false) {
  const image = document.createElement('canvas');
  const scale = Math.min(1, 1280 / Math.max(width, height));
  image.width = Math.max(1, Math.round(width * scale));
  image.height = Math.max(1, Math.round(height * scale));
  image.getContext('2d').drawImage(source, 0, 0, image.width, image.height);
  const observed = new Date().toISOString();
  const blob = await new Promise(resolve => image.toBlob(resolve, 'image/jpeg', .9));
  if (!blob) throw Error('Gambar gagal dibaca.');
  if (rev !== revision) return;
  const body = new FormData();
  body.append('foto', blob, 'frame.jpg');
  const data = await post('/deteksi', body);
  if (rev !== revision) return;
  draw(data.items);
  frame = {image, observed, example, ...data};
  reviewRegion(0);
  video.hidden = true;
  if (stream) $('freeze').hidden = false;
  if (example) message('Foto contoh · Cocokkan kotak kuning dengan cuplikan tanpa penanda.');
}

async function photoSource(file, rev) {
  if (!file.arrayBuffer || file.size > 16 * 1024 * 1024) return file;
  for (const delay of [0, 60, 150, 300, 550]) {
    if (delay) await new Promise(resolve => setTimeout(resolve, delay));
    if (rev !== revision) return null;
    try {
      const bytes = await file.arrayBuffer();
      if (bytes.byteLength === file.size) return new Blob([bytes], {type:file.type});
    } catch (error) {
      if (!['NotFoundError','NotReadableError'].includes(error.name)) break;
    }
  }
  return file;
}

async function openImage(file, example = false) {
  if (!file && !example) return;
  const rev = clearPhoto();
  markBusy(true);
  message('Menganalisis foto dengan YOLO…');
  let url;
  try {
    const source = example ? null : await photoSource(file,rev);
    if (rev !== revision) return;
    url = example ? '/contoh/ayam.jpg' : URL.createObjectURL(source);
    const image = new Image();
    await new Promise((resolve,reject) => {
      image.onload = resolve;
      image.onerror = () => reject(Error('Foto tidak terbaca. Pilih ulang berkas yang tersimpan di perangkat dalam format JPEG, PNG, atau WebP.'));
      image.src = url;
    });
    if (rev === revision) await analyze(image, image.naturalWidth, image.naturalHeight, rev, example);
  } catch (err) {
    if (rev === revision) message(err.message, true);
  } finally {
    if (url && !example) URL.revokeObjectURL(url);
    if (rev === revision) markBusy(false);
  }
}
$('drop').onclick = () => $('file').click();
$('take').onclick = () => $('capture').click();
$('example').onclick = () => openImage(null, true);
$('clear').onclick = clearPhoto;
for (const id of ['file','capture']) {
  $(id).onchange = async event => {
    const input = event.target, chosen = input.files[0];
    await openImage(chosen);
    if (input.files[0] === chosen) input.value = '';
  };
}
$('drop').ondragover = e => { e.preventDefault(); $('drop').classList.add('drag'); };
$('drop').ondragleave = () => $('drop').classList.remove('drag');
$('drop').ondrop = e => {
  e.preventDefault();
  $('drop').classList.remove('drag');
  openImage(e.dataTransfer.files[0]);
};

function stopCamera() {
  if (!stream || !frame) return clearPhoto();
  revision++;
  stream.getTracks().forEach(track => track.stop());
  stream = video.srcObject = null;
  video.hidden = true;
  $('live').querySelector('span').textContent = 'Kamera langsung';
  $('freeze').hidden = true;
  reviewRegion(0);
  markBusy(false);
  message('Bingkai terakhir disimpan untuk skrining ini.');
}
$('freeze').onclick = stopCamera;
$('live').onclick = async () => {
  if (stream) return stopCamera();
  if (!navigator.mediaDevices?.getUserMedia) {
    message('Kamera langsung memerlukan HTTPS atau localhost. Gunakan Ambil foto.', true);
    return;
  }
  const rev = clearPhoto();
  markBusy(true);
  message('Menunggu izin kamera…');
  try {
    const camera = await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}}, audio:false});
    if (rev !== revision || $('screen').hidden) {
      camera.getTracks().forEach(track => track.stop());
      if (rev === revision) clearPhoto();
      return;
    }
    stream = video.srcObject = camera;
    video.hidden = false;
    $('drop').hidden = true;
    $('live').querySelector('span').textContent = 'Hentikan kamera';
    await video.play();
    while (rev === revision && camera.active) {
      try {
        await analyze(video, video.videoWidth, video.videoHeight, rev);
      } catch (err) {
        if (rev !== revision) return;
        message(err.message, true);
        frame = null;
        $('freeze').hidden = $('preview').hidden = true;
        resetVision();
        video.hidden = false;
      }
      await new Promise(resolve => setTimeout(resolve, 400));
    }
    if (rev === revision) stopCamera();
  } catch (err) {
    if (rev !== revision) return;
    clearPhoto();
    message(err.name === 'NotAllowedError' ? 'Izin kamera ditolak. Izinkan kamera atau pilih foto.' :
      'Kamera tidak tersedia. Coba lagi atau gunakan galeri.', true);
  }
};
window.addEventListener('pagehide', () => { if (stream) stopCamera(); });

function answers() {
  return Object.fromEntries(Object.keys(signs).map(key => [key, form.elements[key].value]));
}
function progress() {
  const total = Object.values(answers()).filter(value => value !== '?').length;
  $('progress').textContent = total + ' / ' + Object.keys(signs).length + ' terjawab';
  $('form-error').textContent = '';
  syncStatusLabel();
}
form.onchange = event => { if (event.target.type === 'radio') progress(); };
$('clear-answers').onclick = () => {
  for (const key in signs) form.elements[key].value = '?';
  progress();
};
$('note').oninput = () => {
  noteRequest++;
  $('counter').textContent = $('note').value.length + '/600';
  $('suggestions').replaceChildren();
};
$('suggest').onclick = async () => {
  const seq = ++noteRequest;
  const box = $('suggestions');
  box.replaceChildren();
  try {
    const {keys} = await post('/api/saran', {note: $('note').value.trim()});
    if (seq !== noteRequest) return;
    box.append(node('p', keys.length ? 'Periksa saran. Klik hanya tanda yang benar untuk memilih “Ya”.' :
      'Belum ada tanda yang dikenali. Pilih langsung di formulir.'));
    for (const key of keys) {
      const btn = node('button', '+ ' + signs[key]);
      btn.type = 'button';
      btn.className = 'outline';
      btn.onclick = () => {
        form.elements[key].value = 'yes';
        progress();
        btn.remove();
        if (!box.querySelector('button')) box.replaceChildren();
      };
      box.append(btn);
    }
  } catch (err) {
    if (seq === noteRequest) box.textContent = err.message;
  }
};

function localTime(value) {
  return new Date(value).toLocaleString('id-ID', {dateStyle:'medium', timeStyle:'short'});
}
function displayReport() {
  const {data, record, annotated} = report;
  $('editor').hidden = true;
  $('report').hidden = false;
  $('case-info').textContent = [data.case_id, localTime(record.waktu), record.contoh ? 'Foto contoh' : ''].filter(Boolean).join(' · ');
  $('decision-title').textContent = data.status;
  $('decision').className = 'card ' + data.urgency;
  $('conflicts').textContent = !data.conflicts.length ? '' :
    'Foto dan jawaban berbeda untuk ' + data.conflicts.map(k => signs[k]).join(', ') +
    '. Tanda ini dikeluarkan dari pencocokan. Periksa kembali pengamatan.';
  $('report-photo').hidden = !annotated;
  if (annotated) $('report-photo').src = annotated;
  const summary = $('summary');
  summary.replaceChildren();
  function line(title, text) {
    summary.append(node('dt', title), node('dd', text || '—'));
  }
  line('Nomor kandang', record.nomor_kandang);
  if (record.jumlah_ayam) line(report.saved ? 'Jumlah tercatat' : 'Jumlah pengamatan', ledger.describe({counts:record.jumlah_ayam}));
  $('save-report').hidden = record.contoh;
  $('saved-message').textContent = report.saved ? 'Tersimpan di rekap bulanan.' :
    report.saveError || 'Isi jumlah ayam sesuai pengamatan untuk menyimpannya ke rekap.';
  $('record-case').hidden = !!report.saved;
  $('view-month').hidden = !report.saved;
  line('Awal perubahan', record.sejak);
  if (frame?.items.length) line('Tanda pada foto · nomor kotak YOLO11n',areaSummary(frame.items).join('\n'));
  else line('Tanda pada foto',frame ? 'Tidak terdeteksi' : 'Tanpa foto');
  for (const [value, label] of Object.entries(labels)) {
    line('Pengamatan · ' + label, Object.keys(signs).filter(k => record.jawaban[k] === value).map(k => signs[k]).join(', '));
  }
  if (record.catatan) line('Catatan pengamat', record.catatan);
  const matches = $('matches');
  matches.replaceChildren();
  if (!data.results.length) matches.append(node('p','Belum ada tanda yang cukup spesifik untuk dicocokkan dengan empat artikel. Hasil ini tidak menjamin ayam sehat.'));
  data.results.forEach(({code, text}, index) => {
    const paper = papers[code];
    const article = document.createElement('article');
    const link = node('a', paper.citation + ' · ' + paper.journal + ' ↗');
    link.href = paper.url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    article.append(node('h3', String.fromCharCode(65+index) + '. ' + paper.name), node('p', text), link,
      node('small', paper.location));
    matches.append(article);
  });
  $('followup').textContent = data.question ? 'Perlu dicek lagi — apakah terlihat tanda “' + data.question + '”?' : '';
  $('method').textContent = data.llm ? 'Pemilihan ringkasan atau pertanyaan dibantu ' + data.llm + ' di laptop.' :
    'Pencocokan langsung dengan pustaka lokal tanpa LLM.';
  $('share-status').textContent = '';
  window.scrollTo(0,0);
}

const screenFields = [...document.querySelectorAll('.screen-amount')];
const hasCountInput = () => screenFields.some(field => field.value !== '');
form.onsubmit = async event => {
  event.preventDefault();
  if (processing || stream) return;
  const values = answers();
  const counts = ledger.readCounts('screen');
  const recording = hasCountInput();
  const observed = {counts, coop:$('coop').value.trim(), date:ledger.wib(), note:$('note').value.trim()};
  const problem = recording && (frame?.example ? 'Foto contoh tidak boleh dicatat. Kosongkan jumlah atau ganti foto.' :
    ledger.countError(counts) || (!observed.coop && 'Lengkapi nomor kandang untuk mencatat perubahan.'));
  if (problem) {
    $('form-error').textContent = problem;
    return;
  }
  $('form-error').textContent = '';
  if (recording && ((counts.dead && !counts.sick) || (!frame && Object.values(values).every(v => v === '?')))) {
    ledger.openRecord(observed, false, null, true);
    return;
  }
  if (!frame && $('note').value.trim() && Object.values(values).every(value => value === '?')) {
    $('suggest').click();
    $('form-error').textContent = 'Konfirmasikan tanda dari catatan atau isi pilihan pengamatan terlebih dahulu.';
    $('note').scrollIntoView({block: 'center'});
    return;
  }
  const seq = ++requestNumber;
  const record = {
    jumlah_ayam: recording ? counts : null, nomor_kandang: observed.coop, sejak: $('onset').value,
    catatan: $('note').value.trim(), jawaban: values,
    waktu: frame?.observed || new Date().toISOString(),
    contoh: frame?.example || false,
    foto: frame?.image.toDataURL('image/jpeg', .9) || null,
  };
  form.inert = true;
  $('submit').querySelector('span').textContent = 'Menelusuri jurnal…';
  $('form-error').textContent = '';
  try {
    const data = await post('/api/skrining', {answers:values, token:frame?.token ?? null});
    if (seq !== requestNumber) return;
    record.kode_kasus = data.case_id;
    report = {record, data, annotated:frame ? canvas.toDataURL('image/jpeg', .9) : null};
    if (recording) {
      observed.case_id = data.case_id;
      try {
        await ledger.save(observed);
        if (seq !== requestNumber) return;
        report.saved = observed;
      } catch (err) {
        if (seq !== requestNumber) return;
        report.saveError = 'Pencatatan gagal. ' + err.message;
      }
    }
    displayReport();
  } catch (err) {
    if (seq === requestNumber) $('form-error').textContent = err.message;
  } finally {
    if (seq === requestNumber) unlock();
  }
};
function unlock() {
  form.inert = false;
  syncStatusLabel();
}
function syncStatusLabel() {
  const counts = ledger.readCounts('screen');
  const recording = hasCountInput();
  const mortality = counts.dead && !counts.sick;
  const quick = recording && (mortality || (!frame && Object.values(answers()).every(v => v === '?')));
  const caption = $('submit').querySelector('span');
  const label = quick ? 'Periksa laporan' :
    recording ? 'Analisis dan catat' : 'Analisis kasus';
  if (caption.textContent !== label) caption.textContent = label;
  $('save-help').textContent = mortality ? 'Kematian tanpa kasus sakit baru dicatat langsung tanpa analisis foto.' :
    recording ? 'Tanpa foto atau jawaban, kamu bisa mencatat langsung. Gejala pada formulir berlaku untuk kelompok yang baru sakit.' :
    'Kosongkan jumlah untuk skrining saja. Isi jumlah untuk menyimpan laporan ke rekap bulanan.';
}
for (const input of screenFields) input.oninput = syncStatusLabel;
$('view-month').onclick = event => {
  event.preventDefault();
  ledger.showMonth(report.saved.date, report.saved.coop.toUpperCase());
};
$('record-case').onclick = () => {
  const {record} = report;
  ledger.openRecord({counts:record.jumlah_ayam, coop:record.nomor_kandang, case_id:record.kode_kasus,
    date:ledger.wib(), note:record.catatan}, false, entry => {
    report.saved = entry;
    record.jumlah_ayam = entry.counts;
    record.nomor_kandang = entry.coop;
    record.catatan = entry.note;
    $('note').value = entry.note;
    $('coop').value = entry.coop;
    displayReport();
  }, true);
};
$('edit').onclick = () => {
  if (report?.saved) { ledger.setCounts('screen'); syncStatusLabel(); }
  $('editor').hidden = false;
  $('report').hidden = true;
  window.scrollTo(0,0);
};
$('new-case').onclick = () => {
  if (form.inert) return;
  if (report || processing || stream || frame || $('coop').value || hasCountInput() || $('note').value ||
      $('onset').selectedIndex || Object.values(answers()).some(v => v !== '?')) {
    $('reset-dialog').showModal();
  } else location.hash = 'skrining';
};
$('reset-dialog').onclose = () => {
  if ($('reset-dialog').returnValue !== 'reset') return;
  requestNumber++;
  report = null;
  unlock();
  clearPhoto();
  form.reset();
  syncStatusLabel();
  $('note').oninput();
  progress();
  $('report-photo').removeAttribute('src');
  for (const id of ['summary','matches','case-info','conflicts','decision-title','followup','method']) $(id).replaceChildren();
  $('edit').click();
  location.hash = 'skrining';
};

function reportText() {
  const {data} = report;
  return [
    'DathafaApps · ' + $('case-info').textContent, data.status, $('conflicts').textContent,
    $('summary').innerText, 'Skrining awal. Diagnosis memerlukan pemeriksaan dokter hewan.',
    ...data.results.map(({code,text}) => [papers[code].name, text, papers[code].citation + ' · ' + papers[code].url].join('\n')),
    $('followup').textContent, $('method').textContent
  ].filter(Boolean).join('\n\n');
}
function download(blob, ext) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.download = report.data.case_id + ext;
  a.href = url;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
$('export').onclick = () => {
  const payload = {...report.record, tanda:signs, pilihan:labels, penilaian_dokter:null};
  download(new Blob([JSON.stringify(payload, null, 2)], {type:'application/json'}), '.json');
};
$('print').onclick = () => window.print();
$('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText(reportText());
    $('share-status').textContent = 'Teks laporan disalin.';
  } catch {
    download(new Blob([reportText()], {type:'text/plain;charset=utf-8'}), '.txt');
    $('share-status').textContent = 'Akses salin tidak tersedia. Teks laporan diunduh.';
  }
};
$('share').onclick = async () => {
  const payload = {title:'DathafaApps · ' + report.data.case_id, text:reportText()};
  if (!navigator.share) {
    $('share-status').textContent = 'Fitur berbagi perangkat tidak tersedia. Simpan PDF atau salin teks untuk dibagikan.';
    return;
  }
  if (report.annotated) {
    const blob = await (await fetch(report.annotated)).blob();
    const files = [new File([blob], report.data.case_id + '.jpg', {type:'image/jpeg'})];
    if (navigator.canShare?.({...payload, files})) payload.files = files;
    else if (!confirm('Perangkat hanya mendukung berbagi teks. Lanjutkan tanpa foto?')) return;
  }
  try { await navigator.share(payload); }
  catch (err) {
    if (err.name !== 'AbortError') $('share-status').textContent = 'Gagal membagikan. Coba cetak PDF atau salin teks.';
  }
};
