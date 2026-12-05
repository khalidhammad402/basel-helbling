export const ACCESSORIES = ['hair', 'beard', 'glasses', 'hat'];

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const ids = (options, layer) => options.layers[layer].options.map((o) => o.id);
const pick = (list, rng) => list[Math.floor(rng() * list.length)];
const plain = (text) => text.normalize('NFKD').replace(/[^a-zA-Z ]/g, '').toLowerCase();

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
    Object.assign(params, layer.options.find((o) => o.id === style).bitmoji);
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
      if (!layer || !ACCESSORIES.includes(action.layer) || !ids(options, action.layer).includes(action.value)) return null;
      if (!layer.has_colour) return { ...draft, [action.layer]: action.value };
      const colour = draft[action.layer]?.colour ?? Object.keys(colours)[0];
      return { ...draft, [action.layer]: { style: action.value, colour } };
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

export function randomise(draft, options, chosen, rng = Math.random) {
  const next = { ...draft };
  for (const name of chosen ?? ACCESSORIES) {
    const layer = options.layers[name];
    if (!layer) continue;
    if (!chosen && name !== 'hair' && rng() < 0.4) {
      next[name] = null;
      continue;
    }
    const current = typeof draft[name] === 'object' ? draft[name]?.style : draft[name];
    const style = pick(ids(options, name).filter((id) => id !== current), rng);
    next[name] = layer.has_colour ? { style, colour: pick(Object.keys(options.colours), rng) } : style;
  }
  return next;
}

export function disguiseScore(draft, start) {
  return ACCESSORIES.filter((name) => !same(draft[name] ?? null, start[name] ?? null)).length;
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
