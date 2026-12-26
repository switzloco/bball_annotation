import type { SoundEvent } from '../engine/types';

class CourtAudioSynth {
  private ctx: AudioContext | null = null;
  muted = false;

  unlock(): void {
    if (this.muted || typeof window === 'undefined') return;
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (AudioCtx) {
        this.ctx = new AudioCtx();
      }
    }
    if (this.ctx && this.ctx.state === 'suspended') {
      this.ctx.resume().catch(() => {});
    }
  }

  playEvents(events: SoundEvent[]): void {
    if (this.muted || events.length === 0 || !this.ctx || this.ctx.state !== 'running') return;
    for (const ev of events) {
      this.playOne(ev);
    }
  }

  private playOne(ev: SoundEvent): void {
    if (!this.ctx) return;
    const now = this.ctx.currentTime;
    const vol = Math.min(1, ev.intensity ?? 1);

    switch (ev.type) {
      case 'bounce': {
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(145, now);
        osc.frequency.exponentialRampToValueAtTime(52, now + 0.085);
        gain.gain.setValueAtTime(0.08 * vol, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.09);
        osc.connect(gain);
        gain.connect(this.ctx.destination);
        osc.start(now);
        osc.stop(now + 0.095);
        break;
      }
      case 'pass': {
        this.playNoiseBurst(now, 0.055, 950, 0.07 * vol);
        break;
      }
      case 'squeak':
      case 'crossover': {
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();
        osc.type = 'triangle';
        osc.frequency.setValueAtTime(ev.type === 'crossover' ? 2100 : 1850, now);
        osc.frequency.exponentialRampToValueAtTime(2600, now + 0.06);
        gain.gain.setValueAtTime(0.03 * vol, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.07);
        osc.connect(gain);
        gain.connect(this.ctx.destination);
        osc.start(now);
        osc.stop(now + 0.08);
        break;
      }
      case 'swish': {
        this.playNoiseBurst(now, 0.22, 3200, 0.14 * vol);
        break;
      }
      case 'chain_swish': {
        // Metallic chain-link Campbell Park swish!
        this.playNoiseBurst(now, 0.18, 5200, 0.13 * vol);
        [1850, 2640, 3520].forEach((f, idx) => {
          if (!this.ctx) return;
          const o = this.ctx.createOscillator();
          const g = this.ctx.createGain();
          o.type = 'square';
          o.frequency.setValueAtTime(f, now + idx * 0.028);
          g.gain.setValueAtTime(0.018 * vol, now + idx * 0.028);
          g.gain.exponentialRampToValueAtTime(0.001, now + 0.14 + idx * 0.028);
          o.connect(g);
          g.connect(this.ctx.destination);
          o.start(now + idx * 0.028);
          o.stop(now + 0.18 + idx * 0.028);
        });
        break;
      }
      case 'rim': {
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();
        osc.type = 'triangle';
        osc.frequency.setValueAtTime(320, now);
        osc.frequency.exponentialRampToValueAtTime(110, now + 0.14);
        gain.gain.setValueAtTime(0.14 * vol, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.16);
        osc.connect(gain);
        gain.connect(this.ctx.destination);
        osc.start(now);
        osc.stop(now + 0.18);
        break;
      }
      case 'green': {
        [660, 880, 1175].forEach((freq, i) => {
          if (!this.ctx) return;
          const o = this.ctx.createOscillator();
          const g = this.ctx.createGain();
          o.type = 'sine';
          o.frequency.setValueAtTime(freq, now + i * 0.045);
          g.gain.setValueAtTime(0.09, now + i * 0.045);
          g.gain.exponentialRampToValueAtTime(0.001, now + i * 0.045 + 0.18);
          o.connect(g);
          g.connect(this.ctx.destination);
          o.start(now + i * 0.045);
          o.stop(now + i * 0.045 + 0.2);
        });
        break;
      }
      case 'buzzer': {
        const osc = this.ctx.createOscillator();
        const gain = this.ctx.createGain();
        osc.type = 'sawtooth';
        osc.frequency.setValueAtTime(140, now);
        gain.gain.setValueAtTime(0.12, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.55);
        osc.connect(gain);
        gain.connect(this.ctx.destination);
        osc.start(now);
        osc.stop(now + 0.58);
        break;
      }
    }
  }

  private playNoiseBurst(now: number, duration: number, freq: number, volume: number): void {
    if (!this.ctx) return;
    const bufferSize = Math.floor(this.ctx.sampleRate * duration);
    const buffer = this.ctx.createBuffer(1, bufferSize, this.ctx.sampleRate);
    const data = buffer.getChannelData(0);
    for (let i = 0; i < bufferSize; i++) {
      data[i] = Math.random() * 2 - 1;
    }
    const noise = this.ctx.createBufferSource();
    noise.buffer = buffer;

    const filter = this.ctx.createBiquadFilter();
    filter.type = 'bandpass';
    filter.frequency.setValueAtTime(freq, now);
    filter.Q.setValueAtTime(1.1, now);

    const gain = this.ctx.createGain();
    gain.gain.setValueAtTime(volume, now);
    gain.gain.exponentialRampToValueAtTime(0.001, now + duration);

    noise.connect(filter);
    filter.connect(gain);
    gain.connect(this.ctx.destination);
    noise.start(now);
    noise.stop(now + duration);
  }
}

export const courtAudio = new CourtAudioSynth();
