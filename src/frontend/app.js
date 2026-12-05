import * as core from './core.js';
import { LANGUAGES, optionName, translate } from './i18n.js';
import { createMascot } from './mascot.js';
import { createAvatar } from './avatar.js';
import { createListener, createSound, createSpeaker } from './voice.js';
import { suggestFace } from './faceshape.js';

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const TABS = ['face', 'hair', 'beard', 'glasses', 'scarf', 'background'];
const MEMO_MS = 5000;
const TRAILS = { checkin: ['code', 'guest', 'face', 'twin', 'done'], lockout: ['key', 'twin', 'done'] };
const VIEWS = { checkin: 'checkin', lockout: 'lockout', checkin_builder: 'builder', lockout_builder: 'builder' };
const MOVES_ON = new Set(['cancel', 'next', 'back', 'save', 'check_twin', 'set_key', 'select_guest']);
const TRIES = 3;
const STAR = '<svg viewBox="0 0 24 24"><path d="M12 2.5l2.9 6 6.6.9-4.8 4.6 1.2 6.5-5.9-3.1-5.9 3.1 1.2-6.5L2.5 9.4l6.6-.9z"/></svg>';
const KEY = '<svg viewBox="0 0 24 24"><circle cx="8" cy="8" r="4.5"/><path d="M11.5 11.5 20 20M16 16l-2.5 2.5M19 19l-2 2"/></svg>';
const NONE = '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M5.6 18.4 18.4 5.6"/></svg>';

const state = {
  lang: 'en', options: null, flow: null, screen: 'start', step: null, session: null, guests: [],
  history: null, start: null, order: null, tab: 'face', tries: TRIES, score: 0, busy: false,
  line: null, lastText: '', tilesKey: '', tabsKey: '', puzzle: null,
};

const sound = createSound();
const mascot = createMascot($('#bot'));
const speaker = createSpeaker({ onTalk: (on) => mascot.talk(on) });
const listener = createListener({ onInterim: showHeard, onFinal: hear, onState: showListening, onBlocked: micBlocked });
let avatar = null;
let greetTimer = 0;
let memoTimer = 0;
let memoDone = null;

const t = (key, vars) => translate(state.lang, key, vars);
const atStart = () => state.screen === 'start';
const homeSlot = () => $$('.screen:not([hidden]) .slot').find((slot) => slot.offsetParent);
const tabs = () => state.puzzle ?? TABS;
const tabName = (tab) => t(tab === 'hair' ? 'tab_head' : `tab_${tab}`);
const pieces = () => (state.puzzle ? { a: tabName(state.puzzle[0]), b: tabName(state.puzzle[1]) } : {});
const layersOf = (tab) => core.itemFields(state.options).find((field) => field[0] === tab) ?? [tab];
const worn = (tab, draft) => layersOf(tab).find((name) => draft[name]) ?? tab;

function tell(content, { mood, hold, speak = true, chips, onChip } = {}) {
  state.lastText = content;
  if (mood) mascot.mood(mood, hold);
  if (atStart()) {
    $('#greet').textContent = content;
    clearTimeout(greetTimer);
    greetTimer = setTimeout(() => { if (atStart()) $('#greet').textContent = t('greet'); }, 9000);
  } else {
    mascot.guide(homeSlot(), { text: content, chips, onChip });
  }
  if (speak) speaker.say(content, state.lang);
}

function say(key, vars = {}, how = {}) {
  state.line = { key, vars };
  tell(t(key, vars), how);
}

function restoreLine() {
  if (atStart() || state.busy) return;
  tell(state.line ? t(state.line.key, state.line.vars) : state.lastText, { speak: false });
}

function primaryAction() {
  if (state.screen === 'result') return ['done', goHome];
  if (state.screen === 'checkin_builder') return ['save', save];
  if (state.screen === 'lockout_builder') return ['check', check];
  if (state.step === 'code') return ['next', submitCode];
  if (state.step === 'key') return ['next', submitKey];
  return null;
}

