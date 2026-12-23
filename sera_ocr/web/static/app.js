const byId = (id) => document.getElementById(id);
const state = { result: null, comparison: null, page: 0, jobId: null, compareJobId: null, defaultDocument: null, previewUrl: null };

function setStatus(message, kind = 'ready') {
  const status = byId('status');
  status.lastChild.textContent = message;
  status.className = `status ${kind}`;
}

function headers() {
  return { Authorization: `Bearer ${byId('api-key').value}`, 'X-SERA-User-ID': byId('user-id').value };
}

async function api(url, options = {}) {
  const response = await fetch(url, { ...options, headers: { ...headers(), ...(options.headers || {}) } });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.error?.message || body.detail?.message || `Request failed (${response.status})`);
  }
  return response;
}

async function loadModels() {
  const selectedPipeline = byId('pipeline').value;
  const selectedComparison = byId('compare-pipeline').value;
  const models = await (await api('/api/v1/models')).json();
  byId('pipeline').replaceChildren(...(models.length ? models.map((model) => new Option(`${model.name} ${model.version}`, model.id)) : [new Option('No registered model available', '')]));
  byId('compare-pipeline').replaceChildren(new Option('No comparison', ''), ...models.map((model) => new Option(`${model.name} ${model.version}`, model.id)));
  if (models.some((model) => model.id === selectedPipeline)) byId('pipeline').value = selectedPipeline;
  if (models.some((model) => model.id === selectedComparison)) byId('compare-pipeline').value = selectedComparison;
}

async function prepareDefaultDocument() {
  if (state.defaultDocument) return state.defaultDocument;
  const response = await fetch('/sample-document', { cache: 'no-store' });
  if (!response.ok) throw new Error('Default document is unavailable');
  state.defaultDocument = new File([await response.blob()], 'document.jpg', { type: 'image/jpeg' });
  byId('document-title').textContent = 'document.jpg';
  byId('document-source').textContent = `${Math.max(1, Math.round(state.defaultDocument.size / 1024))} KB · bundled sample`;
  return state.defaultDocument;
}

async function initialize() {
  try {
    await prepareDefaultDocument();
    await loadModels();
    setStatus('Ready to run inference');
  } catch (error) {
    setStatus(error.message, 'error');
  }
}

function preprocessing() {
  // Fast default: keep enough detail for documents while avoiding expensive
  // detection on unnecessarily large source images.
  const value = {
    text_det_limit_side_len: 960,
    text_det_limit_type: 'max',
    return_word_box: false,
  };
  if (byId('det-threshold').value) value.text_det_thresh = Number(byId('det-threshold').value);
  if (byId('rec-threshold').value) value.text_rec_score_thresh = Number(byId('rec-threshold').value);
  return value;
}

async function submit(event) {
  event.preventDefault();
  const runButton = event.submitter || byId('ocr-form').querySelector('.run-button');
  runButton.disabled = true;
  setStatus('Preparing document...', 'busy');
  const data = new FormData();
  let documentFile = byId('document').files[0];
  if (!documentFile) {
    documentFile = state.defaultDocument || await prepareDefaultDocument();
  }
  data.append('file', documentFile);
  data.append('pipeline_id', byId('pipeline').value);
  data.append('device', byId('device').value);
  data.append('preprocessing', JSON.stringify(preprocessing()));
  setStatus('Uploading document...', 'busy');
  try {
    const job = await (await api('/api/v1/ocr/jobs', { method: 'POST', body: data })).json();
    state.jobId = job.id;
    await poll(job.id, false);
  } catch (error) { setStatus(error.message, 'error'); }
  finally { runButton.disabled = false; }
}

async function poll(jobId, comparison) {
  const job = await (await api(`/api/v1/ocr/jobs/${jobId}`)).json();
  setStatus(`OCR status: ${job.status}`, job.status === 'COMPLETED' ? 'ready' : 'busy');
  if (job.status === 'QUEUED' || job.status === 'RUNNING') return setTimeout(() => poll(jobId, comparison), 200);
  if (job.status !== 'COMPLETED') throw new Error(job.error_message || 'OCR failed');
  const result = await (await api(`/api/v1/ocr/jobs/${jobId}/results`)).json();
  if (comparison) {
    state.comparison = result;
  } else {
    state.result = result;
    const comparePipeline = byId('compare-pipeline').value;
    if (comparePipeline && comparePipeline !== result.pipeline_id) {
      const compareJob = await (await api(`/api/v1/documents/${result.document_id}/ocr-jobs`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pipeline_id: comparePipeline, device: byId('device').value, preprocessing: preprocessing() }) })).json();
      state.compareJobId = compareJob.id;
      await poll(compareJob.id, true);
    }
  }
  state.page = 0;
  byId('downloads').hidden = false;
  render();
}

