import type { SoundEvent3D } from './types';

class CourtAudio3D {
  private ctx: AudioContext | null = null;
  muted = false;

  unlock(): void {
    if (this.muted || typeof window === 'undefined') return;
    if (!this.ctx) {
      const Ctx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (Ctx) this.ctx = new Ctx();
    }
    if (this.ctx && this.ctx.state === 'suspended') {
      this.ctx.resume().catch(() => {});
    }
  }

  playEvents(events: SoundEvent3D[]): void {
    if (this.muted || events.length === 0 || !this.ctx || this.ctx.state !== 'running') return;
    for (const ev of events) {
      this.playOne(ev);
    }
  }

  private playOne(ev: SoundEvent3D): void {
    if (!this.ctx) return;
    const now = this.ctx.currentTime;
    const vol = Math.min(1, ev.intensity ?? 1);

    switch (ev.type) {
      case 'bounce': {
        const o = this.ctx.createOscillator();
        const g = this.ctx.createGain();
        o.type = 'sine';
        o.frequency.setValueAtTime(142, now);
        o.frequency.exponentialRampToValueAtTime(48, now + 0.085);
        g.gain.setValueAtTime(0.085 * vol, now);
        g.gain.exponentialRampToValueAtTime(0.001, now + 0.095);
        o.connect(g);
        g.connect(this.ctx.destination);
        o.start(now);
        o.stop(now + 0.1);
        break;
      }
      case 'pass': {
        this.noiseBurst(now, 0.055, 920, 0.075 * vol);
        break;
      }
      case 'squeak':
      case 'crossover': {
        const o = this.ctx.createOscillator();
        const g = this.ctx.createGain();
        o.type = 'triangle';
        o.frequency.setValueAtTime(ev.type === 'crossover' ? 2150 : 1850, now);
        o.frequency.exponentialRampToValueAtTime(2650, now + 0.055);
        g.gain.setValueAtTime(0.028 * vol, now);
        g.gain.exponentialRampToValueAtTime(0.001, now + 0.07);
        o.connect(g);
        g.connect(this.ctx.destination);
        o.start(now);
        o.stop(now + 0.08);
        break;
      }
      case 'swish': {
        this.noiseBurst(now, 0.22, 3200, 0.15 * vol);
        break;
      }
      case 'chain_swish': {
        // Unmistakable metallic outdoor chain-link net rattle at Campbell Park!
        this.noiseBurst(now, 0.18, 5400, 0.13 * vol);
        [1880, 2680, 3620, 4410].forEach((f, i) => {
          if (!this.ctx) return;
          const o = this.ctx.createOscillator();
          const g = this.ctx.createGain();
          o.type = 'square';
          o.frequency.setValueAtTime(f, now + i * 0.024);
          g.gain.setValueAtTime(0.019 * vol, now + i * 0.024);
          g.gain.exponentialRampToValueAtTime(0.001, now + 0.15 + i * 0.024);
          o.connect(g);
          g.connect(this.ctx.destination);
          o.start(now + i * 0.024);
          o.stop(now + 0.19 + i * 0.024);
        });
        break;
      }
      case 'rim': {
        const o = this.ctx.createOscillator();
        const g = this.ctx.createGain();
        o.type = 'triangle';
        o.frequency.setValueAtTime(340, now);
        o.frequency.exponentialRampToValueAtTime(108, now + 0.14);
        g.gain.setValueAtTime(0.14 * vol, now);
        g.gain.exponentialRampToValueAtTime(0.001, now + 0.16);
        o.connect(g);
        g.connect(this.ctx.destination);
        o.start(now);
        o.stop(now + 0.18);
        break;
      }
      case 'backboard': {
        const o = this.ctx.createOscillator();
        const g = this.ctx.createGain();
        o.type = 'sine';
        o.frequency.setValueAtTime(115, now);
        o.frequency.exponentialRampToValueAtTime(42, now + 0.11);
        g.gain.setValueAtTime(0.12 * vol, now);
        g.gain.exponentialRampToValueAtTime(0.001, now + 0.12);
        o.connect(g);
        g.connect(this.ctx.destination);
        o.start(now);
        o.stop(now + 0.14);
        break;
      }
      case 'block': {
        this.noiseBurst(now, 0.09, 1400, 0.18 * vol);
        const o = this.ctx.createOscillator();
        const g = this.ctx.createGain();
        o.type = 'sawtooth';
        o.frequency.setValueAtTime(220, now);
        o.frequency.exponentialRampToValueAtTime(65, now + 0.1);
        g.gain.setValueAtTime(0.12 * vol, now);
        g.gain.exponentialRampToValueAtTime(0.001, now + 0.12);
        o.connect(g);
        g.connect(this.ctx.destination);
        o.start(now);
        o.stop(now + 0.14);
        break;
      }
      case 'steal': {
        this.noiseBurst(now, 0.06, 2600, 0.12 * vol);
        break;
      }
      case 'green': {
        [660, 880, 1175].forEach((f, i) => {
          if (!this.ctx) return;
          const o = this.ctx.createOscillator();
          const g = this.ctx.createGain();
          o.type = 'sine';
          o.frequency.setValueAtTime(f, now + i * 0.042);
          g.gain.setValueAtTime(0.085, now + i * 0.042);
          g.gain.exponentialRampToValueAtTime(0.001, now + i * 0.042 + 0.17);
          o.connect(g);
          g.connect(this.ctx.destination);
          o.start(now + i * 0.042);
          o.stop(now + i * 0.042 + 0.19);
        });
        break;
      }
      case 'buzzer': {
        const o = this.ctx.createOscillator();
        const g = this.ctx.createGain();
        o.type = 'sawtooth';
        o.frequency.setValueAtTime(140, now);
        g.gain.setValueAtTime(0.11, now);
        g.gain.exponentialRampToValueAtTime(0.001, now + 0.5);
        o.connect(g);
        g.connect(this.ctx.destination);
        o.start(now);
        o.stop(now + 0.55);
        break;
      }
      case 'whistle': {
        // Pea-whistle trill (dual tone + 36 Hz FM pea warble)
        const lfo = this.ctx.createOscillator();
        const lfoGain = this.ctx.createGain();
        lfo.frequency.setValueAtTime(36, now);
        lfoGain.gain.setValueAtTime(65, now);
        lfo.connect(lfoGain);

        const g = this.ctx.createGain();
        g.gain.setValueAtTime(0.001, now);
        g.gain.linearRampToValueAtTime(0.11 * vol, now + 0.015);
        g.gain.setValueAtTime(0.095 * vol, now + 0.19);
        g.gain.exponentialRampToValueAtTime(0.001, now + 0.27);
        g.connect(this.ctx.destination);

        [2780, 2930].forEach((freq, idx) => {
          if (!this.ctx) return;
          const o = this.ctx.createOscillator();
          o.type = idx === 0 ? 'sine' : 'triangle';
          o.frequency.setValueAtTime(freq, now);
          lfoGain.connect(o.frequency);
          o.connect(g);
          o.start(now);
          o.stop(now + 0.28);
        });
        lfo.start(now);
        lfo.stop(now + 0.28);
        break;
      }
      case 'vocal_oof': {
        // Soft chest thump + synthesized "OOF!" dual-formant vowel + subtle breath "f" tail
        const thump = this.ctx.createOscillator();
        const tg = this.ctx.createGain();
        thump.type = 'sine';
        thump.frequency.setValueAtTime(95, now);
        thump.frequency.exponentialRampToValueAtTime(42, now + 0.10);
        tg.gain.setValueAtTime(0.15 * vol, now);
        tg.gain.exponentialRampToValueAtTime(0.001, now + 0.11);
        thump.connect(tg);
        tg.connect(this.ctx.destination);
        thump.start(now);
        thump.stop(now + 0.12);

        this.playFormantVoice(now + 0.01, 0.24, 155, 90, 360, 820, 6.5, 0.22 * vol);
        this.noiseBurst(now + 0.18, 0.065, 3800, 0.055 * vol);
        break;
      }
      case 'vocal_ah': {
        // Synthesized "AH!" open-vowel dual-formant exclamation
        this.playFormantVoice(now, 0.26, 235, 160, 760, 1220, 5.5, 0.20 * vol, 270);
        break;
      }
      case 'foul_knockdown': {
        // Heavy Kevin / Omar truck-stick body slam + asphalt impact + deep groan!
        const sub = this.ctx.createOscillator();
        const sg = this.ctx.createGain();
        sub.type = 'sine';
        sub.frequency.setValueAtTime(130, now);
        sub.frequency.exponentialRampToValueAtTime(32, now + 0.34);
        sg.gain.setValueAtTime(0.30 * vol, now);
        sg.gain.exponentialRampToValueAtTime(0.001, now + 0.36);
        sub.connect(sg);
        sg.connect(this.ctx.destination);
        sub.start(now);
        sub.stop(now + 0.38);

        this.noiseBurst(now, 0.16, 480, 0.24 * vol);
        this.playFormantVoice(now + 0.05, 0.40, 125, 66, 340, 760, 6.0, 0.24 * vol);
        break;
      }
    }
  }

