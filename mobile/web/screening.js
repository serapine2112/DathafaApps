'use strict';
window.screenRequest = async (url, body) => {
  const {signs, papers, mentions} = window.mobileKnowledge;
  if (url === '/deteksi') {
    const items = await detectPhoto(body.get('foto'));
    return {items, token:[...new Set(items.map(i => i.key))]};
  }
  if (url === '/api/saran') {
    const note = body.note.trim();
    if (note.length < 3 || note.length > 600) throw Error('Isi catatan antara 3 dan 600 karakter.');
    const keys = Object.keys(mentions).filter(key => {
      const pattern = new RegExp('\\b(?:' + mentions[key] + ')\\b', 'ig');
      for (const match of note.matchAll(pattern)) {
        if (!/\b(tidak|tanpa|belum|bukan|gak|nggak) (?:ada |terlihat )?$/i.test(note.slice(0, match.index))) return true;
      }
      return false;
    });
    return {keys};
  }
  if (url !== '/api/skrining') throw Error('Permintaan tidak dikenal.');
  const {answers, token} = body;
  if (!token && !Object.values(answers).some(a => a === 'yes' || a === 'no'))
    throw Error('Tambahkan foto atau jawab setidaknya satu pengamatan dengan Ya atau Tidak.');
  const visual = new Set(token || []), keys = Object.keys(signs);
  const conflicts = [...visual].filter(k => answers[k] === 'no').sort();
  const positive = keys.filter(k => answers[k] === 'yes' || (visual.has(k) && answers[k] !== 'no'));
  const results = [], related = new Set();
  function describe(matches) {
    const parts = [];
    for (const [intro, filter] of [
      ['Foto menunjukkan pola yang menyerupai', k => visual.has(k) && answers[k] !== 'yes'],
      ['Pengamat juga melihat tanda yang ditandai pada foto, yaitu', k => visual.has(k) && answers[k] === 'yes'],
      ['Pengamat mencatat', k => !visual.has(k)]
    ]) {
      const names = matches.filter(filter).map(k => signs[k].toLowerCase());
      if (!names.length) continue;
      const joined = names.length === 1 ? names[0] : names.slice(0,-1).join(', ') + ' dan ' + names[names.length-1];
      parts.push(intro + ' ' + joined + '.');
    }
    return parts.join(' ');
  }
  for (const [code, paper] of Object.entries(papers)) {
    if (!paper.anchors.some(k => positive.includes(k))) continue;
    const possible = new Set(paper.passages.flatMap(p => p[0]));
    possible.forEach(k => related.add(k));
    const matches = positive.filter(k => possible.has(k));
    const passage = paper.passages.find(([group]) => matches.every(k => group.includes(k)));
    if (!passage) throw Error('Kombinasi tanda belum tersedia dalam pustaka.');
    results.push({code, matches, text:[describe(matches), passage[1], paper.limit].join(' ')});
  }
  results.sort((a,b) => b.matches.length - a.matches.length);
  const next = keys.find(k => related.has(k) && !positive.includes(k) && (!answers[k] || answers[k] === '?'));
  const urgency = ['neck','paralysis','breath'].some(k => visual.has(k) || positive.includes(k)) ?
    'urgent' : (positive.length || conflicts.length ? 'review' : 'unknown');
  const status = {urgent:'Segera hubungi dokter hewan',review:'Konsultasikan dengan dokter hewan',
    unknown:'Belum dapat disimpulkan'}[urgency];
  const id = crypto.getRandomValues(new Uint8Array(4));
  return {case_id:'DA-' + Array.from(id, n => n.toString(16).padStart(2,'0')).join('').toUpperCase(),
    time:new Date().toISOString(), status, urgency, conflicts, positive:positive.sort(),
    results, question:signs[next] || null, llm:null};
};
