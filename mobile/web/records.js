'use strict';

window.farmDB = (() => {
  const STATUS = {healthy: 'Sehat', sick: 'Sakit', dead: 'Mati'};
  const MONTHS = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
    'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember'];
  const STORAGE_ERROR = 'Penyimpanan lokal tidak dapat diakses. Periksa izin dan ruang penyimpanan perangkat.';
  const ACCOUNT_ERROR = 'Masuk ke akun yang sesuai untuk membuka data pribadi.';
  const DUPLICATE_CASE = 'Kasus ini sudah disimpan. Lihat riwayat untuk mengoreksi.';
  const AFTER_DEATH = 'Ada catatan setelah kematian ayam ini. Cek kode ayam atau koreksi tanggal dan status di Riwayat.';
  const today = () => new Date(Date.now() + 7 * 3600000).toISOString().slice(0, 10);
  const order = (a, b) => a.date === b.date ? b.id - a.id : a.date < b.date ? 1 : -1;

  function transaction(mode, run) {
    return new Promise((resolve, reject) => {
      const {accountId, user} = window.Mobile || {};
      if (typeof accountId !== 'string' || !accountId || !user?.name || user.id == null) {
        reject(Error(ACCOUNT_ERROR));
        return;
      }
      const actor = {name:user.name, id:user.id};
      const active = () => window.Mobile?.accountId === accountId && window.Mobile?.user?.id === actor.id;
      let opening;
      try { opening = indexedDB.open('DathafaApps-kandang:' + accountId, 1); }
      catch { reject(Error(STORAGE_ERROR)); return; }
      opening.onupgradeneeded = () => {
        const records = opening.result.createObjectStore('records', {keyPath: 'id', autoIncrement: true});
        records.createIndex('bird', 'bird');
        records.createIndex('case', 'case_id', {unique: true});
      };
      opening.onerror = () => reject(Error(STORAGE_ERROR));
      opening.onsuccess = () => {
        const db = opening.result;
        if (!active()) { db.close(); reject(Error(ACCOUNT_ERROR)); return; }
        db.onversionchange = () => db.close();
        let tx, result, failure;
        try {
          tx = db.transaction('records', mode);
          tx.oncomplete = () => {
            db.close();
            if (active()) resolve(result);
            else reject(Error(ACCOUNT_ERROR));
          };
          tx.onabort = () => {
            db.close();
            const duplicate = tx.error && tx.error.name === 'ConstraintError';
            reject(failure || Error(duplicate ? DUPLICATE_CASE : STORAGE_ERROR));
          };
          function abort(error) {
            failure = error instanceof DOMException ? Error(STORAGE_ERROR) : error;
            tx.abort();
          }
          function read(operation, next) {
            operation.onsuccess = () => {
              try { next(operation.result); }
              catch (error) { abort(error); }
            };
          }
          run(tx.objectStore('records'), read, value => { result = value; }, actor);
        } catch (error) {
          if (tx) {
            failure = Error(STORAGE_ERROR);
            tx.abort();
          } else {
            db.close();
            reject(Error(STORAGE_ERROR));
          }
        }
      };
    });
  }

  function code(value, label, limit) {
    if (typeof value !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9_. /-]*$/.test(value.trim())) {
      throw Error(label + ' wajib diisi dengan huruf atau angka. Tanda - _ . / dan spasi juga boleh.');
    }
    const normalized = value.trim().replace(/ +/g, ' ').toUpperCase();
    if (normalized.length > limit) throw Error(label + ' maksimal ' + limit + ' karakter.');
    return normalized;
  }

  function checkDate(value) {
    if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) throw Error('Tanggal tidak valid.');
    const time = new Date(value + 'T00:00:00Z');
    if (!Number.isFinite(time.getTime()) || time.toISOString().slice(0, 10) !== value) throw Error('Tanggal tidak valid.');
    if (value < '1900-01-01' || value > today()) throw Error('Gunakan tanggal pengamatan hingga hari ini.');
    return value;
  }

  const fields = ['healthy', 'sick', 'dead', 'dead_sick', 'recovered'];
  function parseCounts(raw) {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw) || Object.keys(raw).some(k => !fields.includes(k)))
      throw Error('Periksa jenis dan jumlah ayam yang dilaporkan.');
    const values = {};
    for (const key of fields) {
      const n = key in raw ? raw[key] : 0;
      if (!Number.isInteger(n) || n < 0 || n > 1000000)
        throw Error('Isi jumlah dengan bilangan bulat dari 0 sampai 1.000.000 ekor.');
      values[key] = n;
    }
    if (values.dead_sick > values.dead)
      throw Error('Jumlah mati dari kelompok sakit tidak boleh melebihi seluruh kematian.');
    if (!Object.values(values).some(Boolean)) throw Error('Isi jumlah ayam minimal satu ekor.');
    return values;
  }

  function matches(current, previous) {
    return current && previous &&
      ['id','date','bird','coop','status','note','case_id','reporter','reporter_id','corrected_by','corrected_by_id']
        .every(key => (current[key] ?? '') === (previous[key] ?? '')) &&
      fields.every(key => current.counts?.[key] === previous.counts?.[key]);
  }

  function save(input, id) {
    if (id !== undefined && window.Mobile?.user?.role !== 'admin') {
      throw Error('Hanya admin yang dapat mengoreksi catatan.');
    }
    if (!input || typeof input !== 'object' || Array.isArray(input)) throw Error('Isi data pengamatan.');
    const {status, note = '', case_id = ''} = input;
    if (typeof note !== 'string' || Array.from(note).length > 600 || note.includes('\0')) {
      throw Error('Catatan maksimal 600 karakter.');
    }
    if (typeof case_id !== 'string' || (case_id && !/^DA-[A-F0-9]{8}$/.test(case_id))) {
      throw Error('Kode kasus tidak valid.');
    }
    const row = {date: checkDate(input.date), coop: code(input.coop, 'Nomor kandang', 24), note: note.trim()};
    if ('counts' in input) {
      if ('bird' in input || 'status' in input) throw Error('Gunakan satu laporan jumlah per kandang.');
      row.counts = parseCounts(input.counts);
    } else {
      if (!Object.keys(STATUS).includes(status)) throw Error('Isi jumlah ayam yang dilaporkan.');
      row.bird = code(input.bird, 'Kode ayam', 40);
      row.status = status;
    }
    return transaction('readwrite', (store, read, done, actor) => {
      function write(original) {
        const operation = id === undefined ? store.add(row) : store.put(row);
        read(operation, key => {
          read(store.getAll(), entries => {
            movements(entries, original);
            done({id: key});
          });
        });
      }
      if (id === undefined) {
        row.reporter = actor.name;
        row.reporter_id = actor.id;
        if (case_id) row.case_id = case_id;
        write();
      } else {
        read(store.get(id), original => {
          if (!original) throw Error('Catatan tidak ditemukan.');
          if (Boolean(original.counts) !== Boolean(row.counts)) throw Error('Jenis catatan tidak dapat diubah.');
          if (input.previous && !matches(original,input.previous))
            throw Error('Catatan sudah berubah. Buka kembali rekap terbaru.');
          row.id = id;
          row.reporter = original.reporter ?? null;
          row.reporter_id = original.reporter_id ?? null;
          row.corrected_by = actor.name;
          row.corrected_by_id = actor.id;
          if (original.case_id) row.case_id = original.case_id;
          write(original);
        });
      }
    });
  }

  async function population(input) {
    if (!input || typeof input !== 'object' || Array.isArray(input)) throw Error('Isi data populasi.');
    const coop = code(input.coop, 'Nomor kandang', 24);
    const date = checkDate(input.date);
    const count = input.count;
    if (!('prefix' in input)) {
      if (Object.keys(input).some(k => !['date','coop','count'].includes(k))) throw Error('Periksa data populasi.');
      const result = await save({coop,date,counts:{healthy:count},note:'Pendaftaran kelompok'});
      return {...result,count};
    }
    if (!Number.isInteger(count) || count < 1 || count > 10000) {
      throw Error('Jumlah ayam harus 1 sampai 10.000 ekor per pendaftaran.');
    }
    const prefix = code(input.prefix, 'Awalan kode', 30) + '-';
    const numbers = Array.from({length: count}, (_, i) => prefix + String(i + 1).padStart(4, '0'));
    return transaction('readwrite', (store, read, done, actor) => {
      read(store.index('bird').getAll(IDBKeyRange.bound(prefix, prefix + '\uffff')), entries => {
        const existing = new Set(entries.map(row => row.bird));
        if (existing.has(numbers[0])) throw Error('Awalan sudah digunakan. Pilih awalan baru untuk kelompok yang berbeda.');
        if (numbers.some(bird => existing.has(bird))) throw Error('Sebagian kode sudah terdaftar. Gunakan awalan lain.');
        for (const bird of numbers) store.add({date, bird, coop, status:'healthy', note:'Pendaftaran kelompok',
          reporter:actor.name, reporter_id:actor.id});
        read(store.getAll(), rows => {
          movements(rows);
          done({count, first: numbers[0], last: numbers[count - 1]});
        });
      });
    });
  }

  const counts = () => ({healthy: 0, sick: 0, dead: 0, total: 0, ever_sick: 0});

  function movements(rows, old, start, coop) {
    const groups = new Map(), latest = new Map(), known = new Set(), active = new Set();
    const legacySick = new Set(), localSick = new Set(), history = [];
    const former = old?.counts?.healthy || old?.status === 'healthy';
    rows.sort((a,b) => order(b,a));
    for (const row of rows) {
      const location = row.coop;
      if (!groups.has(location)) groups.set(location, {coop:location, ...counts()});
      const pool = groups.get(location), qty = row.counts;
      const thisMonth = start && row.date >= start;
      if (thisMonth) {
        active.add(location);
        if (!coop || coop === location) history.push(row);
      }
      if (!qty) {
        const prior = latest.get(row.bird);
        if (prior) {
          if (prior.status === 'dead') throw Error(AFTER_DEATH);
          const source = groups.get(prior.coop);
          if (--source[prior.status] < 0)
            throw Error('Catatan lama berbenturan dengan jumlah ayam di kandang ' + prior.coop + '.');
        }
        latest.set(row.bird,row);
        if (row.status === 'healthy') known.add(location);
        if (row.status !== 'dead' || thisMonth) pool[row.status]++;
        if (thisMonth && row.status === 'sick') {
          const pair = location + '\0' + row.bird;
          if (!localSick.has(pair)) { localSick.add(pair); pool.ever_sick++; }
          if (!coop || coop === location) legacySick.add(row.bird);
        }
        continue;
      }
      if (qty.healthy) known.add(location);
      const before = pool.healthy + qty.healthy;
      const draw = qty.sick + qty.dead - qty.dead_sick, out = qty.recovered + qty.dead_sick;
      const label = 'Kandang ' + location + ' pada ' + row.date;
      if (out > pool.sick)
        throw Error(label + ' hanya punya ' + pool.sick + ' ekor sakit sebelum laporan ini. Periksa jumlah sembuh dan mati dari kelompok sakit.');
      const removed = former && old.coop === location && order(row,old) < 0;
      if (draw > before && (known.has(location) || removed))
        throw Error(label + ' hanya punya ' + before + ' ekor sehat. Periksa jumlah sakit baru, kematian dan populasi masuk.');
      pool.healthy = Math.max(0,before - draw) + qty.recovered;
      pool.sick += qty.sick - out;
      if (thisMonth) {
        pool.dead += qty.dead;
        pool.ever_sick += qty.sick;
      }
    }
    if (!start) return;
    const totals = counts();
    for (const [key,pool] of groups) {
      pool.total = pool.healthy + pool.sick + pool.dead;
      if ((coop && key !== coop) || (!pool.total && !active.has(key))) groups.delete(key);
      else for (const field of Object.keys(totals)) totals[field] += pool[field];
    }
    if (!coop) totals.ever_sick -= localSick.size - legacySick.size;
    return {totals,groups,history:history.reverse()};
  }

  async function monthly(params) {
    const accountId = window.Mobile?.accountId;
    const current = today();
    const month = params.has('month') ? params.get('month') : current.slice(0, 7);
    if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(month) || month < '1900-01' || month > current.slice(0, 7)) {
      throw Error('Pilih bulan yang valid hingga bulan berjalan.');
    }
    const coop = params.get('coop') ? code(params.get('coop'), 'Nomor kandang', 24) : '';
    const rows = await transaction('readonly', (store, read, done) => read(store.getAll(), done));
    const locations = new Set(), latest = new Map(), history = [];
    const start = month + '-01', end = month === current.slice(0, 7) ? current : month + '-31';
    if (rows.some(r => r.counts && r.date <= end)) {
      const coops = [...new Set(rows.map(r => r.coop))].sort((a,b) => a.length-b.length || (a<b ? -1 : 1));
      const {totals,groups,history} = movements(rows.filter(r => r.date <= end),null,start,coop);
      return {accountId,month,today:current,coop,coops,totals,history,birds:history,grouped:true,
        by_coop:coops.filter(c => groups.has(c)).map(c => groups.get(c))};
    }
    for (const row of rows) {
      locations.add(row.coop);
      if (row.date > end) continue;
      if (!row.case_id) row.case_id = '';
      const previous = latest.get(row.bird);
      if (!previous || order(row, previous) < 0) latest.set(row.bird, row);
      if (row.date >= start && (!coop || row.coop === coop)) history.push(row);
    }
    const totals = counts(), groups = new Map(), birds = [];
    const sick = new Set(), local = new Set();
    function group(key) {
      if (!groups.has(key)) groups.set(key, {coop: key, ...counts()});
      return groups.get(key);
    }
    for (const row of latest.values()) {
      const carried = row.date < start;
      if ((carried && row.status === 'dead') || (coop && row.coop !== coop)) continue;
      birds.push({...row, carried});
      const summary = group(row.coop);
      summary[row.status]++;
      summary.total++;
      totals[row.status]++;
      totals.total++;
    }
    for (const row of history) {
      const summary = group(row.coop);
      if (row.status !== 'sick') continue;
      sick.add(row.bird);
      const pair = row.coop + '\0' + row.bird;
      if (!local.has(pair)) {
        local.add(pair);
        summary.ever_sick++;
      }
    }
    totals.ever_sick = sick.size;
    const coops = Array.from(locations).sort((a, b) => a.length - b.length || (a < b ? -1 : 1));
    return {accountId, month, today: current, coop, coops, totals, birds: birds.sort(order),
      by_coop: coops.filter(c => groups.has(c)).map(c => groups.get(c)), history: history.sort(order)};
  }

  async function request(path, method = 'GET', payload) {
    const url = new URL(path, location.href);
    const verb = method.toUpperCase();
    if (verb === 'GET' && url.pathname === '/api/monthly') return monthly(url.searchParams);
    if (verb === 'POST' && url.pathname === '/api/reports') {
      if (!payload?.case_id || payload.date !== today() ||
          Object.keys(payload).some(key => !['case_id','counts','bird','coop','date','status','note'].includes(key)))
        throw Error('Kirim laporan baru untuk hari ini melalui Skrining.');
      return save(payload);
    }
    if (window.Mobile?.user?.role !== 'admin') throw Error('Hanya admin yang dapat mengedit rekap.');
    if (verb === 'POST' && url.pathname === '/api/records') return save(payload);
    if (verb === 'POST' && url.pathname === '/api/population') return population(payload);
    const edit = url.pathname.match(/^\/api\/records\/(\d+)$/);
    if (verb === 'DELETE' && edit && Number.isSafeInteger(Number(edit[1]))) {
      const id = Number(edit[1]), previous = payload?.previous;
      return transaction('readwrite', (store, read, done) => {
        read(store.get(id), current => {
          if (!matches(current,previous))
            throw Error('Catatan sudah berubah. Buka kembali rekap terbaru.');
          read(store.delete(id), () => read(store.getAll(), rows => {
            movements(rows,current);
            done({ok:true,id});
          }));
        });
      });
    }
    if (verb === 'PUT' && edit && Number.isSafeInteger(Number(edit[1]))) return save(payload, Number(edit[1]));
    throw Error('Permintaan data kandang tidak dikenali.');
  }

  function exportXls(data) {
    if (data.accountId && data.accountId !== window.Mobile?.accountId) throw Error(ACCOUNT_ERROR);
    const xls = window.XLSX;
    if (!xls) throw Error('Pustaka Excel belum tersedia. Buka kembali aplikasi.');
    const book = xls.utils.book_new();
    const [year, month] = data.month.split('-');
    const coop = data.coop ? 'Kandang ' + data.coop : 'Semua kandang';
    const subtitle = MONTHS[Number(month) - 1] + ' ' + year + '    •    ' + coop +
      '    •    Diunduh ' + data.today.split('-').reverse().join('/');
    const literal = value => ({t: 's', v: String(value || '')});
    function excelDate(value) {
      const serial = Date.parse(value + 'T00:00:00Z') / 86400000 + (value < '1900-03-01' ? 25568 : 25569);
      return {t: 'n', v: serial, z: 'dd/mm/yyyy'};
    }
    const totalsRow = (name, row) => [literal(name), row.healthy, row.sick, row.dead, row.total, row.ever_sick];
    function pages(title, rows, headers, widths, hints, convert) {
      const perSheet = 65000;
      for (let offset = 0; offset < Math.max(1, rows.length); offset += perSheet) {
        const name = title + (offset ? ' ' + (offset / perSheet + 1) : '');
        const lines = [['DathafaApps   /   ' + name], [subtitle], ...hints.map(text => [text]), headers];
        const merged = [0, 1, ...hints.map((hint, i) => i + 2)];
        if (title === 'Ringkasan') lines.push(totalsRow('Total pilihan', data.totals));
        if (!rows.length) {
          merged.push(lines.length);
          lines.push(['Belum ada data untuk periode dan kandang yang dipilih.']);
        }
        for (let i = offset; i < Math.min(rows.length, offset + perSheet); i++) lines.push(convert(rows[i]));
        const sheet = xls.utils.aoa_to_sheet(lines);
        sheet['!cols'] = widths.map(wch => ({wch}));
        sheet['!merges'] = merged.map(r => ({s: {r, c: 0}, e: {r, c: headers.length - 1}}));
        xls.utils.book_append_sheet(book, sheet, name);
      }
    }
    const grouped = data.grouped || (!data.history.length && !data.birds.length);
    pages('Ringkasan', data.by_coop,
      ['Kandang', 'Sehat', 'Sakit', 'Mati', 'Jumlah ayam', grouped ? 'Sakit baru' : 'Pernah sakit'], [24, 13, 13, 13, 17, 19],
      ['Jumlah ayam meliputi sehat, sakit dan yang mati bulan ini. Tanpa populasi awal, hanya jumlah yang dilaporkan yang diketahui.',
        'Ayam hidup tetap dihitung sampai ada perubahan. Kematian bulan lalu tidak dihitung lagi.',
        grouped ? 'Sakit baru menghitung kejadian selama bulan pilihan, termasuk ayam yang kemudian sembuh atau mati.'
          : 'Pernah sakit mencakup setiap ayam yang tercatat sakit pada bulan ini, termasuk yang sembuh atau mati.'],
      row => totalsRow(row.coop, row));
    if (grouped) {
      pages('Status ayam', data.by_coop,
        ['Kandang','Sehat','Sakit','Hidup','Mati bulan ini'], [24,14,14,14,21],
        ['Jumlah hidup pada akhir periode adalah jumlah sehat ditambah sakit. Kematian dilaporkan terpisah.'],
        r => [literal(r.coop),r.healthy,r.sick,r.healthy+r.sick,r.dead]);
      pages('Riwayat', data.history,
        ['Tanggal catatan','Kandang','Sehat masuk','Sakit baru','Mati','Dari sakit','Sembuh','ID catatan',
          'Kode kasus','Catatan','Pelapor','Dikoreksi oleh'],
        [19,18,16,14,11,14,13,15,18,44,26,26],
        ['Dari sakit merupakan bagian dari jumlah mati. Catatan individu lama menunjukkan status saja dan tidak dijumlah ulang.'],
        r => [excelDate(r.date),literal(r.coop), ...fields.map(key => r.counts ? r.counts[key] : null),
          r.id,literal(r.case_id),literal(r.counts ? r.note : ['Status lama', STATUS[r.status],r.note].filter(Boolean).join(' · ')),
          literal(r.reporter || 'Data lama'),literal(r.corrected_by)]);
    } else for (const history of [false, true]) {
      pages(history ? 'Riwayat' : 'Status ayam', history ? data.history : data.birds,
        ['Tanggal catatan', 'Kode ayam', 'Kandang', 'Kondisi', history ? 'ID catatan' : 'Sumber status', 'Kode kasus',
          'Catatan', 'Pelapor', 'Dikoreksi oleh'],
        [19, 21, 18, 14, 22, 20, 52, 28, 28],
        [(history ? 'Semua pencatatan selama bulan pilihan. Satu ayam dapat muncul beberapa kali.'
          : 'Satu baris per ayam. Tanggal menunjukkan kapan status terakhir dicatat.') +
          ' Pelapor adalah pencatat awal. Kolom koreksi menunjukkan pengubah terakhir.'],
        row => [excelDate(row.date), literal(row.bird), literal(row.coop), STATUS[row.status],
          history ? row.id : row.carried ? 'Bulan sebelumnya' : 'Bulan pilihan', literal(row.case_id), literal(row.note),
          literal(row.reporter || 'Data lama'), literal(row.corrected_by)]);
    }
    const bytes = xls.write(book, {bookType: 'biff8', type: 'array'});
    return new Blob([bytes], {type: 'application/vnd.ms-excel'});
  }

  return {request, exportXls};
})();