function render() {
  const page = state.result.pages[state.page];
  byId('canvas-wrap').classList.remove('empty');
  byId('metrics').hidden = false;
  byId('transcript-panel').hidden = false;
  const annotationLink = byId('annotate-link');
  annotationLink.hidden = false;
  annotationLink.href = `/annotation-studio?result_id=${encodeURIComponent(page.id)}`;
  const image = byId('preview');
  // Protected previews are loaded as blobs below because browser image requests cannot add auth headers.
  api(`/api/v1/documents/${state.result.document_id}/pages/${page.page_number}/preview`).then((r) => r.blob()).then((blob) => {
    if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);
    state.previewUrl = URL.createObjectURL(blob);
    image.src = state.previewUrl;
  }).catch((error) => setStatus(`Preview failed: ${error.message}`, 'error'));
  byId('page-label').textContent = `Page ${page.page_number} of ${state.result.pages.length}`;
  byId('previous-page').disabled = state.page === 0;
  byId('next-page').disabled = state.page === state.result.pages.length - 1;
  byId('metrics').textContent = `${page.regions.length} regions · ${page.inference_ms.toFixed(1)} ms · mean confidence ${page.average_confidence == null ? 'n/a' : page.average_confidence.toFixed(4)}`;
  byId('regions').replaceChildren(...page.regions.map((region) => {
    const item = document.createElement('li');
    item.append(document.createTextNode(region.text), Object.assign(document.createElement('span'), { className: 'confidence', textContent: ` (${region.confidence.toFixed(4)})` }));
    return item;
  }));
  const comparison = state.comparison?.pages[state.page];
  byId('comparison').hidden = !comparison;
  if (comparison) {
    byId('comparison-metrics').textContent = `${comparison.regions.length} regions · ${comparison.inference_ms.toFixed(1)} ms · mean confidence ${comparison.average_confidence == null ? 'n/a' : comparison.average_confidence.toFixed(4)}`;
    byId('comparison-regions').replaceChildren(...comparison.regions.map((region) => Object.assign(document.createElement('li'), { textContent: `${region.text} (${region.confidence.toFixed(4)})` })));
  }
  const svg = byId('overlay');
  svg.setAttribute('viewBox', `0 0 ${page.width} ${page.height}`);
  svg.replaceChildren(...page.regions.map((region) => {
    const polygon = document.createElementNS('http://www.w3.org/2000/svg', 'polygon');
    polygon.setAttribute('points', region.polygon.map((point) => point.join(',')).join(' '));
    return polygon;
  }));
}

async function download(format) {
  const suffix = format === 'text' ? '.txt' : '';
  const response = await api(`/api/v1/ocr/jobs/${state.jobId}/results${suffix}`);
  const blob = await response.blob();
  const link = document.createElement('a');
  link.href = URL.createObjectURL(blob); link.download = `ocr-${state.jobId}.${format === 'text' ? 'txt' : 'json'}`; link.click();
  URL.revokeObjectURL(link.href);
}

byId('ocr-form').addEventListener('submit', submit);
byId('previous-page').addEventListener('click', () => { state.page -= 1; render(); });
byId('next-page').addEventListener('click', () => { state.page += 1; render(); });
byId('json-download').addEventListener('click', () => download('json'));
byId('text-download').addEventListener('click', () => download('text'));
byId('document').addEventListener('change', () => {
  const selected = byId('document').files[0];
  byId('document-title').textContent = selected?.name || 'document.jpg';
  byId('document-source').textContent = selected ? `${Math.max(1, Math.round(selected.size / 1024))} KB · selected file` : 'Bundled sample';
});
const dropZone = byId('drop-zone');
for (const eventName of ['dragenter', 'dragover']) dropZone.addEventListener(eventName, (event) => { event.preventDefault(); dropZone.classList.add('dragging'); });
for (const eventName of ['dragleave', 'drop']) dropZone.addEventListener(eventName, (event) => { event.preventDefault(); dropZone.classList.remove('dragging'); });
dropZone.addEventListener('drop', (event) => {
  const file = event.dataTransfer.files[0];
  if (!file) return;
  const transfer = new DataTransfer();
  transfer.items.add(file);
  byId('document').files = transfer.files;
  byId('document').dispatchEvent(new Event('change'));
});
document.addEventListener('keydown', (event) => { if (event.ctrlKey && event.key === 'Enter') byId('ocr-form').requestSubmit(); });
window.addEventListener('focus', () => loadModels().catch(() => {}));
setInterval(() => { if (!document.hidden) loadModels().catch(() => {}); }, 10000);
initialize();
