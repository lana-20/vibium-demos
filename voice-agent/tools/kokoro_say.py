import sys

import numpy as np
import soundfile as sf
from kokoro import KPipeline

output = sys.argv[1]
voice = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else "af_heart"
text = sys.stdin.read().strip()

pipe = KPipeline(lang_code=voice[0], repo_id="hexgrad/Kokoro-82M")
audio = np.concatenate([a for _, _, a in pipe(text, voice=voice)])
sf.write(output, audio, 24000, subtype="PCM_16")
