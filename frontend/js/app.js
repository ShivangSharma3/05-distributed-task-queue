const el = id => document.getElementById(id);
const labels = {analyze:'Analyze text',slug:'URL slug','unique-lines':'Unique lines'};
let selection;
let snapshot;
let previous = '';
function node(tag, text, style = '') {
  const item = document.createElement(tag);
  item.textContent = text;
  item.className = style;
  return item;
}

function drawJobs() {
  const jobs = snapshot.jobs.filter(job => !el('filter').value || job.state === el('filter').value);
  el('empty').hidden = jobs.length > 0;
  el('empty').textContent = snapshot.jobs.length ? 'No recent jobs match this filter.' : 'Queue a job to see its progress here.';
  el('jobs').replaceChildren();
  for (const job of jobs) {
    const button = node('button','',job.id === selection ? 'job selected' : 'job');
    const name = node('div',labels[job.task]);
    name.append(node('small',job.id.slice(0,8)));
    button.append(name,node('span',job.worker || 'Unassigned'),
      node('span','Attempt '+job.attempt+'/'+job.max_attempts),node('span',job.state,job.state));
    button.onclick = () => { selection = job.id; drawJobs(); show(job); };
    el('jobs').append(button);
  }
}

function show(job) {
  el('details').hidden = false;
  const due = ['scheduled','retry'].includes(job.state) ? ' · Due '+new Date(job.due*1000).toLocaleTimeString() : '';
  el('meta').textContent = job.id+' · '+job.state+due;
  el('result').textContent = job.result ?? job.error ?? 'Waiting for a result…';
}

async function refresh() {
  try {
    const response = await fetch('/api/overview',{cache:'no-store'});
    if (!response.ok) throw Error();
    const data = await response.json();
    el('connection').textContent = '● Live';
    const current = JSON.stringify(data);
    if (previous === current) return;
    previous = current;
    snapshot = data;
    const counts = data.counts;
    el('waiting').textContent = ['queued','scheduled','retry'].reduce((n,k)=>n+(counts[k]||0),0);
    for (const state of ['running','done','dead']) el(state).textContent = counts[state] || 0;
    el('total').textContent = data.workers.length+' online';
    el('workers').replaceChildren();
    for (const name of data.workers) {
      const active = data.active[name];
      const tile = node('div',name,active ? 'worker busy' : 'worker');
      tile.append(node('small',active ? 'Running · '+active.slice(0,6) : 'Idle'));
      el('workers').append(tile);
    }
    if (!selection && data.jobs.length) selection = data.jobs[0].id;
    drawJobs();
    const selected = data.jobs.find(job=>job.id === selection);
    if (selected) show(selected);
    else if (selection) {
      const lookup = await fetch('/api/jobs/'+selection);
      if (lookup.ok) show(await lookup.json());
    }
  } catch { el('connection').textContent = 'Reconnecting…'; }
}
el('filter').onchange = () => { if (snapshot) drawJobs(); };
el('create').onsubmit = async event => {
  event.preventDefault();
  el('submit').disabled = true;
  const payload = {task:el('task').value,text:el('text').value};
  for (const field of ['duration','delay','fail_first','max_attempts']) payload[field] = Number(el(field).value);
  const headers = {'Content-Type':'application/json'};
  if (el('key').value.trim()) headers['Idempotency-Key'] = el('key').value.trim();
  try {
    const response = await fetch('/api/jobs',{method:'POST',headers,body:JSON.stringify(payload)});
    const data = await response.json();
    if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : 'Check the job settings.');
    selection = data.id;
    el('filter').value = '';
    el('notice').textContent = 'Accepted · '+data.id.slice(0,8);
    previous = '';
    await refresh();
  } catch (error) { el('notice').textContent = error.message; }
  finally { el('submit').disabled = false; }
};
refresh();
setInterval(()=>{if (!document.hidden) refresh();},800);
