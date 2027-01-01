// The audio context resamples the microphone to 16 kHz. Emit 20 ms blocks.
class PCM extends AudioWorkletProcessor {
  constructor() {
    super();
    this.frame = new DataView(new ArrayBuffer(640));
    this.offset = 0;
  }
  process(inputs) {
    const audio = inputs[0]?.[0];
    if (!audio) return true;
    for (const sample of audio) {
      this.frame.setInt16(this.offset, Math.round(Math.max(-1,Math.min(1,sample))*32767), true);
      this.offset += 2;
      if (this.offset === 640) {
        this.port.postMessage(this.frame.buffer);
        this.offset = 0;
      }
    }
    return true;
  }
}
registerProcessor('pcm', PCM);
