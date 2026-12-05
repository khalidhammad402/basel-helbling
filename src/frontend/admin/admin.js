const $ = (selector) => document.querySelector(selector);

const STATUS = { expected: 'Expected', registered: 'Registered', checked_out: 'Checked out' };
const REFRESH_MS = 4000;
const form = $('#form');
let people = [];
let editing = null;
let busy = false;

const day = (iso, year = true) => {
  const [y, m, d] = iso.split('-');
  return year ? `${d}.${m}.${y}` : `${d}.${m}.`;
};

async function api(method, path, body) {
  const response = await fetch(path, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Please check every field.');
  return data;
}

function cell(className, text) {
  const td = document.createElement('td');
  if (className) td.className = className;
  td.textContent = text;
  return td;
}

function flag(text) {
  return Object.assign(document.createElement('span'), { className: 'flag', textContent: text });
}

function button(label, act, id, className = '') {
  const el = Object.assign(document.createElement('button'), { type: 'button', textContent: label, className });
  el.dataset.act = act;
  el.dataset.id = id;
  return el;
}

function row(person) {
  const tr = document.createElement('tr');
  const out = person.status === 'checked_out';
  tr.className = [out ? 'out' : '', editing === person.id ? 'editing' : ''].join(' ').trim();
  tr.dataset.id = person.id;
  const code = cell('code', person.code);
  if (person.status === 'expected' && !person.code_valid) code.append(flag('code expired'));
  if (person.locked) code.append(flag('locked after 3 wrong tries'));
  const status = document.createElement('td');
  status.append(Object.assign(document.createElement('span'), {
    className: `status ${person.status}`, textContent: STATUS[person.status],
  }));
  const actions = Object.assign(document.createElement('div'), { className: 'row-actions' });
  if (!out) {
    actions.append(button('Edit', 'edit', person.id), button('Reset twin', 'reset', person.id),
      button('Check out room', 'checkout', person.id));
  }
  actions.append(button('Remove', 'remove', person.id, 'danger'));
  const last = document.createElement('td');
  last.append(actions);
  tr.append(cell('room', person.room), cell('name', `${person.first_name} ${person.last_name}`),
    cell('', day(person.birth_date)), cell('', `${day(person.checkin_date, false)} to ${day(person.checkout_date, false)}`),
    code, status, last);
  return tr;
}

function render() {
  $('#rows').replaceChildren(...people.map(row));
  $('#empty').hidden = people.length > 0;
  const count = (status) => people.filter((person) => person.status === status).length;
  $('#summary').textContent = people.length
    ? `${count('registered')} registered, ${count('expected')} expected, ${count('checked_out')} checked out`
    : '';
}

async function load() {
  if (busy) return;
  try {
    people = (await api('GET', '/api/admin/guests')).guests;
    $('#down').hidden = true;
    render();
  } catch {
    $('#down').hidden = false;
  }
}

function setForm(person) {
  editing = person?.id ?? null;
  for (const name of ['room', 'first_name', 'last_name', 'birth_date']) form.elements[name].value = person?.[name] ?? '';
  $('#formTitle').textContent = person ? `Edit ${person.first_name}` : 'Add a person';
  $('#submit').textContent = person ? 'Save changes' : 'Add person';
  $('#cancelEdit').hidden = !person;
  $('#error').hidden = true;
  render();
}

async function run(task) {
  if (busy) return;
  busy = true;
  try {
    await task();
    $('#error').hidden = true;
  } catch (problem) {
    $('#error').textContent = problem.message;
    $('#error').hidden = false;
  } finally {
    busy = false;
    await load();
  }
}

function ask(question) {
  const box = $('#ask');
  $('#askText').textContent = question;
  box.returnValue = '';
  box.showModal();
  return new Promise((resolve) => {
    box.addEventListener('close', () => resolve(box.returnValue === 'yes'), { once: true });
  });
}

const ACTIONS = {
  edit: (person) => {
    setForm(person);
    form.elements.first_name.focus();
  },
  reset: async (person) => await ask(`Delete the saved twin of ${person.first_name} and open the code again?`)
    && run(() => api('POST', `/api/admin/guests/${person.id}/reset`)),
  checkout: async (person) => await ask(`Check out room ${person.room}? Every saved twin of this room is deleted.`)
    && run(() => api('POST', '/api/pms/checkout', { booking_id: person.booking_id })),
  remove: async (person) => await ask(`Remove ${person.first_name} ${person.last_name} from the list?`)
    && run(async () => {
      await api('DELETE', `/api/admin/guests/${person.id}`);
      if (editing === person.id) setForm(null);
    }),
};

$('#rows').addEventListener('click', (event) => {
  const { act, id } = event.target.dataset;
  const person = people.find((item) => String(item.id) === id);
  if (act && person) ACTIONS[act](person);
});

form.addEventListener('submit', (event) => {
  event.preventDefault();
  const body = Object.fromEntries(new FormData(form));
  run(async () => {
    if (editing === null) await api('POST', '/api/admin/guests', body);
    else await api('PUT', `/api/admin/guests/${editing}`, body);
    setForm(null);
  });
});

$('#cancelEdit').addEventListener('click', () => setForm(null));
$('#resetAll').addEventListener('click', async () => {
  if (!await ask('Reset the demo data? Every saved twin and every change made here is lost.')) return;
  run(async () => {
    await api('POST', '/api/admin/reset');
    setForm(null);
  });
});

load();
setInterval(load, REFRESH_MS);
