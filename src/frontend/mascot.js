const VISOR = { width: 92, height: 70, radius: 22 };
const BODY = { half: 52, up: 66, down: 61 };
const FEATURES = { width: 54, height: 42 };
const HOP_CURVE = 'cubic-bezier(.3, .8, .3, 1)';
const IDLE_MOODS = ['happy', 'happy', 'happy', 'happy', 'calm', 'calm', 'calm', 'wink', 'happy', 'happy', 'calm', 'calm'];
const SLEEP_AFTER_MS = 40000;

const clamp = (value, low, high) => Math.min(Math.max(value, low), high);

export function createMascot(bot) {
  const body = bot.querySelector('.bot-zoom');
  const hop = bot.querySelector('.bot-hop');
  const features = bot.querySelector('.feat');
  const bubble = bot.querySelector('.bot-say');
  const text = bubble.querySelector('.bot-text');
  const chips = bubble.querySelector('.bot-chips');
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const at = { x: 0, y: 0, scale: 1, feat: 1 };
  let mode = 'face';
  let perch = null;
  let line = null;
  let baseMood = 'happy';
  let arriveAt = 0;
  let lastStir = performance.now();
  let moodTimer = 0;
  let sayTimer = 0;
  let settleTimer = 0;
  let lookFrame = 0;

  const guideScale = () => (innerWidth < 640 ? 0.72 : innerHeight < 720 ? 0.95 : 1.15);

  function faceSpot() {
    const x = innerWidth / 2;
    const y = innerHeight * 0.37;
    const scale = Math.max(innerWidth / (VISOR.width - 0.6 * VISOR.radius),
      (2 * Math.max(y, innerHeight - y)) / (VISOR.height - 0.6 * VISOR.radius));
    const feat = Math.min((innerWidth * 0.52) / (FEATURES.width * scale), (innerHeight * 0.3) / (FEATURES.height * scale), 1);
    return { x, y, scale, feat };
  }

  function guideSpot({ el, place }) {
    const box = el.getBoundingClientRect();
    const scale = guideScale();
    const half = BODY.half * scale;
    const up = BODY.up * scale;
    const down = BODY.down * scale;
    const spots = {
      slot: [box.left + half + 2, box.top + box.height / 2 + (up - down) / 2],
      top: [box.left + box.width / 2, box.top - down - 4],
      'top-right': [box.right - half, box.top - down + 6],
      left: [box.left - half - 16, box.top + box.height / 2],
    };
    const [x, y] = spots[place];
    return {
      x: clamp(x, half + 6, innerWidth - half - 6),
      y: clamp(y, up + 6, innerHeight - down - 6),
      scale,
      feat: 1,
    };
  }

  function travel(spot, ms, curve, hopping) {
    const dx = spot.x - at.x;
    const distance = Math.hypot(dx, spot.y - at.y);
    bot.style.setProperty('--travel', `${ms}ms`);
    bot.style.setProperty('--curve', curve);
    bot.style.setProperty('--feat', spot.feat);
    bot.style.setProperty('--half', `${BODY.half * spot.scale}px`);
    bot.style.setProperty('--up', `${BODY.up * spot.scale}px`);
    bot.style.transform = `translate3d(${spot.x}px, ${spot.y}px, 0)`;
    body.style.transform = `scale(${spot.scale})`;
    if (hopping && ms && distance > 30) {
      const lift = clamp(distance * 0.12, 10, 34);
      hop.animate([
        { translate: '0 0', rotate: '0deg' },
        { translate: `0 ${-lift}px`, rotate: `${clamp(dx / 30, -11, 11)}deg`, offset: 0.45 },
        { translate: '0 0', rotate: '0deg' },
      ], { duration: ms, easing: 'ease-in-out' });
    }
    Object.assign(at, spot);
  }

  function layoutBubble() {
    const lead = perch.place === 'slot';
    const edge = at.x + BODY.half * at.scale + 18;
    bubble.dataset.style = lead ? 'lead' : 'chip';
    bubble.toggleAttribute('data-long', text.textContent.length > 120);
    bubble.style.removeProperty('--nudge');
    if (lead) {
      bubble.dataset.side = 'right';
      bubble.style.setProperty('--say-w', `${Math.max(perch.el.getBoundingClientRect().right - edge, 170)}px`);
      return;
    }
    const roomRight = innerWidth - edge - 12;
    const roomLeft = at.x - BODY.half * at.scale - 30;
    const side = roomRight >= 220 ? 'right' : roomLeft >= 220 ? 'left' : 'above';
    const room = { right: roomRight, left: roomLeft, above: innerWidth - 24 }[side];
    bubble.dataset.side = side;
    bubble.style.setProperty('--say-w', `${Math.min(room, 300)}px`);
    if (side === 'above') {
      const halfWidth = bubble.offsetWidth / 2;
      bubble.style.setProperty('--nudge', `${clamp(at.x, halfWidth + 12, innerWidth - halfWidth - 12) - at.x}px`);
    }
  }

  function render() {
    if (!line || mode !== 'guide') return;
    text.textContent = line.content;
    chips.replaceChildren(...line.chips.map((label) => {
      const chip = document.createElement('button');
      chip.type = 'button';
      chip.textContent = label;
      chip.addEventListener('click', () => line.onChip?.(label));
      return chip;
    }));
    layoutBubble();
    bubble.classList.add('on');
  }

  function say(content, { chips: labels = [], onChip, instant = false } = {}) {
    const wasOn = bubble.classList.contains('on');
    line = { content, chips: labels, onChip };
    if (instant && wasOn) {
      render();
      return;
    }
    clearTimeout(sayTimer);
    bubble.classList.remove('on');
    sayTimer = setTimeout(render, Math.max(arriveAt - performance.now(), wasOn ? 150 : 0));
  }

  function hush() {
    line = null;
    clearTimeout(sayTimer);
    bubble.classList.remove('on');
  }

  function setMood(name, ms) {
    clearTimeout(moodTimer);
    moodTimer = 0;
    bot.dataset.mood = name;
    if (ms) moodTimer = setTimeout(() => { moodTimer = 0; bot.dataset.mood = baseMood; }, ms);
    else baseMood = name;
  }

  function react(kind) {
    if (calm.matches) return;
    const inFace = mode === 'face';
    const actor = inFace ? features : hop;
    const px = (n) => `${n / (inFace ? at.scale * at.feat : at.scale)}px`;
    const moves = {
      jump: [[
        { translate: '0 0', scale: '1 1' },
        { translate: `0 ${px(4)}`, scale: '1.08 .9', offset: 0.15 },
        { translate: `0 ${px(-34)}`, scale: '.96 1.06', offset: 0.5 },
        { translate: '0 0', scale: '1.06 .94', offset: 0.85 },
        { translate: '0 0', scale: '1 1' },
      ], 640],
      nod: [[{ rotate: '0deg' }, { rotate: '7deg' }, { rotate: '-3deg' }, { rotate: '0deg' }], 420],
      shake: [[0, -7, 7, -5, 4, 0].map((n) => ({ translate: `${px(n)} 0` })), 460],
      boop: [[{ scale: '1' }, { scale: '.9 .86' }, { scale: '1.06 1.08' }, { scale: '1' }], 400],
      land: [[{ scale: '1 1' }, { scale: '1.07 .93' }, { scale: '1 1' }], 240],
    };
    const [frames, duration] = moves[kind];
    actor.animate(frames, { duration, easing: 'ease-out' });
  }

  function guide(el, { place = 'slot', ...speech } = {}) {
    const fromFace = mode === 'face';
    mode = 'guide';
    perch = { el, place };
    document.body.dataset.mode = 'guide';
    if (fromFace) setMood('calm');
    const spot = guideSpot(perch);
    const distance = Math.hypot(spot.x - at.x, spot.y - at.y);
    const moving = distance > 8 || fromFace;
    const ms = !moving || calm.matches ? 0 : fromFace ? 900 : clamp(260 + distance * 0.55, 320, 720);
    if (moving) bubble.classList.remove('on');
    travel(spot, ms, fromFace ? 'var(--zoom)' : HOP_CURVE, !fromFace);
    arriveAt = performance.now() + ms;
    clearTimeout(settleTimer);
    settleTimer = setTimeout(() => {
      document.body.classList.add('settled');
      if (moving) react('land');
    }, ms);
    if (speech.text !== undefined) say(speech.text, speech);
    else if (line) say(line.content, line);
  }

  function face() {
    mode = 'face';
    perch = null;
    hush();
    clearTimeout(settleTimer);
    document.body.classList.remove('settled');
    document.body.dataset.mode = 'face';
    lastStir = performance.now();
    setMood('happy');
    travel(faceSpot(), calm.matches ? 0 : 900, 'var(--zoom)', false);
  }

  function reposition() {
    if (mode === 'face') travel(faceSpot(), 0, 'var(--zoom)', false);
    else if (perch?.el.isConnected) {
      travel(guideSpot(perch), 0, HOP_CURVE, false);
      if (bubble.classList.contains('on')) layoutBubble();
    }
  }

  function lookAt(x, y) {
    const reach = Math.min(Math.hypot(x - at.x, y - at.y) / 260, 1) * 3.2;
    const angle = Math.atan2(y - at.y, x - at.x);
    bot.style.setProperty('--lx', (Math.cos(angle) * reach).toFixed(2));
    bot.style.setProperty('--ly', (Math.sin(angle) * reach).toFixed(2));
  }

  function glance(el) {
    const box = el.getBoundingClientRect();
    lookAt(box.left + box.width / 2, box.top + box.height / 2);
  }

  function stir(event) {
    if (mode === 'face' && bot.dataset.mood === 'sleep') setMood('wow', 700);
    lastStir = performance.now();
    if (event.type !== 'pointermove' || lookFrame) return;
    lookFrame = requestAnimationFrame(() => {
      lookFrame = 0;
      lookAt(event.clientX, event.clientY);
    });
  }

  function follow() {
    if (mode !== 'guide' || !perch?.el.isConnected || performance.now() < arriveAt) return;
    const spot = guideSpot(perch);
    if (Math.hypot(spot.x - at.x, spot.y - at.y) < 2 && spot.scale === at.scale) return;
    travel(spot, calm.matches ? 0 : 220, HOP_CURVE, false);
    if (bubble.classList.contains('on')) layoutBubble();
  }

  setInterval(() => {
    follow();
    if (mode !== 'face' || moodTimer) return;
    const asleep = performance.now() - lastStir > SLEEP_AFTER_MS;
    const beat = Math.floor(performance.now() / 1500) % IDLE_MOODS.length;
    bot.dataset.mood = asleep ? 'sleep' : IDLE_MOODS[beat];
  }, 300);

  addEventListener('pointermove', stir, { passive: true });
  addEventListener('pointerdown', stir, { passive: true });
  addEventListener('keydown', stir);
  addEventListener('resize', reposition);
  addEventListener('scroll', reposition, { passive: true });
  travel(faceSpot(), 0, 'var(--zoom)', false);

  return {
    face, guide, say, hush, react, reposition, glance,
    mood: setMood,
    talk: (on) => bot.toggleAttribute('data-talk', on),
    get mode() { return mode; },
  };
}