function renderChrome() {
  const action = primaryAction();
  $('#primary').hidden = !action;
  if (action) $('#primary').textContent = t(action[0]);
  $('#primary').disabled = false;
  const steps = TRAILS[state.flow] ?? [];
  const now = steps.indexOf(state.step);
  $('#trail').hidden = !steps.length;
  $('#trail').replaceChildren(...steps.map((_, i) => {
    const pip = document.createElement('li');
    if (i < now) pip.className = 'done';
    if (i === now) pip.setAttribute('aria-current', 'step');
    return pip;
  }));
}

function setLanguage(lang) {
  if (!LANGUAGES.includes(lang)) return;
  state.lang = lang;
  document.documentElement.lang = lang;
  for (const el of $$('[data-t]')) el.textContent = t(el.dataset.t);
  for (const el of $$('[data-tp]')) el.placeholder = t(el.dataset.tp);
  for (const el of $$('[data-ta]')) el.setAttribute('aria-label', t(el.dataset.ta));
  for (const button of $$('#langs button')) button.setAttribute('aria-pressed', String(button.dataset.lang === lang));
  renderChrome();
  if (state.history) renderControls();
  if (state.line) tell(t(state.line.key, state.line.vars), { speak: false });
}

function show(screen, step, view = VIEWS[screen]) {
  Object.assign(state, { screen, step });
  document.body.dataset.screen = screen;
  for (const section of $$('.screen')) section.hidden = section.dataset.view !== view;
  for (const part of $$(`.screen[data-view="${view}"] [data-step]`)) part.hidden = part.dataset.step !== step;
  $('#stage').inert = false;
  $('#cancel').hidden = false;
  renderChrome();
}

function goHome() {
  speaker.hush();
  listener.stop();
  clearTimeout(greetTimer);
  Object.assign(state, {
    flow: null, screen: 'start', step: null, session: null, guests: [], history: null, line: null, busy: false,
    puzzle: null,
  });
  avatar?.clear();
  closeMemo();
  document.body.dataset.screen = 'start';
  $('#stage').inert = true;
  $('#cancel').hidden = true;
  for (const input of $$('.field input, #typed')) input.value = '';
  $('#greet').textContent = t('greet');
  renderChrome();
  mascot.face();
}

function startFlow(flow) {
  if (!atStart() || !state.options) return;
  state.flow = flow;
  sound.play('zoom');
  if (flow === 'checkin') {
    show('checkin', 'code');
    say('askRoom');
  } else {
    show('lockout', 'key');
    say('askKey');
  }
}

