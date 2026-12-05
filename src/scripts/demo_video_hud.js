(() => {
  const note = (...parts) => window.__note?.(...parts);

  const makeUrl = URL.createObjectURL.bind(URL);
  URL.createObjectURL = (blob) => {
    const url = makeUrl(blob);
    if (String(blob.type).startsWith('audio')) {
      const reader = new FileReader();
      reader.onload = () => window.__clip?.(url, reader.result.split(',')[1]);
      reader.readAsDataURL(blob);
    }
    return url;
  };

  const RealAudio = window.Audio;
  window.Audio = function Audio(...args) {
    const player = new RealAudio(...args);
    for (const kind of ['playing', 'pause', 'ended']) {
      player.addEventListener(kind, () => note(kind, player.currentSrc, Date.now(), player.currentTime));
    }
    return player;
  };

  if (window.speechSynthesis) {
    const speak = window.speechSynthesis.speak.bind(window.speechSynthesis);
    window.speechSynthesis.speak = (line) => {
      note('fallback', line.text, Date.now(), 0);
      return speak(line);
    };
  }

  if (window.OscillatorNode) {
    const start = OscillatorNode.prototype.start;
    const stop = OscillatorNode.prototype.stop;
    OscillatorNode.prototype.start = function startTone(at = 0) {
      this.hudAt = at;
      return start.call(this, at);
    };
    OscillatorNode.prototype.stop = function stopTone(at = 0) {
      const wall = Date.now() + (this.hudAt - this.context.currentTime) * 1000;
      note('tone', String(this.frequency.value), wall, at - this.hudAt - 0.02);
      return stop.call(this, at);
    };
  }

  const STYLE = `
    #hud, #hud * { box-sizing: border-box; }
    #hudCaption {
      position: fixed; left: 50%; top: 16px; z-index: 2147483000; translate: -50% 0;
      max-width: 600px; padding: 10px 22px; border-radius: 999px;
      background: #2c6bed; color: #fff; font-size: 17px; font-weight: 600; line-height: 1.3;
      box-shadow: 0 6px 18px rgb(11 26 71 / .28);
      text-align: center; white-space: nowrap; pointer-events: none;
      opacity: 0; transition: opacity .35s ease;
    }
    #hudCaption.on { opacity: 1; }
    #hudCard {
      position: fixed; inset: 0; z-index: 2147483100; display: grid; place-content: center; gap: 22px;
      padding: 0 12%; background: #0b1a47; color: #fff; text-align: center; pointer-events: none;
      transition: opacity .6s ease;
    }
    #hudCard.off { opacity: 0; }
    #hudCard h1 { margin: 0; font-size: 76px; font-weight: 750; letter-spacing: -.02em; line-height: 1; }
    #hudCard p { margin: 0; font-size: 27px; font-weight: 500; line-height: 1.35; color: #c9d8ff; }
    #hudLines { display: grid; gap: 10px; }
    #hudCard h1, #hudCard p { transition: opacity .5s ease; }
    #hudCard.blank h1, #hudCard.blank p { opacity: 0; }
    #hudCursor {
      position: fixed; left: 0; top: 0; z-index: 2147483300; width: 26px; height: 26px;
      margin: -3px 0 0 -5px; pointer-events: none; filter: drop-shadow(0 2px 3px rgb(11 26 71 / .35));
      translate: 640px 360px; transition: opacity .3s ease;
    }
    #hudCard:not(.off) ~ #hudCursor { opacity: 0; }
    .hudRing {
      position: fixed; z-index: 2147483250; width: 44px; height: 44px; margin: -22px 0 0 -22px;
      border-radius: 50%; border: 3px solid #2c6bed; pointer-events: none;
      animation: hudRing .5s ease-out forwards;
    }
    @keyframes hudRing { from { scale: .3; opacity: .9; } to { scale: 1.2; opacity: 0; } }
  `;

  addEventListener('DOMContentLoaded', () => {
    const hud = document.createElement('div');
    hud.id = 'hud';
    hud.setAttribute('aria-hidden', 'true');
    hud.innerHTML = `<style>${STYLE}</style>
      <div id="hudCaption"></div>
      <div id="hudCard" class="blank"><h1></h1><div id="hudLines"></div></div>
      <svg id="hudCursor" viewBox="0 0 24 24"><path d="M5 2.5l14.5 8.6-6.6 1.5-3.6 6.2z" fill="#0b1a47" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>`;
    document.body.append(hud);
    document.querySelector('#typed')?.setAttribute('spellcheck', 'false');
    const cursor = hud.querySelector('#hudCursor');
    const caption = hud.querySelector('#hudCaption');
    const card = hud.querySelector('#hudCard');
    let swap = 0;

    document.addEventListener('mousemove', (event) => {
      cursor.style.translate = `${event.clientX}px ${event.clientY}px`;
    }, true);
    document.addEventListener('mousedown', (event) => {
      const ring = document.createElement('i');
      ring.className = 'hudRing';
      ring.style.left = `${event.clientX}px`;
      ring.style.top = `${event.clientY}px`;
      hud.append(ring);
      setTimeout(() => ring.remove(), 600);
    }, true);

    window.__hud = {
      caption(words) {
        clearTimeout(swap);
        caption.classList.remove('on');
        if (!words) return;
        swap = setTimeout(() => {
          caption.textContent = words;
          caption.classList.add('on');
        }, 360);
      },
      card(title, lines) {
        if (title === null) {
          card.classList.add('off');
          return;
        }
        card.querySelector('h1').textContent = title;
        card.querySelector('#hudLines').replaceChildren(...lines.map((line) => {
          const p = document.createElement('p');
          p.textContent = line;
          return p;
        }));
        card.classList.remove('off');
        requestAnimationFrame(() => card.classList.remove('blank'));
      },
    };
  });
})();
