const LOCALES = { de: 'de-CH', fr: 'fr-CH', it: 'it-CH', en: 'en-GB' };

const TUNES = {
  tap: [[520, 0.05]],
  pop: [[660, 0.05], [880, 0.07]],
  star: [[784, 0.07], [1047, 0.07], [1319, 0.14]],
  win: [[523, 0.09], [659, 0.09], [784, 0.09], [1047, 0.26]],
  lose: [[262, 0.12], [196, 0.22]],
  zoom: [[330, 0.06], [494, 0.06], [659, 0.1]],
};

export function createSound() {
  let context = null;
  return {
    on: true,
    play(name) {
      const Audio = window.AudioContext ?? window.webkitAudioContext;
      if (!this.on || !Audio || !TUNES[name]) return;
      context ??= new Audio();
      let at = context.currentTime;
      for (const [pitch, length] of TUNES[name]) {
        const tone = context.createOscillator();
        const gain = context.createGain();
        tone.type = 'triangle';
        tone.frequency.value = pitch;
        gain.gain.setValueAtTime(0.0001, at);
        gain.gain.exponentialRampToValueAtTime(0.09, at + 0.012);
        gain.gain.exponentialRampToValueAtTime(0.0001, at + length);
        tone.connect(gain).connect(context.destination);
        tone.start(at);
        tone.stop(at + length + 0.02);
        at += length * 0.8;
      }
    },
  };
}

const FIRST_WORD_MS = 10000;
const PAUSE_MS = 3000;
const REOPEN_MS = 250;
const REOPENS = 30;
const BLOCKED = new Set(['not-allowed', 'service-not-allowed', 'audio-capture']);
const CLIPS = 80;
const SPOKEN_MAX = 400;
const PATIENCE_MS = 2500;
const late = (ms) => new Promise((resolve) => { setTimeout(resolve, ms, null); });

export function createListener({ onInterim, onFinal, onState, onBlocked }) {
  const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition;
  let session = null;
  let quiet = 0;
  return {
    supported: Boolean(Recognition),
    get active() { return session !== null; },
    start(lang) {
      if (!Recognition || session) return false;
      const run = { ear: null, done: false, kept: '', heard: '', fault: '', opened: 0 };
      const close = () => {
        clearTimeout(quiet);
        session = null;
        const blocked = BLOCKED.has(run.fault);
        onState(false, run.heard !== '' && !blocked);
        if (blocked) onBlocked(run.fault);
        else if (run.heard) onFinal(run.heard);
      };
      const wait = (ms) => {
        clearTimeout(quiet);
        quiet = setTimeout(run.stop, ms);
      };
      const open = () => {
        if (run.done) return close();
        const ear = new Recognition();
        ear.lang = LOCALES[lang];
        ear.continuous = true;
        ear.interimResults = true;
        ear.onresult = (event) => {
          const now = [...event.results].map((result) => result[0].transcript).join(' ').trim();
          if (!now) return;
          run.heard = `${run.kept} ${now}`.trim();
          onInterim(run.heard);
          if (!run.done) wait(PAUSE_MS);
        };
        ear.onerror = (event) => { run.fault = event.error; };
        ear.onend = () => {
          run.ear = null;
          run.kept = run.heard;
          run.opened += 1;
          if (run.done || BLOCKED.has(run.fault) || run.opened > REOPENS) return close();
          return setTimeout(open, REOPEN_MS);
        };
        run.ear = ear;
        return ear.start();
      };
      run.stop = () => {
        run.done = true;
        run.ear?.stop();
      };
      session = run;
      open();
      wait(FIRST_WORD_MS);
      onState(true);
      return true;
    },
    stop() { session?.stop(); },
  };
}

export function createSpeaker({ onTalk }) {
  const synth = window.speechSynthesis;
  const player = new Audio();
  const clips = new Map();
  let voiced = [];
  let turn = 0;
  let quiet = 0;
  const talk = (on, text = '') => {
    clearTimeout(quiet);
    onTalk(on);
    if (on) quiet = setTimeout(() => onTalk(false), 1200 + text.length * 90);
  };

  async function clip(text, lang) {
    const key = `${lang}|${text}`;
    if (!clips.has(key)) {
      const response = await fetch('/api/tts', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text, language: lang }),
      });
      if (!response.ok) throw new Error('no voice');
      if (clips.size >= CLIPS) {
        const [oldest, url] = clips.entries().next().value;
        URL.revokeObjectURL(url);
        clips.delete(oldest);
      }
      clips.set(key, URL.createObjectURL(await response.blob()));
    }
    return clips.get(key);
  }

  function browserVoice(text, lang) {
    if (!synth) return;
    const line = new SpeechSynthesisUtterance(text);
    line.lang = LOCALES[lang];
    line.onstart = () => talk(true, text);
    line.onend = () => talk(false);
    line.onerror = () => talk(false);
    synth.speak(line);
  }

  function silence() {
    turn += 1;
    player.pause();
    synth?.cancel();
    talk(false);
  }

  player.addEventListener('ended', () => talk(false));
  fetch('/api/tts').then((response) => response.json()).then((ready) => { voiced = ready.languages ?? []; }).catch(() => {});

  return {
    on: true,
    async say(text, lang) {
      silence();
      if (!this.on || !text) return;
      const mine = turn;
      if (voiced.includes(lang) && text.length <= SPOKEN_MAX) {
        const src = await Promise.race([clip(text, lang).catch(() => null), late(PATIENCE_MS)]);
        if (mine !== turn) return;
        if (src) {
          player.src = src;
          const playing = await player.play().then(() => true, () => false);
          if (mine !== turn) return;
          if (playing) {
            talk(true, text);
            return;
          }
        }
      }
      browserVoice(text, lang);
    },
    hush: silence,
  };
}
