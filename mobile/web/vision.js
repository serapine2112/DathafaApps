(() => {
  'use strict';
  const SIDE = 640, AREA = SIDE * SIDE;
  const inWorker = typeof document === 'undefined';
  const script = inWorker ? self.location.href : document.currentScript?.src;
  const base = new URL('.', script || new URL('static/vision.js', document.baseURI));
  const runtimePath = new URL('ort/', base).href;
  let session;

  async function runModel(frame, detector, signs) {
    if (!session) {
      const ort = self.ort;
      if (!ort || !self.WebAssembly) throw Error('Runtime WebAssembly tidak tersedia.');
      ort.env.wasm.numThreads = 1;
      ort.env.wasm.proxy = false;
      ort.env.wasm.wasmPaths = runtimePath;
      session = await ort.InferenceSession.create(new URL('model.onnx', base).href, {
        executionProviders: ['wasm'], graphOptimizationLevel: 'all'
      });
    }
    const rgb = new Float32Array(3 * AREA);
    const rgba = frame.pixels;
    for (let i = 0, p = 0; i < AREA; i++, p += 4) {
      rgb[i] = rgba[p] / 255;
      rgb[i + AREA] = rgba[p + 1] / 255;
      rgb[i + AREA * 2] = rgba[p + 2] / 255;
    }
    const tensor = new self.ort.Tensor('float32', rgb, [1, 3, SIDE, SIDE]);
    let outputs;
    try {
      outputs = await session.run({[session.inputNames[0]]: tensor});
      return boxes(outputs[session.outputNames[0]], frame, detector, signs);
    } finally {
      tensor.dispose?.();
      if (outputs) for (const output of Object.values(outputs)) output.dispose?.();
    }
  }

  function overlap(a, b) {
    const width = Math.max(0, Math.min(a.x2, b.x2) - Math.max(a.x1, b.x1));
    const height = Math.max(0, Math.min(a.y2, b.y2) - Math.max(a.y1, b.y1));
    const intersection = width * height;
    return intersection / (a.area + b.area - intersection);
  }

  function boxes({data, dims}, frame, detector, signs) {
    const [batch, channels, count] = dims;
    if (batch !== 1 || count !== 8400 || channels < 5 ||
        !Object.keys(detector).length || Object.keys(detector).some(id => +id >= channels - 4)) {
      throw Error('Bentuk keluaran model tidak cocok dengan daftar tanda.');
    }
    const candidates = [];
    for (let i = 0; i < count; i++) {
      let score = 0.35, index = -1;
      for (let channel = 4; channel < channels; channel++) {
        const value = data[channel * count + i];
        if (value > score) { score = value; index = channel - 4; }
      }
      const key = detector[index];
      if (!key || !signs[key] || score > 1) continue;
      const x = data[i], y = data[i + count], w = data[i + 2 * count], h = data[i + 3 * count];
      if (!(w > 0 && h > 0) || !Number.isFinite(x + y + w + h)) continue;
      candidates.push({key, score, area:w*h, x1:x-w/2, y1:y-h/2, x2:x+w/2, y2:y+h/2});
    }
    candidates.sort((a,b) => b.score - a.score);
    const kept = [], items = [];
    const clamp = n => Math.max(0, Math.min(1, n));
    for (const candidate of candidates) {
      const {key, score, x1, y1, x2, y2} = candidate;
      if (kept.some(prev => prev.key === key && overlap(prev, candidate) > 0.7)) continue;
      const {left, top, width, height} = frame;
      const xyxy = [clamp((x1-left)/width), clamp((y1-top)/height),
                    clamp((x2-left)/width), clamp((y2-top)/height)];
      if (xyxy[2] <= xyxy[0] || xyxy[3] <= xyxy[1]) continue;
      kept.push(candidate);
      items.push({key, label:signs[key], score:Math.round(score*1000)/1000, xyxy});
      if (items.length >= 300) break;
    }
    return items;
  }

  if (inWorker) {
    self.onmessage = async ({data}) => {
      try {
        if (!self.ort) importScripts(runtimePath + 'ort.wasm.min.js');
        const items = await runModel(data.frame, data.detector, data.signs);
        self.postMessage({items});
      } catch (error) {
        self.postMessage({error:String(error)});
      }
    };
    return;
  }

  function checkQuality(ctx, width, height) {
    const rgba = ctx.getImageData(0, 0, width, height).data;
    const n = width * height, gray = new Uint8Array(n);
    let sum = 0, square = 0;
    for (let i = 0, p = 0; i < n; i++, p += 4) {
      const level = Math.round(.299*rgba[p] + .587*rgba[p+1] + .114*rgba[p+2]);
      gray[i] = level;
      sum += level;
      square += level * level;
    }
    const mean = sum / n;
    if (mean < 27) throw Error('Foto terlalu gelap. Tambah cahaya dari depan ayam lalu ambil ulang.');
    if (mean > 237) throw Error('Foto terlalu terang. Hindari sorotan langsung dan matikan lampu kilat.');
    const contrast = square / n - mean * mean;
    sum = square = 0;
    for (let y = 1; y < height-1; y++) {
      for (let x = 1; x < width-1; x++) {
        const i = y * width + x;
        const v = gray[i-1] + gray[i+1] + gray[i-width] + gray[i+width] - 4*gray[i];
        sum += v;
        square += v * v;
      }
    }
    const pixels = (width-2) * (height-2);
    if (contrast < 64) throw Error('Kontras foto terlalu rendah. Bersihkan lensa dan cari pencahayaan lebih merata.');
    if (square/pixels - (sum/pixels)**2 < 12)
      throw Error('Foto kurang tajam. Stabilkan kamera dan ketuk area yang ingin difokuskan sebelum memotret.');
  }

  async function prepare(blob) {
    if (!(blob instanceof Blob) || !blob.size) throw Error('Pilih foto ayam yang dapat dibaca.');
    const image = new Image();
    const url = URL.createObjectURL(blob);
    const canvas = document.createElement('canvas');
    try {
      await new Promise((resolve,reject) => {
        image.onload = resolve;
        image.onerror = () => reject(Error('Foto tidak terbaca. Coba JPEG atau PNG.'));
        image.src = url;
      });
      const w = image.naturalWidth, h = image.naturalHeight;
      if (Math.min(w,h) < 160) throw Error('Resolusi terlalu rendah. Ambil ulang foto dari jarak lebih dekat.');
      const qualityScale = Math.min(1, 512 / Math.max(w,h));
      canvas.width = Math.round(w * qualityScale);
      canvas.height = Math.round(h * qualityScale);
      const ctx = canvas.getContext('2d', {willReadFrequently:true});
      if (!ctx) throw Error('Memori untuk foto tidak cukup. Tutup tab lain dan coba lagi.');
      ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
      checkQuality(ctx, canvas.width, canvas.height);
      const scale = SIDE / Math.max(w,h);
      const width = Math.round(w*scale), height = Math.round(h*scale);
      const left = Math.floor((SIDE-width)/2), top = Math.floor((SIDE-height)/2);
      canvas.width = canvas.height = SIDE;
      ctx.fillStyle = 'rgb(114,114,114)';
      ctx.fillRect(0, 0, SIDE, SIDE);
      ctx.drawImage(image, left, top, width, height);
      return {width, height, left, top, pixels:ctx.getImageData(0,0,SIDE,SIDE).data};
    } finally {
      URL.revokeObjectURL(url);
      canvas.width = canvas.height = 1;
    }
  }

  let worker, allowWorker = Boolean(window.Worker && script);
  function runWorker(frame, detector, signs) {
    if (!worker) worker = new Worker(script);
    return new Promise((resolve,reject) => {
      const timer = setTimeout(() => reject(Error('Worker tidak merespons.')), 60000);
      worker.onmessage = ({data}) => {
        clearTimeout(timer);
        if (data.error) reject(Error(data.error));
        else resolve(data.items);
      };
      worker.onerror = event => {
        event.preventDefault();
        clearTimeout(timer);
        reject(Error(event.message || 'Worker tidak dapat dimuat.'));
      };
      worker.postMessage({frame, detector, signs});
    });
  }

  async function detect(blob) {
    const frame = await prepare(blob);
    const {detector, signs} = window.mobileKnowledge;
    if (allowWorker) {
      try { return await runWorker(frame, detector, signs); }
      catch {
        worker?.terminate();
        worker = null;
        allowWorker = false;
      }
    }
    try { return await runModel(frame, detector, signs); }
    catch (error) {
      console.error('Deteksi lokal tidak tersedia', error);
      throw Error('Model foto tidak dapat dimuat di perangkat ini. Coba buka ulang aplikasi atau isi pengamatan tanpa foto.');
    }
  }

  let queue = Promise.resolve();
  window.detectPhoto = blob => {
    const task = queue.then(() => detect(blob));
    queue = task.catch(() => {});
    return task;
  };
})();
