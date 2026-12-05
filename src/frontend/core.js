export const STARS = 3;

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const ids = (options, layer) => options.layers[layer].options.map((o) => o.id);
const pick = (list, rng) => list[Math.floor(rng() * list.length)];
const plain = (text) => text.normalize('NFKD').replace(/[^a-zA-Z ]/g, '').toLowerCase();

export function fieldOf(options, name) {
  return options.layers[name]?.field ?? name;
}

export function itemFields(options) {
  const fields = new Map();
  for (const [name, layer] of Object.entries(options.layers)) {
    if (!layer.nullable) continue;
    const field = fieldOf(options, name);
    fields.set(field, [...(fields.get(field) ?? []), name]);
  }
  return [...fields.values()];
}

function alone(draft, name, value, options) {
  const next = { ...draft };
  for (const field of itemFields(options)) {
    if (field.includes(name)) for (const other of field) next[other] = null;
  }
  return { ...next, [name]: value };
}

export function draftToParams(draft, options) {
  const params = { ...options.bitmoji_base };
  for (const [name, layer] of Object.entries(options.layers)) {
    let value = draft[name] ?? null;
    if (value === null && layer.nullable) {
      Object.assign(params, layer.none_bitmoji ?? {});
      continue;
    }
    value ??= layer.default ?? layer.options[0].id;
    const style = typeof value === 'object' ? value.style : value;
    Object.assign(params, layer.options.find((o) => o.id === style).bitmoji ?? {});
    if (layer.has_colour && value.colour) {
      params[layer.colour_param] = options.colours[value.colour][layer.colour_param];
    }
  }
  params.rotation = 0;
  return params;
}

export function avatarQuery(draft, options, scale) {
  const params = { ...draftToParams(draft, options), scale };
  return Object.entries(params).map(([key, value]) => `${key}=${value}`).join('&');
}

export function bareDraft(draft) {
  return { face: draft.face, skin: draft.skin, hair: null, beard: null, glasses: null, hat: null };
}

export function tileDraft(layer, id, draft, options) {
  const tile = bareDraft(draft);
  if (!options.layers[layer].has_colour) return { ...tile, [layer]: id };
  const colour = draft[layer]?.colour ?? Object.keys(options.colours)[0];
  return { ...tile, [layer]: { style: id, colour } };
}

function changed(draft, action, options) {
  const { layers, colours } = options;
  const layer = layers[action.layer];
  switch (action.type) {
    case 'set_face':
      return ids(options, 'face').includes(action.value) ? { ...draft, face: action.value } : null;
    case 'set_skin': {
      const tones = ids(options, 'skin');
      const step = { lighter: -1, darker: 1 }[action.value];
      const skin = step ? tones[tones.indexOf(draft.skin) + step] : action.value;
      return tones.includes(skin) ? { ...draft, skin } : null;
    }
    case 'set_style': {
      if (!layer?.nullable || !ids(options, action.layer).includes(action.value)) return null;
      if (!layer.has_colour) return alone(draft, action.layer, action.value, options);
      const colour = draft[action.layer]?.colour ?? Object.keys(colours)[0];
      return alone(draft, action.layer, { style: action.value, colour }, options);
    }
    case 'set_colour':
      if (!layer?.has_colour || !colours[action.value] || !draft[action.layer]) return null;
      return { ...draft, [action.layer]: { ...draft[action.layer], colour: action.value } };
    case 'remove':
      return layer?.nullable ? { ...draft, [action.layer]: null } : null;
    default:
      return null;
  }
}

export function applyAction(draft, action, options) {
  const next = changed(draft, action, options);
  return next && !same(next, draft) ? next : null;
}

export function createHistory(initial) {
  let past = [];
  let future = [];
  let current = initial;
  return {
    get current() { return current; },
    get canUndo() { return past.length > 0; },
    get canRedo() { return future.length > 0; },
    push(draft) {
      past.push(current);
      future = [];
      current = draft;
    },
    undo() {
      if (!past.length) return false;
      future.push(current);
      current = past.pop();
      return true;
    },
    redo() {
      if (!future.length) return false;
      past.push(current);
      current = future.pop();
      return true;
    },
  };
}

export function naturalOrder(options) {
  const layers = Object.fromEntries(Object.keys(options.layers).map((name) => [name, ids(options, name)]));
  return { layers, colours: Object.keys(options.colours) };
}

function reshuffled(list, previous, rng) {
  for (let attempt = 0; attempt < 12; attempt += 1) {
    const out = [...list];
    for (let i = out.length - 1; i > 0; i -= 1) {
      const j = Math.floor(rng() * (i + 1));
      [out[i], out[j]] = [out[j], out[i]];
    }
    if (!previous || !same(out, previous)) return out;
  }
  return [...previous.slice(1), previous[0]];
}

export function shuffleOrder(options, previous, rng = Math.random) {
  const natural = naturalOrder(options);
  const layers = Object.fromEntries(Object.entries(natural.layers)
    .map(([name, list]) => [name, reshuffled(list, previous?.layers[name], rng)]));
  return { layers, colours: reshuffled(natural.colours, previous?.colours, rng) };
}

function another(name, avoid, options, rng) {
  const taken = avoid.map((value) => value?.style ?? value);
  const style = pick(ids(options, name).filter((id) => !taken.includes(id)), rng);
  return options.layers[name].has_colour ? { style, colour: pick(Object.keys(options.colours), rng) } : style;
}

export function randomise(draft, options, chosen, rng = Math.random, start = draft) {
  let next = { ...draft };
  if (chosen) {
    for (const name of chosen.filter((item) => options.layers[item])) {
      const value = another(name, [draft[name], start[name]], options, rng);
      next = options.layers[name].nullable ? alone(next, name, value, options) : { ...next, [name]: value };
    }
    return next;
  }
  const fields = itemFields(options);
  const sure = reshuffled(fields, null, rng).slice(0, STARS);
  for (const field of fields) {
    const name = pick(field, rng);
    if (!sure.includes(field) && rng() < 0.4) for (const other of field) next[other] = null;
    else next = alone(next, name, another(name, sure.includes(field) ? [draft[name], start[name]] : [draft[name]], options, rng), options);
  }
  return next;
}

export function disguiseScore(draft, start, options) {
  return itemFields(options)
    .filter((field) => field.some((name) => !same(draft[name] ?? null, start[name] ?? null))).length;
}

export function canSave(draft, start, options) {
  return disguiseScore(draft, start, options) >= STARS;
}

export function actionLayer(action) {
  return { set_face: 'face', set_skin: 'skin' }[action.type] ?? action.layer ?? null;
}

export function resolveGuest(guests, action) {
  if (Number.isInteger(action.index)) {
    return guests.some((g) => g.guest_index === action.index) ? action.index : -1;
  }
  const wanted = plain(action.name ?? '').trim();
  const hits = guests.filter((g) => wanted && plain(g.display_name).split(' ')[0] === wanted);
  return hits.length === 1 ? hits[0].guest_index : -1;
}

const START_PHRASES = {
  lockout: /card|karte|carte|carta|key|schlussel|cle\b|chiave|forgot|lost|locked|verloren|vergessen|perdu|oublie|perso|dimenticat/,
  checkin: /twin|zwilling|jumeau|gemello|check ?in|einchecken|create|erstellen|creer|crea/,
};

export function startIntent(transcript) {
  const text = plain(transcript);
  return Object.keys(START_PHRASES).find((flow) => START_PHRASES[flow].test(text)) ?? null;
}
