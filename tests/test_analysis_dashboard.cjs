/* No external DOM or browser dependency. This harness checks UI state, requests,
 * safe text rendering and SVG paths. It does not replace integrated visual QA. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

class Element {
  constructor(tag, document) {
    this.tagName = tag.toUpperCase(); this.document = document; this.nodeType = 1;
    this.children = []; this.parentNode = null; this.dataset = {}; this.attributes = {};
    this.listeners = {}; this._text = ''; this._value = ''; this.hidden = false;
    this.disabled = false; this.className = ''; this.min = '0'; this.max = '0';
  }
  set id(value) { this._id = String(value); this.document.elements.set(this._id, this); }
  get id() { return this._id || ''; }
  set value(value) { this._value = String(value); }
  get value() { return this._value; }
  get options() { return this.children.filter(child => child.tagName === 'OPTION'); }
  set textContent(value) { this._text = String(value); this.children.forEach(child => { child.parentNode = null; }); this.children = []; }
  get textContent() { return this._text + this.children.map(child => child.textContent).join(''); }
  set innerHTML(value) { throw new Error('Unsafe HTML insertion: ' + value); }
  append(...children) { for (const child of children) { child.remove(); child.parentNode = this; this.children.push(child); } }
  replaceChildren(...children) { this.textContent = ''; this.append(...children); }
  remove() { if (this.parentNode) this.parentNode.children = this.parentNode.children.filter(child => child !== this); this.parentNode = null; }
  setAttribute(key, value) { this.attributes[key] = String(value); if (key === 'id') this.id = value; }
  getAttribute(key) { return this.attributes[key] ?? null; }
  addEventListener(type, listener) { (this.listeners[type] ||= []).push(listener); }
  dispatch(type) { for (const listener of this.listeners[type] || []) listener({target: this}); }
  click() { this.dispatch('click'); }
}

function makeDocument(html) {
  const document = {elements: new Map(), hidden: false, listeners: {},
    createElement(tag) { return new Element(tag, this); },
    createElementNS(_ns, tag) { return this.createElement(tag); },
    getElementById(id) { return this.elements.get(id) || null; },
    addEventListener(type, listener) { (this.listeners[type] ||= []).push(listener); }
  };
  document.body = document.createElement('body');
  for (const match of html.matchAll(/<([a-z][a-z0-9-]*)\b([^>]*\bid="([^"]+)"[^>]*)>/gi)) {
    const element = document.createElement(match[1]); element.id = match[3];
    element.hidden = /\bhidden\b/.test(match[2]); element.disabled = /\bdisabled\b/.test(match[2]);
    for (const name of ['min', 'max', 'value', 'class']) {
      const attribute = match[2].match(new RegExp('\\b' + name + '="([^"]*)"'));
      if (attribute) element[name === 'class' ? 'className' : name] = attribute[1];
    }
    if (element.tagName === 'SELECT') { const option = document.createElement('option'); option.value = ''; element.append(option); }
    document.body.append(element);
  }
  return document;
}
function descendants(element, predicate) {
  const matches = [];
  for (const child of element.children) { if (predicate(child)) matches.push(child); matches.push(...descendants(child, predicate)); }
  return matches;
}

const html = fs.readFileSync(path.join(__dirname, '..', 'diagnostic_dashboard.html'), 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
new vm.Script(script);
const now = Math.floor(Date.now() / 1000);
const points = [-60, -50, -40, -30, -20, -10].map((offset, index) => ({
  id: index + 1, t: now + offset, received_at: now + offset + 2, break_before: index === 4,
  metrics: {rpm: index === 5 ? 0 : 800 + index * 100, obd_speed: index * 5,
    engine_load: 20 + index, stft_b1: index === 2 ? null : 0, ltft_b1: 4,
    coolant_temp: 87, intake_temp: 35, battery_voltage: 14.1, adapter_voltage: 14.2}
}));
const event = (id, offset, codes = ['P0304']) => ({id, session_id: 'a', acquired_at: now + offset,
  received_at: now + offset + 2, message: 'Aviso registrado pelo Torque', source: 'Torque',
  ecu_dtc_confirmed: false, reported_codes: codes});
const coverage = [{metric: 'maf_gs', label: 'Massa de ar MAF', unit: 'g/s', state: 'absent', sample_count: 0, valid_count: 0},
  {metric: 'map_kpa', label: 'Pressão MAP', unit: 'kPa', state: 'metadata_only', sample_count: 0, valid_count: 0}];
const intervals = [{kind: 'stft_zero', start: now - 60, end: now - 50, count: 11, duration_seconds: 10, other_signals_changed: true},
  {kind: 'rpm_zero', start: now - 10, end: now - 10, count: 1, duration_seconds: 0},
  {kind: 'gap', start: now - 30, end: now - 20, count: 1, duration_seconds: 10}];
const chart = {points, source_count: 60, point_count: points.length, downsampled: true, gap_threshold_seconds: 1.5};
const state = {requests: 42, metadataPackets: 1, lastReceived: now, sessionOverrides: {}, failAnalysis: false, delayed: null, generated: 0,
  windowsEnabled: false, failWindows: false, hiddenWindow: '', unavailableWindow: '', windowRevisions: {}, windowScopeOverride: {}, uptimeField: null,
  sessions: ['a', 'b', 'empty'], events: [event(1, -50), event(2, -30), event(3, -15, [])], calls: []};
// Small public API projections for UI behavior only; segmentation is tested by the backend.
const useWindowPoints = {
  older: points.slice(0, 3).map(point => ({...point, t: point.t - 1000, received_at: point.received_at - 1000})),
  newer: points.slice(3).map(point => ({...point, t: point.t - 800, received_at: point.received_at - 800})),
  collection: [{id: 7, t: now - 600, received_at: now - 599, metrics: {rpm: 0}}, {id: 8, t: now - 590, received_at: now - 589, metrics: {}}]
};
const useWindowEvents = {older: [{...event(101, -1060), message: 'Aviso da janela anterior'}, {...event(1, -1050), message: 'Outro aviso da janela anterior'}],
  newer: [{...event(2, -830), message: 'Aviso da janela seguinte'}], collection: []};
function useWindowItem(id) {
  const source = useWindowPoints[id], collection = id === 'collection', positive = source.filter(point => point.metrics.rpm > 0);
  return {id, kind: collection ? 'collection_only' : 'engine_use', start_at: source[0].t, last_acquired_at: source.at(-1).t,
    engine_started_at: positive[0]?.t ?? null, engine_stopped_at: null,
    status: collection ? 'collecting' : 'ended_uncertain', start_reason: id === 'older' ? 'collection_start' : 'gap_without_continuity',
    end_reason: collection ? null : 'gap_without_continuity', confidence: 'uncertain',
    sample_count: source.length, event_count: useWindowEvents[id].length, running_sample_count: positive.length,
    zero_sample_count: source.filter(point => point.metrics.rpm === 0).length,
    unknown_sample_count: source.filter(point => point.metrics.rpm == null).length, post_stop_sample_count: 0,
    duration_seconds: source.at(-1).t - source[0].t, engine_running_seconds: collection ? 0 : 10,
    moving_seconds: collection ? 0 : 10, stationary_running_seconds: 0, distance_km: null,
    distance_covered_seconds: 0, uncovered_seconds: source.at(-1).t - source[0].t,
    revision: state.windowRevisions[id] || id + '-v1', notes: ['Projeção de contrato usada somente neste teste de interface.']};
}
function windowsPayload(sessionId) {
  const items = state.windowsEnabled && sessionId !== 'empty' ? Object.keys(useWindowPoints).filter(id => id !== state.hiddenWindow).map(useWindowItem) : [];
  return {schema_version: 'car-collector-windows-v1', rule_version: 'windows-test-v1', session_id: sessionId,
    generated_at: now, revision: items.map(item => item.revision).join('|'), items,
    scope: {total_samples: 8, segmented_samples: 8, sample_limit: 100000, truncated: false,
      total_events: 3, segmented_events: 3, events_truncated: false, unassigned_samples: 0, unassigned_events: 0, ...state.windowScopeOverride},
    rules: {context_gap_seconds: 120}, notes: ['Os limites não confirmam posição da chave.']};
}
function windowAnalysisPayload(sessionId, windowId, eventId) {
  const source = useWindowPoints[windowId], item = useWindowItem(windowId), events = useWindowEvents[windowId].map(event => ({...event, session_id: sessionId}));
  const chosen = eventId ? events.find(event => String(event.id) === eventId) : events.at(-1);
  const selectedChart = {points: source, source_count: source.length, point_count: source.length, downsampled: false, gap_threshold_seconds: 15};
  const payload = analysisPayload(sessionId, null);
  Object.assign(payload, {window_id: windowId, selected_window: item, windows_scope: windowsPayload(sessionId).scope,
    recent_samples: source.map(point => ({...point, acquired_at: point.t, values: {kc: point.metrics.rpm}})),
    events, selected_event_id: chosen?.id ?? null,
    scope: {total_samples: source.length, analyzed_samples: source.length, sample_limit: 20000, truncated: false,
      total_events: events.length, returned_events: events.length, events_truncated: false}});
  payload.session = {counts: {total: source.length, timed: source.length, running: item.running_sample_count,
    rpm_zero: item.zero_sample_count, rpm_unknown: item.unknown_sample_count, excluded_clock: 0},
    time: {start: item.start_at, end: item.last_acquired_at}, quality: {untimed_count: 0, incoherent_count: 0},
    running_stats: {}, coverage, intervals: [], observations: [], chart: selectedChart};
  payload.selected_event = chosen ? {event: chosen, time: chosen.acquired_at, status: 'no_nearby_samples', nearest_sample: null,
    window: {requested_start: chosen.acquired_at - 150, requested_end: chosen.acquired_at + 120,
      observed_start: item.start_at, observed_end: item.last_acquired_at, sample_count: source.length, post_window_complete: false, truncated: false},
    before_stats: {}, after_stats: {}, comparison: [], coverage, intervals: [], observations: [], chart: selectedChart} : null;
  return payload;
}
function analysisPayload(sessionId, requestedId) {
  const empty = sessionId === 'empty';
  const events = empty ? [] : state.events.map(item => ({...item, session_id: sessionId}));
  const selected = requestedId ? events.find(item => String(item.id) === requestedId) : [...events].reverse().find(item => item.reported_codes.length) || events.at(-1);
  const selectedPoint = selected ? points.reduce((best, point) => Math.abs(point.t - selected.acquired_at) < Math.abs(best.t - selected.acquired_at) ? point : best, points[0]) : null;
  const nearest = selectedPoint && Math.abs(selectedPoint.t - selected.acquired_at) <= 5 ? {id: selectedPoint.id,
    acquired_at: selectedPoint.t, received_at: selectedPoint.received_at, delta_seconds: selectedPoint.t - selected.acquired_at,
    engine_state: selectedPoint.metrics.rpm > 0 ? 'rpm_positive' : 'rpm_zero', metrics: selectedPoint.metrics} : null;
  return {schema_version: 'car-collector-analysis-v1', rule_version: '2026-12-09.1', session_id: sessionId,
    generated_at: now + state.generated, scope: {total_samples: empty ? 0 : 25000, analyzed_samples: empty ? 0 : 20000,
      sample_limit: 20000, truncated: !empty, total_events: events.length, returned_events: events.length, events_truncated: false},
    session: {counts: {total: empty ? 0 : 20000, timed: empty ? 0 : 20000, running: empty ? 0 : 19999,
      rpm_zero: empty ? 0 : 1, rpm_unknown: 0, excluded_clock: 0},
      time: {start: empty ? null : now - 60, end: empty ? null : now - 10},
      quality: {untimed_count: 0, incoherent_count: 0},
      running_stats: empty ? {} : {rpm: {n: 19999, min: 800, median: 1000, max: 1200}},
      coverage, intervals: empty ? [] : intervals,
      observations: [{rule: 'fixture_safe_text', title: 'Limite do registro', text: '<img src=x onerror=alert(1)>', level: 'limitation'}],
      chart: empty ? {...chart, points: [], source_count: 0, point_count: 0, downsampled: false} : chart},
    events, selected_event_id: selected?.id ?? null,
    selected_event: selected ? {event: selected, time: selected.acquired_at, status: nearest ? 'analyzed' : 'no_nearby_samples',
      window: {requested_start: selected.acquired_at - 150, requested_end: selected.acquired_at + 120,
        observed_start: now - 60, observed_end: now - 10, sample_count: 60, post_window_complete: false, truncated: false},
      nearest_sample: nearest,
      comparison: [{metric: 'stft_b1', label: 'STFT banco 1', unit: '%', before_n: 2, before_median: 0,
        after_n: 10, after_median: 0, delta_median: 0}],
      intervals, coverage, observations: [{rule: 'fixture', title: 'Aviso e sinais', text: 'A proximidade não determina causa.', level: 'observation'}], chart} : null,
    notes: ['Eventos de upload não confirmam DTCs da ECU.']};
}
const field = {pid: 'kc', metric: 'rpm', name: 'Rotação do motor', unit: 'rpm', semantic_valid: true,
  values_available: true, sample_count: points.length, numeric_count: points.length, invalid_count: 0};
function pageRows(rows, after) {
  const items = rows.filter(row => row.id > after).slice(0, 2);
  const next = items.at(-1)?.id ?? after;
  return {items, has_more: rows.some(row => row.id > next), next_after: next, total_count: rows.length};
}
async function fakeFetch(input) {
  const url = new URL(String(input)); state.calls.push(url);
  const endpoint = url.pathname.split('/api/diagnostics/')[1];
  let payload;
  if (endpoint === 'status') payload = {request_count: state.requests, sample_count: points.length,
    event_count: state.events.length, metadata_count: state.metadataPackets, last_received_at: state.lastReceived, state: 'receiving'};
  else if (endpoint === 'sessions') payload = {items: state.sessions.map(id => ({session_id: id,
    sample_count: id === 'empty' ? 0 : points.length, event_count: id === 'empty' ? 0 : state.events.length,
    request_count: state.requests, first_received_at: now - 60, last_received_at: now, ...state.sessionOverrides[id]}))};
  else if (endpoint === 'fields') payload = {items: [field, ...(state.uptimeField ? [state.uptimeField] : [])]};
  else if (/\/windows$/.test(endpoint)) {
    if (state.failWindows) return {ok: false, status: 503};
    payload = windowsPayload(endpoint.split('/')[1]);
  }
  else if (/\/analysis$/.test(endpoint)) {
    if (state.failAnalysis) return {ok: false, status: 500};
    if (state.delayed) await state.delayed.promise;
    const windowId = url.searchParams.get('window_id'), eventId = url.searchParams.get('event_id');
    if (windowId) {
      if (!useWindowPoints[windowId] || windowId === state.hiddenWindow || windowId === state.unavailableWindow ||
          eventId && !useWindowEvents[windowId].some(event => String(event.id) === eventId)) return {ok: false, status: 404};
      payload = windowAnalysisPayload(endpoint.split('/')[1], windowId, eventId);
    } else payload = analysisPayload(endpoint.split('/')[1], eventId);
  } else if (/\/samples$/.test(endpoint)) {
    const items = points.map(point => ({...point, acquired_at: point.t, values: {kc: point.metrics.rpm}}));
    payload = url.searchParams.get('order') === 'asc' ? pageRows(items, Number(url.searchParams.get('after')) || 0) : {items};
  } else if (endpoint === 'events') payload = url.searchParams.get('order') === 'asc' ? pageRows(state.events, Number(url.searchParams.get('after')) || 0) : {items: state.events};
  else throw new Error('Unexpected endpoint: ' + endpoint);
  return {ok: true, status: 200, json: async () => structuredClone(payload)};
}
const document = makeDocument(html), blobs = [];
class TestURL extends URL {}
TestURL.createObjectURL = blob => { blobs.push(blob); return 'blob:test-' + blobs.length; };
TestURL.revokeObjectURL = () => {};
const context = vm.createContext({document, location: {origin: 'http://local.test', pathname: '/car/diagnostico'},
  fetch: fakeFetch, URL: TestURL, Blob, AbortController, console,
  setInterval() {}, clearTimeout,
  setTimeout(callback, ms) { const timer = setTimeout(callback, ms); timer.unref(); return timer; }});
const run = code => vm.runInContext(code, context);
const $ = id => document.getElementById(id);
const settle = async () => {
  for (let count = 0; count < 60; count++) { await new Promise(resolve => setImmediate(resolve));
    if (!run('busy') && !run('analysisState.busyKey') && !run('windowsState.busyKey')) return; }
  throw new Error('UI did not settle');
};
const pickWindow = async id => { $('usage-window').value = id; $('usage-window').dispatch('change'); await settle(); };
const analysisCalls = () => state.calls.filter(url => url.pathname.endsWith('/analysis')).length;
const plain = expression => JSON.parse(run('JSON.stringify(' + expression + ')'));
let passed = 0;
async function check(name, task) { await task(); passed++; console.log('PASS ' + name); }

(async () => {
  run(script); await settle();
  await check('automatic latest code and explicit non-ECU provenance', async () => {
    assert.equal(run('analysisState.payload.selected_event_id'), 2);
    assert.equal($('analysis-event').value, '');
    assert.equal($('analysis-event-view').getAttribute('aria-pressed'), 'true');
    assert.match($('analysis-event-description').textContent, /P0304.*Estado na ECU não confirmado/);
    assert.match($('analysis-snapshot-note').textContent, /não freeze-frame/);
  });
  await check('other-session and global traffic do not download unchanged historical analysis', async () => {
    $('session').value = 'a'; $('session').dispatch('change'); await settle();
    state.sessionOverrides.a = {sample_count: points.length, event_count: state.events.length,
      request_count: state.requests, last_received_at: now};
    const callsBefore = state.calls.filter(url => url.pathname.endsWith('/analysis')).length;
    state.requests++; state.metadataPackets++; state.lastReceived = now + 1;
    state.sessionOverrides.b = {sample_count: points.length + 1, event_count: state.events.length + 1,
      request_count: state.requests, last_received_at: now + 1};
    await run('refresh()'); await settle();
    assert.equal(run('activeId'), 'a');
    assert.equal(state.calls.filter(url => url.pathname.endsWith('/analysis')).length, callsBefore);
    assert.equal($('count-requests').textContent, String(state.requests));
    assert.equal($('count-metadata').textContent, String(state.metadataPackets));
    assert.equal(run('analysisState.payload.session_id'), 'a');
  });
  await check('selected-session metadata request updates analysis without a new sample or event', async () => {
    const callsBefore = state.calls.filter(url => url.pathname.endsWith('/analysis')).length;
    const samplesBefore = state.sessionOverrides.a.sample_count, eventsBefore = state.sessionOverrides.a.event_count;
    state.sessionOverrides.a.request_count++;
    await run('refresh()'); await settle();
    assert.equal(state.calls.filter(url => url.pathname.endsWith('/analysis')).length, callsBefore + 1);
    assert.equal(state.sessionOverrides.a.sample_count, samplesBefore);
    assert.equal(state.sessionOverrides.a.event_count, eventsBefore);
    assert.equal(state.calls.filter(url => url.pathname.endsWith('/analysis')).at(-1).pathname, '/car/api/diagnostics/sessions/a/analysis');
    state.requests = state.sessionOverrides.a.request_count;
    delete state.sessionOverrides.a; delete state.sessionOverrides.b;
  });
  await check('missing metric stays missing while real zero stays zero', async () => {
    const cards = $('analysis-snapshot').children;
    assert.match(cards.find(card => card.dataset.metric === 'maf_gs').textContent, /Não observado/);
    assert.match(cards.find(card => card.dataset.metric === 'stft_b1').textContent, /0 %/);
    assert.match($('analysis-coverage').textContent, /Somente metadados/);
    assert.match($('analysis-coverage').textContent, /Não recebido/);
    assert.match($('analysis-comparison').textContent, /menos de 5/);
  });
  await check('shared temporal axis, event lines and all interval kinds', async () => {
    const graphs = descendants($('analysis-charts'), element => element.tagName === 'SVG');
    assert.equal(graphs.length, 6);
    const positions = graphs.map(graph => descendants(graph, element => element.getAttribute('data-event-id') === '2')[0].getAttribute('x1'));
    assert.equal(new Set(positions).size, 1);
    for (const graph of graphs) for (const kind of ['stft_zero', 'rpm_zero', 'gap'])
      assert.equal(descendants(graph, element => element.getAttribute('data-interval-kind') === kind).length, 1);
  });
  await check('downsample distance does not invent gaps; missing values and break_before break paths', async () => {
    const paths = descendants($('analysis-charts'), element => element.tagName === 'PATH');
    const rpm = paths.find(element => element.getAttribute('data-metric') === 'rpm').getAttribute('d');
    const stft = paths.find(element => element.getAttribute('data-metric') === 'stft_b1').getAttribute('d');
    assert.equal((rpm.match(/M/g) || []).length, 2);
    assert.equal((stft.match(/M/g) || []).length, 3);
    assert.match(rpm, /L/);
  });
  await check('cursor updates every chart and preserves manual point on refresh', async () => {
    $('analysis-prev').click(); const chosen = $('analysis-cursor').value;
    const positions = descendants($('analysis-charts'), element => element.getAttribute('data-cursor') === 'true').map(element => element.getAttribute('x1'));
    assert.equal(new Set(positions).size, 1);
    assert.match($('analysis-cursor').getAttribute('aria-valuetext'), /Aquisição/);
    state.generated++; await run('requestAnalysis(activeId,null,true)'); await settle();
    assert.equal($('analysis-cursor').value, chosen);
  });
  await check('manual event survives later code and session switch', async () => {
    $('analysis-event').value = '1'; $('analysis-event').dispatch('change'); await settle();
    state.events.push(event(4, -12)); state.requests++;
    await run('refresh()'); await settle();
    assert.equal($('analysis-event').value, '1'); assert.equal(run('analysisState.payload.selected_event_id'), 1);
    assert.equal(state.calls.filter(url => url.pathname.endsWith('/analysis')).at(-1).searchParams.get('event_id'), '1');
    $('session').value = 'b'; $('session').dispatch('change'); await settle();
    assert.equal(run('analysisState.payload.session_id'), 'b'); assert.equal($('analysis-event').value, '');
    $('session').value = 'a'; $('session').dispatch('change'); await settle();
    assert.equal($('analysis-event').value, '1'); assert.equal(run('analysisState.payload.selected_event_id'), 1);
  });
  await check('session statistics use source counts and safe text', async () => {
    $('analysis-session-view').click();
    assert.match($('analysis-scope').textContent, /Sessão recortada/);
    assert.match($('analysis-stats').textContent, /19\.999/);
    assert.match($('analysis-chart-note').textContent, /estatísticas usam o conjunto original/);
    assert.match($('analysis-observations').textContent, /<img src=x onerror=alert\(1\)>/);
    assert.equal(descendants($('analysis-observations'), element => element.tagName === 'IMG').length, 0);
  });
  await check('analysis failure preserves old selection and ordinary polling succeeds', async () => {
    state.failAnalysis = true; state.requests++;
    await run('refresh()'); await settle();
    assert.match($('analysis-error').textContent, /HTTP 500/);
    assert.equal($('error').textContent, ''); assert.equal($('count-requests').textContent, String(state.requests));
    assert.equal($('analysis-content').hidden, false); assert.match($('analysis-status').textContent, /anterior.*preservada/);
    state.failAnalysis = false; await run('requestAnalysis(activeId,null,true)'); await settle();
  });
  await check('changing a selection hides stale results until it resolves', async () => {
    let release; state.delayed = {promise: new Promise(resolve => { release = resolve; })};
    $('analysis-event').value = '2'; $('analysis-event').dispatch('change');
    assert.equal($('analysis-content').hidden, true); assert.equal($('analysis-export').disabled, true);
    $('analysis-session-view').click(); assert.equal($('analysis-content').hidden, true);
    state.delayed = null; release(); await settle();
    assert.equal(run('analysisState.payload.selected_event_id'), 2);
  });
  await check('analysis export keeps server rules and full statistics', async () => {
    $('analysis-export').click(); const exported = JSON.parse(await blobs.at(-1).text());
    assert.equal(exported.format, 'car-collector-analysis-export-v1');
    assert.equal(exported.analysis.rule_version, '2026-12-09.1');
    assert.equal(exported.analysis.session.running_stats.rpm.n, 19999);
    assert.equal(exported.analysis.session.chart.points.length, 6);
  });
  await check('existing complete session export retains pagination', async () => {
    await run('exportSession()'); const exported = JSON.parse(await blobs.at(-1).text());
    assert.equal(exported.format, 'car-collector-diagnostic-export-v1');
    assert.equal(exported.samples.length, points.length); assert.equal(exported.events.length, state.events.length);
    assert(state.calls.some(url => url.pathname.endsWith('/samples') && url.searchParams.get('after') === '4'));
  });
  await check('empty session and no notice do not imply no ECU faults', async () => {
    $('session').value = 'empty'; $('session').dispatch('change'); await settle();
    assert.match($('analysis-scope').textContent, /Nenhuma amostra/); assert.equal($('analysis-cursor').disabled, true);
    $('analysis-event-view').click(); assert.match($('analysis-event-description').textContent, /Isso não informa se a ECU está sem falhas/);
    assert.equal($('analysis-summary').children.length, 0);
  });
  await check('window list preserves complete-session default and provisional collection labels', async () => {
    state.windowsEnabled = true; $('session').value = 'a'; $('session').dispatch('change'); await settle();
    assert.equal($('usage-window').value, ''); assert.equal(run('selectedWindowId()'), '');
    assert.equal(run('windowsState.payload.items.length'), 3);
    assert.match($('windows-list').textContent, /Coleta sem funcionamento observado/);
    assert.match($('windows-list').textContent, /Última aquisição/);
    assert.match($('windows-uptime').textContent, /não recebido nesta sessão/);
    assert.equal(run('analysisState.payload.window_id'), undefined);
    assert.equal($('windows-error').textContent, '');
  });
  await check('selected window scopes both chart sets and events without session samples/events requests', async () => {
    const from = state.calls.length; await pickWindow('older');
    const calls = state.calls.slice(from);
    assert(!calls.some(url => url.pathname.endsWith('/samples') || url.pathname.endsWith('/events')));
    assert(calls.some(url => url.pathname.endsWith('/analysis') && url.searchParams.get('window_id') === 'older'));
    assert.deepEqual(plain('windowSamples.map(sample=>sample.id)'), [1, 2, 3]);
    assert.deepEqual(plain('windowEvents.map(event=>event.id)'), [101, 1]);
    assert.deepEqual(plain('analysisState.points.map(point=>point.id)'), [1, 2, 3]);
    assert.deepEqual(plain('analysisState.extent'), [useWindowPoints.older[0].t, useWindowPoints.older.at(-1).t]);
    assert.match($('analysis-scope').textContent, /Janela selecionada/);
    assert.match($('fields-scope').textContent, /sessão inteira.*janela de uso selecionada/);
    assert.match($('chart-note').textContent, /janela de uso selecionada/);
  });
  await check('historical window cache ignores other window traffic and notices its own metadata revision', async () => {
    const before = analysisCalls(); state.requests++; state.windowRevisions.newer = 'newer-v2';
    await run('refresh()'); await settle(); assert.equal(analysisCalls(), before);
    assert.equal($('usage-window').value, 'older');
    state.windowRevisions.older = 'older-metadata-v2';
    await run('refresh()'); await settle(); assert.equal(analysisCalls(), before + 1);
  });
  await check('cached window updates index truncation and export context without redownloading analysis', async () => {
    const before = analysisCalls(), chartBefore = $('analysis-charts').children[0], listBefore = $('windows-list').children[0];
    state.windowScopeOverride = {truncated: true, total_samples: 100008, unassigned_samples: 4, unassigned_events: 2};
    await run('refresh()'); await settle();
    assert.equal(analysisCalls(), before); assert.equal($('analysis-charts').children[0], chartBefore); assert.equal($('windows-list').children[0], listBefore);
    assert.equal(run('analysisState.payload.windows_scope.truncated'), true);
    assert.match($('analysis-scope').textContent, /índice de janelas foi recortado/);
    assert.match($('windows-scope').textContent, /Sem janela atribuída: 4 amostras e 2 avisos/);
    $('analysis-export').click(); const exported = JSON.parse(await blobs.at(-1).text());
    assert.equal(exported.analysis.window_id, 'older'); assert.equal(exported.window_selection.id, 'older');
    assert.equal(exported.window_selection.rule_version, 'windows-test-v1');
    assert.equal(exported.window_selection.scope.truncated, true); assert.equal(exported.analysis.windows_scope.truncated, true);
    assert.deepEqual(exported.analysis.recent_samples.map(sample => sample.id), [1, 2, 3]);
    state.windowScopeOverride = {};
  });
  await check('manual event belongs to its window and is restored across windows and sessions', async () => {
    $('analysis-event').value = '101'; $('analysis-event').dispatch('change'); await settle();
    assert.equal(run('analysisState.payload.selected_event_id'), 101);
    await pickWindow('newer'); assert.equal($('analysis-event').value, ''); assert.equal(run('analysisState.payload.selected_event_id'), 2);
    assert(!$('analysis-event').options.some(option => option.value === '101'));
    await pickWindow('older'); assert.equal($('analysis-event').value, '101'); assert.equal(run('analysisState.payload.selected_event_id'), 101);
    $('session').value = 'b'; $('session').dispatch('change'); await settle(); assert.equal($('usage-window').value, '');
    $('session').value = 'a'; $('session').dispatch('change'); await settle();
    assert.equal($('usage-window').value, 'older'); assert.equal($('analysis-event').value, '101');
  });
  await check('collection-only window keeps unknown RPM and distance distinct from zero', async () => {
    await pickWindow('collection');
    assert.match($('windows-selected-detail').textContent, /Coleta sem funcionamento observado/);
    assert.match($('windows-selected-detail').textContent, /Primeiro RPM positivo: Não observado/);
    assert.match($('windows-selected-detail').textContent, /Distância: Não disponível/);
    assert.equal(run('analysisState.payload.session.counts.running'), 0);
    assert.equal(run('analysisState.payload.session.counts.rpm_zero'), 1);
    assert.equal(run('analysisState.payload.session.counts.rpm_unknown'), 1);
    assert.deepEqual(plain('windowSamples.map(sample=>sample.id)'), [7, 8]);
    assert.equal(run('analysisState.payload.selected_event'), null);
    $('analysis-cursor').value = '0'; $('analysis-cursor').dispatch('input');
    assert.match($('analysis-charts').children[0].textContent, /Rotação: 0 rpm/);
    $('analysis-cursor').value = '1'; $('analysis-cursor').dispatch('input');
    assert.match($('analysis-charts').children[0].textContent, /Rotação: Não observado/);
  });
  await check('new OBD signals add synchronized charts only when values exist', async () => {
    run(`renderAnalysisCharts({chart:{points:[{id:1,t:nowForTest(),metrics:{rpm:800,maf_gs:2.5,throttle_absolute:12,throttle_absolute_b:13,distance_mil_on_km:0,distance_since_dtc_clear_km:11}}]}},{events:[]})`.replace('nowForTest()', '1796870000'));
    const paths = descendants($('analysis-charts'), element => element.tagName === 'PATH');
    for (const metric of ['maf_gs','throttle_absolute_b','distance_mil_on_km','distance_since_dtc_clear_km'])
      assert.ok(paths.some(p=>p.getAttribute('data-metric')===metric && p.getAttribute('d').includes('M')), metric);
    assert.match($('analysis-charts').textContent, /não indicam MIL atual/);
  });
  await check('uptime coverage distinguishes absent, metadata-only and received values', async () => {
    state.uptimeField = {pid: 'k1f', metric: 'engine_runtime_seconds', unit: 's', sample_count: 0, numeric_count: 0,
      metadata_present: true, values_available: true, semantic_valid: true};
    await run('refresh()'); await settle(); assert.match($('windows-uptime').textContent, /somente metadados/);
    state.uptimeField.sample_count = 1; state.uptimeField.numeric_count = 1;
    await run('refresh()'); await settle(); assert.match($('windows-uptime').textContent, /valores enviados nesta sessão/);
    state.uptimeField = null;
  });
  await check('window-index errors preserve scoped data and do not block complete-session mode', async () => {
    state.failWindows = true; state.requests++; await run('refresh()'); await settle();
    assert.match($('windows-error').textContent, /HTTP 503/); assert.equal($('error').textContent, '');
    assert.deepEqual(plain('windowSamples.map(sample=>sample.id)'), [7, 8]);
    $('windows-whole-session').click(); await settle();
    assert.equal(run('selectedWindowId()'), ''); assert.equal(run('analysisState.payload.window_id'), undefined);
    assert.equal(run('windowSamples.length'), points.length);
    state.failWindows = false; await run('refresh()'); await settle();
  });
  await check('reconstructed window stays selected as unavailable and never falls back silently', async () => {
    await pickWindow('older'); state.hiddenWindow = 'older'; await run('refresh()'); await settle();
    assert.equal($('usage-window').value, 'older'); assert.equal(run('selectedWindowId()'), 'older');
    assert.match($('windows-error').textContent, /indisponível no índice atual/);
    assert.equal(run('windowSamples.length'), 0); assert.equal(run('windowEvents.length'), 0);
    assert.equal($('analysis-content').hidden, true); assert.equal($('analysis-export').disabled, true);
    state.hiddenWindow = ''; await run('refresh()'); await settle();
    assert.equal(run('analysisState.payload.window_id'), 'older');
  });
  await check('analysis 404 keeps window selection unavailable instead of mixing another scope', async () => {
    state.unavailableWindow = 'older'; await run('requestAnalysis(activeId,null,true)'); await settle();
    assert.equal($('usage-window').value, 'older'); assert.match($('analysis-error').textContent, /janela ou o aviso selecionado não está disponível/);
    assert.equal(run('windowSamples.length'), 0); assert.equal($('analysis-export').disabled, true);
    state.unavailableWindow = ''; await run('requestAnalysis(activeId,null,true)'); await settle();
  });
  await check('late analysis response from previous window cannot overwrite the selected one', async () => {
    let release; state.delayed = {promise: new Promise(resolve => { release = resolve; })};
    const pending = run('requestAnalysis(activeId,null,true)'); state.delayed = null;
    await pickWindow('newer'); assert.equal(run('analysisState.payload.window_id'), 'newer');
    release(); await pending; await settle();
    assert.equal(run('analysisState.payload.window_id'), 'newer');
    assert.deepEqual(plain('windowSamples.map(sample=>sample.id)'), [4, 5, 6]);
    $('windows-whole-session').click(); await settle();
    assert.equal(run('analysisState.payload.window_id'), undefined);
    assert.equal(run('windowSamples.length'), points.length);
  });
  await check('fault, pending and operational notices stay distinct in list and correlation', async () => {
    const cases = [
      ['torque_reported_dtc', 'Código de avaria informado pelo Torque', ['P0354']],
      ['torque_reported_pending_dtc', 'Código pendente informado pelo Torque', ['P0304']],
      ['torque_reported_trip', 'Marcador de viagem do Torque', []],
      ['torque_reported_operating_temperature', 'Temperatura operacional informada pelo Torque', []],
      ['torque_reported_event', 'Aviso ainda não classificado', []]
    ];
    const notices = cases.map(([kind, _label, codes], i) => ({...event(200+i, -10, codes), kind}));
    run('renderEvents('+JSON.stringify({items:notices})+')');
    for (const [kind, label, codes] of cases) {
      assert.match($('events').textContent, new RegExp(label));
      const notice = notices.find(item => item.kind === kind);
      run("analysisState.view='event'; renderAnalysisEvent("+JSON.stringify({event:notice,time:now-10})+")");
      assert.match($('analysis-event-description').textContent, new RegExp(label));
      if(codes.length) assert.match($('analysis-event-description').textContent, /Estado na ECU não confirmado/);
    }
    assert.match($('events').textContent, /P0354/);
    assert.doesNotMatch($('events').textContent, /falha ativa|bobina defeituosa|ECU sem falhas/);
    await run('refresh()'); await settle();
  });
  await check('unit ambiguity and interpretation notes are visible without a guessed reading', async () => {
    const fields = {items:[
      {pid:'kff126e',name:'Custo por distância da viagem',sample_count:12,numeric_count:10,
       values_available:false,semantic_valid:false,unit_status:'unit_ambiguous',default_unit:'R$/km',
       interpretation_note:'Unidade de distância ainda não validada.',source_label:'Calculado pelo Torque'},
      {pid:'kff1201',name:'MPG instantâneo',sample_count:12,numeric_count:12,
       values_available:true,semantic_valid:true,unit:'mpg',default_unit:'mpg',unit_status:'gallon_unspecified',
       interpretation_note:'Tipo de galão não declarado; sem conversão.',source_label:'Calculado pelo Torque'}
    ],private_location_pid_count:2};
    run('renderFields('+JSON.stringify(fields)+')');
    assert.match($('fields-body').textContent, /Unidade de distância ainda não validada/);
    assert.match($('fields-body').textContent, /Tipo de galão não declarado/);
    assert.match($('fields-body').textContent, /Identificado · unidade pendente/);
    assert.match($('catalog-coverage').textContent, /2 campos de localização mantidos privados/);
  });
  console.log(`${passed} frontend analysis checks passed; visual/mobile QA requires a real browser.`);
})().catch(error => { console.error(error); process.exitCode = 1; });
