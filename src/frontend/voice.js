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

export function createListener({ onInterim, onFinal, onState }) {
  const Recognition = window.SpeechRecognition ?? window.webkitSpeechRecognition;
  let session = null;
  return {
    supported: Boolean(Recognition),
    get active() { return session !== null; },
    start(lang) {
      if (!Recognition || session) return false;
      let heard = '';
      session = new Recognition();
      session.lang = LOCALES[lang];
      session.interimResults = true;
      session.onresult = (event) => {
        const parts = [...event.results].map((result) => result[0].transcript);
        heard = parts.join(' ').trim();
        onInterim(heard);
      };
      session.onerror = () => { heard = ''; };
      session.onend = () => {
        session = null;
        onState(false, heard !== '');
        if (heard) onFinal(heard);
      };
      session.start();
      onState(true);
      return true;
    },
    stop() { session?.stop(); },
  };
}

export function createSpeaker({ onTalk }) {
  const synth = window.speechSynthesis;
  let quiet = 0;
  const talk = (on, text = '') => {
    clearTimeout(quiet);
    onTalk(on);
    if (on) quiet = setTimeout(() => onTalk(false), 1200 + text.length * 90);
  };
  return {
    on: true,
    say(text, lang) {
      if (!synth || !this.on || !text) return;
      synth.cancel();
      const line = new SpeechSynthesisUtterance(text);
      line.lang = LOCALES[lang];
      line.onstart = () => talk(true, text);
      line.onend = () => talk(false);
      line.onerror = () => talk(false);
      synth.speak(line);
    },
    hush() {
      synth?.cancel();
      talk(false);
    },
  };
}
