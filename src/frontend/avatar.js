import { avatarQuery, bareDraft } from './core.js';

const SCALE = 4;
const SHRINK = 4;
const HEAD_WIDTH = 111 * SCALE;
const HEAD_SHARE = 0.48;
const HEAD_TOP = 0.27;
const MATCH = { top: 0.4, bottom: 0.92, left: 0.22, right: 0.78, step: 2, cap: 40 };

async function loadImage(src) {
  const image = new Image();
  image.src = src;
  await image.decode();
  return image;
}

function pixels(image) {
  const width = Math.round(image.naturalWidth / SHRINK);
  const height = Math.round(image.naturalHeight / SHRINK);
  const canvas = Object.assign(document.createElement('canvas'), { width, height });
  const context = canvas.getContext('2d', { willReadFrequently: true });
  context.drawImage(image, 0, 0, width, height);
  return { width, height, data: context.getImageData(0, 0, width, height).data };
}

function locateHead(full, bare) {
  const y0 = Math.floor(bare.height * MATCH.top);
  const y1 = Math.floor(bare.height * MATCH.bottom);
  const x0 = Math.floor(bare.width * MATCH.left);
  const x1 = Math.floor(bare.width * MATCH.right);
  let best = Infinity;
  let found = { x: Math.max(0, (full.width - bare.width) >> 1), y: Math.max(0, full.height - bare.height) };
  for (let oy = 0; oy <= full.height - bare.height; oy += 1) {
    for (let ox = 0; ox <= full.width - bare.width; ox += 1) {
      let sum = 0;
      for (let y = y0; y < y1 && sum < best; y += MATCH.step) {
        for (let x = x0; x < x1; x += MATCH.step) {
          const i = ((y + oy) * full.width + x + ox) * 4;
          const j = (y * bare.width + x) * 4;
          const gap = full.data[i + 3] < 128 ? MATCH.cap : Math.abs(full.data[i] - bare.data[j])
            + Math.abs(full.data[i + 1] - bare.data[j + 1]) + Math.abs(full.data[i + 2] - bare.data[j + 2]);
          sum += Math.min(gap, MATCH.cap);
        }
      }
      if (sum < best) {
        best = sum;
        found = { x: ox, y: oy };
      }
    }
  }
  return found;
}

export function createAvatar(box, { options, onStatus }) {
  const tilt = box.querySelector('.tilt');
  const react = box.querySelector('.react');
  const layers = [...box.querySelectorAll('.av')];
  const confetti = box.querySelector('.confetti');
  const scene = box.querySelector('.scene');
  const scarf = box.querySelector('.scarf');
  const heads = new Map();
  let front = 0;
  let request = 0;

  const url = (draft) => `/avatar?${avatarQuery(draft, options, SCALE)}`;

  function bareHead(draft) {
    const src = url(bareDraft(draft));
    if (!heads.has(src)) {
      const head = loadImage(src).then((image) => ({ image, pixels: pixels(image) }));
      head.catch(() => heads.delete(src));
      heads.set(src, head);
    }
    return heads.get(src);
  }

  function place(layer, image, head, offset) {
    const unit = HEAD_SHARE / HEAD_WIDTH;
    const left = 0.5 - (head.image.naturalWidth * unit) / 2 - offset.x * SHRINK * unit;
    const top = HEAD_TOP - offset.y * SHRINK * unit;
    layer.style.width = `${image.naturalWidth * unit * 100}%`;
    layer.style.left = `${left * 100}%`;
    layer.style.top = `${top * 100}%`;
  }

  function play(name) {
    react.classList.remove('pop', 'happy', 'shake');
    void react.offsetWidth;
    react.classList.add(name);
  }

  function dress(draft) {
    const picked = options.layers.background?.options.find((option) => option.id === draft.background);
    const worn = options.layers.scarf?.options.find((option) => option.id === draft.scarf);
    scene.classList.toggle('on', Boolean(picked));
    scene.style.backgroundImage = picked ? `url("${picked.image}")` : 'none';
    scarf.classList.toggle('on', Boolean(worn));
    if (worn) scarf.style.setProperty('--c', worn.hex);
  }

  function clear() {
    request += 1;
    for (const layer of layers) {
      layer.classList.remove('on');
      layer.removeAttribute('src');
    }
    dress({});
  }

  async function show(draft, { quiet = false } = {}) {
    const mine = ++request;
    dress(draft);
    try {
      const [image, head] = await Promise.all([loadImage(url(draft)), bareHead(draft)]);
      if (mine !== request) return;
      const back = layers[1 - front];
      back.src = image.src;
      await back.decode();
      if (mine !== request) return;
      place(back, image, head, locateHead(pixels(image), head.pixels));
      back.classList.add('on');
      layers[front].classList.remove('on');
      front = 1 - front;
      if (!quiet) play('pop');
      onStatus(true);
    } catch {
      if (mine === request) onStatus(false);
    }
  }

  function celebrate() {
    play('happy');
    const colours = Object.values(options.colours).map((colour) => colour.hex);
    for (let i = 0; i < 40; i += 1) {
      const piece = document.createElement('i');
      piece.style.background = colours[i % colours.length];
      confetti.append(piece);
      const dx = Math.random() * 300 - 150;
      const dy = -20 - Math.random() * 220;
      piece.animate([
        { transform: 'translate(0, 0) rotate(0deg)', opacity: 1 },
        { transform: `translate(${dx}px, ${dy}px) rotate(540deg)`, opacity: 0 },
      ], { duration: 1100, easing: 'cubic-bezier(.2, .7, .3, 1)' }).finished.then(() => piece.remove());
    }
  }

  box.addEventListener('pointermove', (event) => {
    const area = box.getBoundingClientRect();
    const x = (event.clientX - area.left) / area.width - 0.5;
    const y = (event.clientY - area.top) / area.height - 0.5;
    tilt.style.transform = `rotateY(${x * 18}deg) rotateX(${-y * 12}deg)`;
  });
  box.addEventListener('pointerleave', () => { tilt.style.transform = ''; });

  return { show, clear, celebrate, shake: () => play('shake'), tileUrl: (draft) => `/avatar?${avatarQuery(draft, options, 2)}` };
}
