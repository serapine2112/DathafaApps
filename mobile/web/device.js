'use strict';

window.DeviceSession = (() => {
  const el = id => document.getElementById(id);
  const form = el('device-form'), field = el('device-label'), status = el('device-feedback');
  let cached, active;

  function modelName(value) {
    const model = String(value || '').trim().replace(/\s+/g,' ');
    return /^[A-Za-z0-9 ._()+-]{2,48}$/.test(model) && !/^(?:unknown|generic|android)$/i.test(model)
      && !/\d{9,}/.test(model) ? model : '';
  }

  async function detect() {
    const ua = navigator.userAgent || '';
    const apk = !!window.DathafaAndroid;
    const platform = apk || /Android/i.test(ua) ? 'Android'
      : /iPhone|iPod/.test(ua) ? 'iPhone'
      : /iPad/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1) ? 'iPad'
      : /Windows/.test(ua) ? 'Windows' : /CrOS/.test(ua) ? 'ChromeOS'
      : /Macintosh|Mac OS X/.test(ua) ? 'macOS' : /Linux/.test(ua) ? 'Linux' : '';
    const browser = apk ? 'DathafaApps Android'
      : /;\s*wv\b/i.test(ua) ? 'Android WebView'
      : /SamsungBrowser\//.test(ua) ? 'Samsung Internet'
      : /Edg(?:e|A|iOS)?\//.test(ua) ? 'Edge'
      : /OPR\/|OPiOS\//.test(ua) ? 'Opera'
      : /Firefox\/|FxiOS\//.test(ua) ? 'Firefox'
      : /Chrome\/|CriOS\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : '';
    let model = '';
    if (platform === 'Android') {
      try {
        if (navigator.userAgentData?.getHighEntropyValues) {
          const hints = await Promise.race([
            navigator.userAgentData.getHighEntropyValues(['model']),
            new Promise(resolve => setTimeout(resolve,350))
          ]);
          model = modelName(hints?.model);
        }
      } catch {  }
      if (!model) model = modelName(ua.match(/;\s*([^;()]{2,48}?)\s+Build\//i)?.[1]);
    }
    return {platform,browser,model};
  }
  async function identify() {
    if (!cached) cached = detect().catch(() => ({platform:'',browser:'',model:''}));
    return {...await cached,label:''};
  }

  function feedback(text,error = false) {
    status.textContent = text;
    status.classList.toggle('error',error);
  }
  function stop() {
    if (active) clearInterval(active.timer);
    active = null;
    field.value = '';
    field.disabled = el('device-save').disabled = false;
    el('device-description').textContent = '';
    feedback('');
  }
  function remember(session,label) {
    session.label = label;
    try {
      if (label) localStorage.setItem(session.key,label);
      else localStorage.removeItem(session.key);
      return true;
    } catch { return false; }
  }
  function update(session, label) {
    return session.api('/api/me/device',{...session.info,user_id:session.id,label});
  }
  async function ping() {
    const session = active;
    if (!session?.info || session.saving || session.pending || document.hidden || navigator.onLine === false) return;
    session.pending = true;
    const label = session.restoreLabel ? session.label : undefined;
    try {
      const result = await update(session,label);
      if (active !== session || session.saving) return;
      session.restoreLabel = false;
      const saved = result.device?.label;
      if (typeof saved === 'string' && field.value === session.label && saved !== session.label) {
        remember(session,saved);
        field.value = saved;
      }
    } catch (error) {
      if (error.status === 400) session.restoreLabel = false;
      if (error.status === 409 && active === session) stop();
    } finally { session.pending = false; }
  }
  async function start(person, accountId, api) {
    stop();
    const session = active = {id:person.id,key:'dathafa.device.'+accountId,api,label:''};
    const {model,platform,browser} = await identify();
    if (active !== session) return;
    session.info = {model,platform,browser};
    el('device-description').textContent = [model,platform,browser].filter(Boolean).join(' · ') || 'Jenis perangkat belum diketahui';
    try { session.label = localStorage.getItem(session.key) || ''; } catch {}
    session.restoreLabel = !!session.label;
    field.value = session.label;
    ping();
    session.timer = setInterval(ping,60000);
  }

  form.onsubmit = async event => {
    event.preventDefault();
    const session = active;
    if (!session?.info || session.saving) return;
    const label = field.value.trim().replace(/\s+/g,' ');
    field.disabled = el('device-save').disabled = session.saving = true;
    feedback('Menyimpan…');
    try {
      const result = await update(session,label);
      if (session !== active) return;
      const saved = result.device?.label ?? label;
      session.restoreLabel = false;
      const stored = remember(session,saved);
      field.value = saved;
      feedback(!stored ? 'Nama perangkat disimpan untuk sesi ini saja.' : saved
        ? 'Nama perangkat disimpan.' : 'Keterangan otomatis digunakan kembali.');
    } catch (error) {
      if (session === active) feedback(error.message || 'Nama perangkat belum tersimpan.',true);
    } finally {
      if (session === active) field.disabled = el('device-save').disabled = session.saving = false;
    }
  };
  field.oninput = () => feedback('');
  window.addEventListener('storage',event => {
    if (active && event.key === active.key) {
      const value = event.newValue || '';
      if (field.value === active.label) field.value = value;
      active.label = value;
      active.restoreLabel = false;
    }
  });
  document.addEventListener('visibilitychange',ping);
  window.addEventListener('online',ping);
  window.addEventListener('pagehide',stop);
  return {identify,start,stop};
})();