async function post(path, body = {}) {
  const response = await fetch(path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  return { ...data, status: response.status };
}

async function call(path, body) {
  if (state.busy) return null;
  state.busy = true;
  $('#primary').classList.add('busy');
  mascot.mood('think', 8000);
  try {
    const reply = await post(path, body);
    if (reply.status !== 404) return reply;
    say('expired', {}, { mood: 'sad' });
    setTimeout(goHome, 3600);
  } catch {
    say('offline', {}, { mood: 'sad', hold: 3500 });
  } finally {
    state.busy = false;
    $('#primary').classList.remove('busy');
  }
  return null;
}

function refuse(key) {
  sound.play('lose');
  mascot.react('shake');
  say(key, {}, { mood: 'sad', hold: 4000 });
}

async function submitCode() {
  const room = $('#room').value.trim();
  const code = $('#code').value.trim();
  if (!room || !code) return say('needBoth');
  const reply = await call('/api/enrol/start', { room, code });
  if (!reply) return null;
  if (!reply.session_id) return refuse('askStaff');
  Object.assign(state, { session: reply.session_id, guests: reply.guests });
  if (reply.guests.length === 1) return chooseGuest(reply.guests[0].guest_index);
  $('#guests').replaceChildren(...reply.guests.map((guest, i) => {
    const button = document.createElement('button');
    const initial = document.createElement('i');
    button.type = 'button';
    button.className = 'guest';
    button.style.setProperty('--i', i);
    initial.textContent = guest.display_name[0];
    button.append(initial, guest.display_name);
    button.addEventListener('click', () => chooseGuest(guest.guest_index));
    return button;
  }));
  show('checkin', 'guest');
  sound.play('pop');
  return say('whoAreYou', {}, { mood: 'calm' });
}

async function chooseGuest(index) {
  if (index < 0) return say('whoAreYou');
  const reply = await call('/api/enrol/select', { session_id: state.session, guest_index: index });
  if (!reply?.ok) return null;
  show('checkin', 'face');
  sound.play('pop');
  return say('faceAsk', {}, { mood: 'calm' });
}

async function pickFace(useCamera) {
  if (state.busy || state.step !== 'face') return;
  let shape = null;
  if (useCamera) {
    state.busy = true;
    $('#scan').classList.add('on');
    tell(t('scanning'), { mood: 'wow', hold: 13000, speak: false });
    shape = await suggestFace($('#cam'));
    $('#scan').classList.remove('on');
    state.busy = false;
    if (state.step !== 'face') return;
  }
  const found = shape !== null;
  const shapes = state.options.layers.face.options;
  shape ??= shapes[Math.floor(Math.random() * shapes.length)].id;
  openBuilder('checkin_builder', { ...state.options.default_draft, face: shape });
  sound.play('star');
  say(found ? 'faceFound' : 'faceRandom', { shape: t(`shape_${shape}`) }, { mood: 'happy', hold: 2600 });
}

function openBuilder(screen, draft, puzzle = null) {
  const lockout = screen === 'lockout_builder';
  Object.assign(state, {
    start: draft,
    history: core.createHistory(draft),
    order: lockout ? core.shuffleOrder(state.options, state.order) : core.naturalOrder(state.options),
    puzzle, tab: puzzle?.[0] ?? 'face', tries: TRIES, score: 0, tilesKey: '',
  });
  delete $('.builder').dataset.outcome;
  $('#outcome').hidden = true;
  $('#meter').hidden = lockout;
  $('#tries').hidden = !lockout;
  $('#surprise').hidden = lockout;
  avatar.clear();
  show(screen, 'twin');
  renderControls();
  avatar.show(draft, { quiet: true });
}

function renderTabs() {
  const host = $('#tabs');
  const key = `${state.lang}|${tabs()}`;
  if (state.tabsKey !== key) {
    state.tabsKey = key;
    const ink = Object.assign(document.createElement('span'), { className: 'tab-ink' });
    host.replaceChildren(...tabs().map((id) => {
      const tab = document.createElement('button');
      tab.type = 'button';
      tab.role = 'tab';
      tab.dataset.tab = id;
      tab.textContent = tabName(id);
      return tab;
    }), ink);
  }
  for (const tab of host.querySelectorAll('button')) tab.setAttribute('aria-selected', String(tab.dataset.tab === state.tab));
  const active = host.querySelector('[aria-selected="true"]');
  host.lastElementChild.style.setProperty('--x', `${active.offsetLeft + 14}px`);
  host.lastElementChild.style.setProperty('--w', `${Math.max(active.offsetWidth - 28, 0)}px`);
}

function renderTiles() {
  const { tab, order, options } = state;
  const draft = state.history.current;
  const scenic = tab === 'background';
  const option = (layer, id) => options.layers[layer].options.find((item) => item.id === id);
  const now = draft[worn(tab, draft)] ?? null;
  const current = now?.style ?? now;
  const items = [...(options.layers[tab].nullable ? [[tab, null]] : []),
    ...layersOf(tab).flatMap((layer) => order.layers[layer].map((id) => [layer, id]))];
  const host = $('#tiles');
  const key = `${state.lang}|${tab}|${items.map((item) => item[1])}`;
  if (key !== state.tilesKey) {
    state.tilesKey = key;
    host.replaceChildren(...items.map(([layer, id], i) => {
      const tile = document.createElement('button');
      tile.type = 'button';
      tile.className = scenic ? 'tile wide' : 'tile';
      tile.dataset.id = id ?? '';
      tile.dataset.layer = layer;
      tile.style.setProperty('--i', i);
      tile.setAttribute('aria-label', id ? optionName(state.lang, layer, id, option(layer, id).label) : t('none'));
      if (!id) tile.innerHTML = NONE;
      else if (tab === 'scarf') {
        tile.append($('#avbox .scarf').cloneNode(true));
        tile.firstChild.style.setProperty('--c', option(layer, id).hex);
      } else tile.append(Object.assign(new Image(), { alt: '' }));
      if (tab === 'face') tile.append(Object.assign(document.createElement('span'), { textContent: t(`shape_${id}`) }));
      return tile;
    }));
    host.classList.remove('fresh');
    void host.offsetWidth;
    host.classList.add('fresh');
  }
  for (const tile of host.children) {
    const { id, layer } = tile.dataset;
    const picture = tile.querySelector('img');
    tile.setAttribute('aria-pressed', String((id || null) === current));
    if (!picture) continue;
    const src = scenic ? option(layer, id).image : avatar.tileUrl(core.tileDraft(layer, id, draft, options));
    if (picture.getAttribute('src') !== src) picture.src = src;
  }
}

function renderSwatches() {
  const { tab, order, options } = state;
  const draft = state.history.current;
  const coloured = options.layers[tab].has_colour;
  const items = tab === 'face'
    ? order.layers.skin.map((id) => ({ id, ...options.layers.skin.options.find((option) => option.id === id) }))
    : coloured ? order.colours.map((id) => ({ id, ...options.colours[id] })) : [];
  const current = tab === 'face' ? draft.skin : draft[tab]?.colour;
  const label = Object.assign(document.createElement('p'), { textContent: t(tab === 'face' ? 'skin' : 'colour') });
  $('#swatches').replaceChildren(...(items.length ? [label] : []), ...items.map((item) => {
    const swatch = document.createElement('button');
    swatch.type = 'button';
    swatch.className = 'swatch';
    swatch.dataset.id = item.id;
    swatch.style.setProperty('--c', item.hex);
    swatch.disabled = coloured && !draft[tab];
    swatch.setAttribute('aria-label', item.label);
    swatch.setAttribute('aria-pressed', String(item.id === current));
    return swatch;
  }));
}

function renderControls() {
  renderTabs();
  renderTiles();
  renderSwatches();
  $('[data-act="undo"]').disabled = !state.history.canUndo;
  $('[data-act="redo"]').disabled = !state.history.canRedo;
  const score = Math.min(core.disguiseScore(state.history.current, state.start, state.options), core.STARS);
  $('#primary').disabled = state.screen === 'checkin_builder' && score < core.STARS;
  const lit = (host, icon, count, label) => {
    if (!host.children.length) host.innerHTML = icon.repeat(3);
    [...host.children].forEach((mark, i) => mark.classList.toggle(host.id === 'stars' ? 'on' : 'lost', host.id === 'stars' ? i < count : i >= count));
    host.setAttribute('aria-label', t(label, { n: count }));
  };
  lit($('#stars'), STAR, score, 'disguise');
  lit($('#tries'), KEY, state.tries, 'tries');
  return score;
}

function edit(action) {
  const { history, options } = state;
  const layer = core.actionLayer(action);
  if (state.puzzle && layer && !state.puzzle.includes(core.fieldOf(options, layer))) {
    say('puzzleOnly', pieces(), { mood: 'calm' });
    return;
  }
  if (action.type === 'undo' || action.type === 'redo') {
    if (!history[action.type]()) return;
  } else {
    const next = action.type === 'reset_draft' ? state.start
      : action.type === 'randomise' ? core.randomise(history.current, options, action.layers, Math.random, state.start)
        : core.applyAction(history.current, action, options);
    if (!next || same(next, history.current)) return;
    history.push(next);
  }
  if (action.type === 'randomise') {
    $('#surprise').classList.remove('roll');
    void $('#surprise').offsetWidth;
    $('#surprise').classList.add('roll');
  }
  sound.play('pop');
  mascot.react('nod');
  mascot.glance($('#avbox'));
  avatar.show(history.current);
  const score = renderControls();
  if (state.screen === 'checkin_builder' && score !== state.score) {
    const up = score > state.score;
    if (up) {
      sound.play('star');
      mascot.react('jump');
    }
    say(`d${score}`, {}, { mood: up ? 'happy' : 'calm', hold: 2600, speak: up });
  }
  state.score = score;
}

function describe(draft) {
  const { layers, colours } = state.options;
  return TABS.map((item) => {
    const tab = worn(item, draft);
    const value = draft[tab] ?? null;
    const id = value?.style ?? value;
    if (!id) return [t(`tab_${tab}`), t('none')];
    if (tab === 'face') return [t('tab_face'), t(`shape_${id}`)];
    const name = optionName(state.lang, tab, id, layers[tab].options.find((item) => item.id === id).label);
    const colour = value.colour && optionName(state.lang, 'colour', value.colour, colours[value.colour].label);
    return [t(`tab_${tab}`), colour ? `${name}, ${colour.toLowerCase()}` : name];
  });
}

function closeMemo() {
  clearTimeout(memoTimer);
  if ($('#memo').hidden) return;
  $('#memo').hidden = true;
  $('#memoTwin').replaceChildren();
  memoDone?.();
}

function memorise() {
  const twin = $('#avbox').cloneNode(true);
  twin.removeAttribute('id');
  twin.querySelector('.confetti').remove();
  $('#memoTwin').replaceChildren(twin);
  $('#memoList').replaceChildren(...describe(state.history.current).map(([part, name]) => {
    const item = document.createElement('li');
    item.append(Object.assign(document.createElement('span'), { textContent: part }),
      Object.assign(document.createElement('b'), { textContent: name }));
    return item;
  }));
  $('#memo').hidden = false;
  $('#memoClose').focus();
  sound.play('star');
  speaker.say(t('memo'), state.lang);
  return new Promise((resolve) => {
    memoDone = resolve;
    memoTimer = setTimeout(closeMemo, MEMO_MS);
  });
}

function finish(kind, room = '') {
  $('.builder').dataset.outcome = kind;
  $('#outcome').hidden = false;
  $('#roomNo').textContent = room;
  $('#tries').hidden = true;
  show('result', 'done', 'builder');
  avatar.celebrate();
  sound.play('win');
  mascot.react('jump');
  say(kind, {}, { mood: 'happy' });
}

function staff() {
  sound.play('lose');
  show('result', 'done', 'staff');
  say('staff', {}, { mood: 'sad' });
}

function inspect() {
  state.line = null;
  mascot.guide($('#avbox'), { place: 'top-right', text: t('thinking') });
}

async function save() {
  if (state.busy) return;
  if (!core.canSave(state.history.current, state.start, state.options)) {
    say('needThree', {}, { mood: 'calm' });
    return;
  }
  inspect();
  const reply = await call('/api/enrol/save', { session_id: state.session, avatar: state.history.current });
  if (!reply) return;
  if (!reply.ok) {
    refuse(reply.error === 'already_taken' ? 'taken' : 'askStaff');
    return;
  }
  await memorise();
  if (state.screen === 'checkin_builder') finish('saved');
}

async function check() {
  if (state.busy) return;
  inspect();
  const reply = await call('/api/lockout/verify', { session_id: state.session, avatar: state.history.current });
  if (!reply) return;
  if (reply.result === 'granted') return finish('granted', reply.room);
  if (reply.result === 'staff') return staff();
  if (reply.result !== 'retry') return say('offline', {}, { mood: 'sad', hold: 3500 });
  state.tries = Math.max(state.tries - 1, 0);
  state.order = core.shuffleOrder(state.options, state.order);
  avatar.shake();
  renderControls();
  return refuse('retry');
}

async function submitKey() {
  const firstName = $('#firstName').value.trim();
  const year = Number($('#birthYear').value.trim());
  if (!firstName || !Number.isInteger(year) || year < 1000) return say('needKey');
  const reply = await call('/api/lockout/start', { first_name: firstName, birth_year: year });
  if (!reply) return null;
  if (reply.result === 'staff') return staff();
  if (!reply.session_id) return refuse(year < 1900 || year > new Date().getFullYear() ? 'badYear' : 'needKey');
  state.session = reply.session_id;
  openBuilder('lockout_builder', reply.puzzle?.avatar ?? state.options.default_draft, reply.puzzle?.missing ?? null);
  return say(state.puzzle ? 'puzzle' : 'rebuild', pieces(), { mood: 'calm' });
}

function back() {
  if (state.step === 'guest' || state.step === 'face') {
    show('checkin', 'code');
    say('askRoom');
  } else if (state.screen === 'checkin_builder') {
    show('checkin', 'face');
    say('faceAsk');
  } else if (state.screen === 'lockout_builder') {
    show('lockout', 'key');
    say('askKey');
  } else goHome();
}

function act(action) {
  switch (action.type) {
    case 'set_language': return setLanguage(action.value);
    case 'cancel': return goHome();
    case 'back': return back();
    case 'next': return primaryAction()?.[1]();
    case 'set_room': $('#room').value = action.value; return null;
    case 'set_code': $('#code').value = action.value; return null;
    case 'select_guest': return state.step === 'guest' && chooseGuest(core.resolveGuest(state.guests, action));
    case 'set_key':
      $('#firstName').value = action.first_name;
      $('#birthYear').value = action.birth_year;
      return submitKey();
    case 'save': return state.screen === 'checkin_builder' && save();
    case 'check_twin': return state.screen === 'lockout_builder' && check();
    case 'help': case 'describe_draft': return null;
    default: return state.history && state.screen.endsWith('builder') && edit(action);
  }
}

async function hear(transcript) {
  const words = transcript.trim();
  if (!words) return;
  const flow = atStart() && core.startIntent(words);
  if (flow) {
    startFlow(flow);
    return;
  }
  const rest = atStart() ? 'happy' : 'calm';
  state.line = null;
  tell(t('thinking'), { mood: 'think', hold: 30000, speak: false });
  let reply = null;
  try {
    reply = await post('/api/voice', {
      transcript: words, screen: state.screen, draft: state.history?.current ?? null, language: state.lang,
    });
  } catch {
    reply = null;
  }
  if (!Array.isArray(reply?.actions)) {
    say('offline', {}, { mood: 'sad', hold: 3500 });
    return;
  }
  reply.actions.forEach(act);
  const filled = reply.actions.some((action) => action.type === 'set_room' || action.type === 'set_code');
  if (filled && state.step === 'code' && $('#room').value && $('#code').value) submitCode();
  else if (reply.actions.some((action) => MOVES_ON.has(action.type))) mascot.mood(rest);
  else {
    state.line = null;
    tell(reply.clarify?.question ?? reply.reply, { mood: rest, chips: reply.clarify?.options, onChip: hear });
  }
}

function showHeard(words) {
  if (atStart()) $('#greet').textContent = words;
  else mascot.say(words, { instant: true });
}

function showListening(on, heard) {
  $('#mic').setAttribute('aria-pressed', String(on));
  if (on) {
    sound.play('tap');
    mascot.mood('listen', 20000);
    if (atStart()) $('#greet').textContent = t('listening');
    else mascot.guide($('#mic'), { place: 'top', text: t('listening') });
  } else if (!heard) {
    mascot.mood(atStart() ? 'happy' : 'calm');
    if (atStart()) $('#greet').textContent = t('greet');
    else restoreLine();
  }
}

function micBlocked() {
  say('micBlocked', {}, { speak: false });
  $('#typed').focus();
}

function toggleMic() {
  if (listener.active) return listener.stop();
  speaker.hush();
  if (listener.supported) return listener.start(state.lang);
  say('voiceOff', {}, { speak: false });
  return $('#typed').focus();
}

function wire() {
  $('#langs').addEventListener('click', (event) => setLanguage(event.target.dataset.lang));
  $('#cancel').addEventListener('click', goHome);
  $('#mic').addEventListener('click', toggleMic);
  $('#memoClose').addEventListener('click', closeMemo);
  $('#primary').addEventListener('click', () => primaryAction()?.[1]());
  $('#useCam').addEventListener('click', () => pickFace(true));
  $('#skipCam').addEventListener('click', () => pickFace(false));
  for (const button of $$('[data-go]')) button.addEventListener('click', () => startFlow(button.dataset.go));
  for (const button of $$('[data-act]')) button.addEventListener('click', () => edit({ type: button.dataset.act }));
  for (const form of $$('form.step')) {
    form.addEventListener('submit', (event) => {
      event.preventDefault();
      primaryAction()?.[1]();
    });
  }
  $('#typeForm').addEventListener('submit', (event) => {
    event.preventDefault();
    hear($('#typed').value);
    $('#typed').value = '';
  });
  $('#sound').addEventListener('click', () => {
    sound.on = !sound.on;
    speaker.on = sound.on;
    if (!sound.on) speaker.hush();
    $('#sound').setAttribute('aria-pressed', String(sound.on));
  });
  $('#tabs').addEventListener('click', (event) => {
    if (!event.target.dataset.tab) return;
    state.tab = event.target.dataset.tab;
    sound.play('tap');
    renderControls();
  });
  $('#tiles').addEventListener('click', (event) => {
    const tile = event.target.closest('.tile');
    if (!tile) return;
    const { id: value, layer } = tile.dataset;
    if (!value) edit({ type: 'remove', layer: worn(state.tab, state.history.current) });
    else edit(state.tab === 'face' ? { type: 'set_face', value } : { type: 'set_style', layer, value });
  });
  $('#swatches').addEventListener('click', (event) => {
    const value = event.target.dataset.id;
    if (!value) return;
    edit(state.tab === 'face' ? { type: 'set_skin', value } : { type: 'set_colour', layer: state.tab, value });
  });
  $('#botBody').addEventListener('click', () => {
    sound.play('pop');
    mascot.react(atStart() ? 'boop' : 'jump');
    mascot.mood('wow', 900);
  });
  document.addEventListener('focusin', (event) => {
    const tip = event.target.dataset?.tip;
    if (tip && !atStart()) mascot.guide(event.target.closest('.field'), { place: 'top-right', text: t(tip) });
  });
  document.addEventListener('focusout', (event) => {
    if (!event.target.dataset?.tip) return;
    setTimeout(() => { if (!document.activeElement?.dataset?.tip) restoreLine(); }, 120);
  });
  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    if (!$('#memo').hidden) closeMemo();
    else if (!atStart()) goHome();
  });
}

async function loadOptions() {
  try {
    const response = await fetch('/api/options');
    state.options = await response.json();
    avatar = createAvatar($('#avbox'), {
      options: state.options,
      onStatus: (ok) => { $('#avError').hidden = ok; },
    });
  } catch {
    tell(t('offline'), { mood: 'sad', hold: 2500, speak: false });
    setTimeout(loadOptions, 3000);
  }
}

wire();
setLanguage(LANGUAGES.find((lang) => navigator.language.startsWith(lang)) ?? 'en');
loadOptions();