  private playFormantVoice(
    start: number,
    duration: number,
    pitchStart: number,
    pitchEnd: number,
    f1Freq: number,
    f2Freq: number,
    q: number,
    gainPeak: number,
    pitchMid?: number
  ): void {
    if (!this.ctx) return;
    const osc = this.ctx.createOscillator();
    osc.type = 'sawtooth';
    osc.frequency.setValueAtTime(pitchStart, start);
    if (pitchMid !== undefined) {
      osc.frequency.linearRampToValueAtTime(pitchMid, start + duration * 0.28);
    }
    osc.frequency.exponentialRampToValueAtTime(Math.max(40, pitchEnd), start + duration);

    const env = this.ctx.createGain();
    env.gain.setValueAtTime(0.001, start);
    env.gain.linearRampToValueAtTime(gainPeak, start + 0.025);
    env.gain.exponentialRampToValueAtTime(0.001, start + duration);

    const mix = this.ctx.createGain();
    mix.gain.setValueAtTime(1.0, start);
    mix.connect(env);
    env.connect(this.ctx.destination);

    [
      { f: f1Freq, g: 1.0, q },
      { f: f2Freq, g: 0.55, q: q + 0.5 },
    ].forEach(({ f, g, q: fq }) => {
      if (!this.ctx) return;
      const bp = this.ctx.createBiquadFilter();
      bp.type = 'bandpass';
      bp.frequency.setValueAtTime(f, start);
      bp.Q.setValueAtTime(fq, start);
      const fg = this.ctx.createGain();
      fg.gain.setValueAtTime(g, start);
      osc.connect(bp);
      bp.connect(fg);
      fg.connect(mix);
    });

    osc.start(start);
    osc.stop(start + duration + 0.02);
  }

  private noiseBurst(now: number, duration: number, freq: number, vol: number): void {
    if (!this.ctx) return;
    const len = Math.floor(this.ctx.sampleRate * duration);
    const buf = this.ctx.createBuffer(1, len, this.ctx.sampleRate);
    const data = buf.getChannelData(0);
    for (let i = 0; i < len; i++) data[i] = Math.random() * 2 - 1;
    const src = this.ctx.createBufferSource();
    src.buffer = buf;
    const filter = this.ctx.createBiquadFilter();
    filter.type = 'bandpass';
    filter.frequency.setValueAtTime(freq, now);
    filter.Q.setValueAtTime(1.15, now);
    const g = this.ctx.createGain();
    g.gain.setValueAtTime(vol, now);
    g.gain.exponentialRampToValueAtTime(0.001, now + duration);
    src.connect(filter);
    filter.connect(g);
    g.connect(this.ctx.destination);
    src.start(now);
    src.stop(now + duration);
  }
}

export const courtAudio3D = new CourtAudio3D();
