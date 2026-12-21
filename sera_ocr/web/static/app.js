const byId = (id) => document.getElementById(id);
const state = { result: null, comparison: null, page: 0, jobId: null, compareJobId: null };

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
  const models = await (await api('/api/v1/models')).json();
  byId('pipeline').replaceChildren(...models.map((model) => new Option(`${model.name} ${model.version}`, model.id)));
  byId('compare-pipeline').replaceChildren(new Option('No comparison', ''), ...models.map((model) => new Option(`${model.name} ${model.version}`, model.id)));
}

function preprocessing() {
  const value = {};
  if (byId('det-threshold').value) value.text_det_thresh = Number(byId('det-threshold').value);
  if (byId('rec-threshold').value) value.text_rec_score_thresh = Number(byId('rec-threshold').value);
  return value;
}

async function submit(event) {
  event.preventDefault();
  const data = new FormData();
  data.append('file', byId('document').files[0]);
  data.append('pipeline_id', byId('pipeline').value);
  data.append('device', byId('device').value);
  data.append('preprocessing', JSON.stringify(preprocessing()));
  byId('status').textContent = 'Uploading…';
  try {
    const job = await (await api('/api/v1/ocr/jobs', { method: 'POST', body: data })).json();
    state.jobId = job.id;
    await poll(job.id, false);
  } catch (error) { byId('status').textContent = error.message; }
}

async function poll(jobId, comparison) {
  const job = await (await api(`/api/v1/ocr/jobs/${jobId}`)).json();
  byId('status').textContent = `OCR status: ${job.status}`;
  if (job.status === 'QUEUED' || job.status === 'RUNNING') return setTimeout(() => poll(jobId, comparison), 1000);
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
  const annotationLink = byId('annotate-link');
  annotationLink.hidden = false;
  annotationLink.href = `/annotation-studio?result_id=${encodeURIComponent(page.id)}`;
  const image = byId('preview');
  // Protected previews are loaded as blobs below because browser image requests cannot add auth headers.
  api(`/api/v1/documents/${state.result.document_id}/pages/${page.page_number}/preview`).then((r) => r.blob()).then((blob) => { image.src = URL.createObjectURL(blob); });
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

byId('load-models').addEventListener('click', () => loadModels().catch((error) => { byId('status').textContent = error.message; }));
byId('ocr-form').addEventListener('submit', submit);
byId('previous-page').addEventListener('click', () => { state.page -= 1; render(); });
byId('next-page').addEventListener('click', () => { state.page += 1; render(); });
byId('json-download').addEventListener('click', () => download('json'));
byId('text-download').addEventListener('click', () => download('text'));
