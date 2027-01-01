"""Single utterance worker. Receive raw PCM on stdin. No files or network."""
import sys
from pathlib import Path

import numpy as np
from pywhispercpp.model import Model

def main():
    model_path = Path(sys.argv[1]).resolve(strict=True)
    language = sys.argv[2]
    if not model_path.is_file() or language not in ("en", "es"):
        return 1
    data = sys.stdin.buffer.read(640001)
    if not 8000 <= len(data) <= 640000 or len(data) % 2:
        return 1
    samples = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768
    if np.max(np.abs(samples)) < 0.004:
        return 1
    model = Model(str(model_path), n_threads=3, language=language,
                  no_context=True, print_realtime=False, print_progress=False)
    segments = model.transcribe(samples)
    sys.stdout.write("".join(segment.text for segment in segments).strip())
    return 0

if __name__ == "__main__":
    sys.exit(main())
