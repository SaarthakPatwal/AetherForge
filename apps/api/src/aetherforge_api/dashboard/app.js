"use strict";
const el = id => document.getElementById(id);
let selected = null, generation = 0, polling = false, mutating = false, liveEvents = null;
const terminal = new Set(['completed','failed','cancelled','needs_investigation']);
const message = text => { el('message').textContent = text; };
function selectRun(id) {
  if (liveEvents) { liveEvents.close(); liveEvents = null; }
  selected = id; generation++;
  el('comment').value = ''; el('decision').value = 'approve';
  el('title').textContent = 'Loading run…'; el('status').textContent = '';
  el('cancel').disabled = true; el('decide').disabled = true;
  for (const panel of ['tasks','events','evidence','patches','tests','automated-reviews','saved-review']) el(panel).replaceChildren();
  if (typeof EventSource !== 'undefined') {
    liveEvents = new EventSource('/api/v1/runs/' + encodeURIComponent(id) + '/stream');
    liveEvents.addEventListener('run-event', () => { if (selected === id && !mutating) details().catch(error => message(error.message)); });
    liveEvents.onerror = () => { if (selected === id && liveEvents) message('Live updates disconnected; periodic refresh remains active.'); };
  }
}
async function api(path, options = {}) {
  const response = await fetch('/api/v1' + path, {signal:AbortSignal.timeout(15000), headers:{'Content-Type':'application/json'}, ...options});
  let data;
  try { data = await response.json(); } catch { throw new Error('Server returned an unreadable response (' + response.status + '). Please retry.'); }
  if (!response.ok) throw new Error(data.message || 'Request failed: ' + response.status);
  return data;
}
function show(id, records, format = x => JSON.stringify(x,null,2)) {
  el(id).replaceChildren();
  if (!records.length) el(id).textContent = 'No records yet.';
  for (const record of records) { const pre = document.createElement('pre'); pre.textContent = format(record); el(id).append(pre); }
}
async function runs() {
  const records = await api('/runs?limit=50'); el('runs').replaceChildren();
  if (!records.length) el('runs').textContent = 'No runs yet.';
  for (const run of records) { const button = document.createElement('button'); button.textContent = run.objective + ' · ' + run.status; button.onclick = () => { selectRun(run.id); details().catch(error => message(error.message)); }; el('runs').append(button); }
}
async function details() {
  if (!selected) return;
  const ticket = ++generation, path = '/runs/' + selected;
  const [run,tasks,events,evidence,patches,tests,reviews] = await Promise.all([api(path),api(path+'/tasks'),api(path+'/events?limit=100'),api(path+'/evidence'),api(path+'/patch-proposals'),api(path+'/tests'),api(path+'/automated-reviews')]);
  if (ticket !== generation) return;
  el('title').textContent = run.objective; el('status').textContent = run.status + ' · ' + run.id;
  el('cancel').disabled = mutating || terminal.has(run.status); el('decide').disabled = mutating || run.status !== 'awaiting_review';
  if (terminal.has(run.status) && liveEvents) { liveEvents.close(); liveEvents = null; }
  show('tasks',tasks); show('events',events,x => x.sequence + ' · ' + x.event_type + '\n' + x.summary); show('evidence',evidence);
  show('patches',patches,x => x.summary + '\n\n' + x.diff);
  show('tests',tests,x => x.phase + ' · exit ' + x.exit_code + ' · ' + x.duration_ms + ' ms\n' + x.image_digest + '\n' + x.output);
  show('automated-reviews',reviews,x => x.verdict + ' · ' + x.reviewer_model + '\n' + x.summary);
  el('saved-review').textContent = '';
  if (terminal.has(run.status)) { const response = await fetch('/api/v1'+path+'/review'); if (response.ok) { const review = await response.json(); if (ticket === generation) el('saved-review').textContent = review.decision + ': ' + review.comment; } }
}
el('create').onsubmit = async event => {
  event.preventDefault(); el('submit').disabled = true;
  try { const run = await api('/runs',{method:'POST',body:JSON.stringify({repository_id:el('repository').value,objective:el('objective').value,limits:{max_duration_seconds:180,max_retries:0,max_tool_calls:10}})}); selectRun(run.id); message('Run queued for the worker.'); await runs(); await details(); }
  catch(error) { message(error.message); } finally { el('submit').disabled = false; }
};
el('review').onsubmit = async event => {
  event.preventDefault(); if (!selected || mutating) return; mutating = true; el('decide').disabled = true; el('cancel').disabled = true;
  try { await api('/runs/'+selected+'/review',{method:'POST',body:JSON.stringify({decision:el('decision').value,comment:el('comment').value})}); message('Decision recorded.'); await details(); await runs(); }
  catch(error) { message(error.message); }
  finally { mutating = false; await details().catch(error => message(error.message)); }
};
el('cancel').onclick = async () => { if (!selected || mutating || !confirm('Cancel this run?')) return; mutating = true; el('cancel').disabled = true; el('decide').disabled = true; try { await api('/runs/'+selected+'/cancel',{method:'POST'}); await runs(); message('Run cancelled.'); } catch(error) { message(error.message); } finally { mutating = false; await details().catch(error => message(error.message)); } };
el('refresh').onclick = () => runs().then(details).catch(error => message(error.message));
async function start() { const repos = await api('/repositories'); for (const repo of repos) { const option = document.createElement('option'); option.value = repo.id; option.textContent = repo.display_name; el('repository').append(option); } el('submit').disabled = !repos.length; if (!repos.length) message('No enrolled repositories. Configure and seed the local demo first.'); await runs(); }
start().catch(error => message(error.message));
setInterval(async () => { if (polling || document.hidden || !selected) return; polling = true; try { await details(); } catch(error) { message(error.message); } finally { polling = false; } },5000);
