# Can your test hear your voice agent?

Juniper is a voice barista: a web page you order coffee from by talking.
Most tests of an agent like this read the screen. This demo tests what it
**says**, with Vibium's `say` and `listen`:

- `vibium say "<text>"` speaks into the page's microphone.
- `vibium listen` hears what the page plays, and returns the words and the
  reply latency.

Every command and output below was run as shown, on Vibium built from
`main` (`8a960fc`, v26.11.16), in Firefox, on macOS.

## Watch it

[The video](https://github.com/lana-20/vibium-demos/releases/tag/voice-agent-video):
3 min 39 s, 1920x1080, narrated, with captions (`juniper-say-listen.srt`).
Each scene is Vibium's own recording of the run, with the browser on the
left and, on the right, each command `run.sh` sent and what it answered, at
the second it happened. [`video/build.py`](video/build.py) builds it from
the cards ([`video/cards.html`](video/cards.html)), the script
([`video/voiceover.md`](video/voiceover.md)) and
[`evidence/record/`](evidence/record/).

## Talk to Juniper

Juniper is live at
[lana-20.github.io/vibium-demos/voice-agent/site/](https://lana-20.github.io/vibium-demos/voice-agent/site/).
Press **Start talking** and allow the microphone. The first load downloads
Whisper tiny (about 40 MB) to your browser. Your speech stays on your
device.

## Why you hear only Juniper

If you watch a run live, you hear Juniper's replies but never the
customer. That is by design, not a broken microphone.

- `vibium say` does not play through your speakers. Vibium gives the page a
  virtual microphone: a private audio context whose only output is the
  stream the page gets from `getUserMedia`. The agent hears the customer.
  Nothing reaches your speakers.
- Juniper plays its replies through an ordinary audio context to the
  speakers. That is what you hear, and what `listen` captures.

The page MUST NOT play the microphone back to the speakers to "fix" this.
`listen` captures everything the page sends to its speakers, so the
customer's voice would land in the agent's captured reply.

The recording keeps both. Each `say` clip is saved in the recording's zip
under `audio/`, with when it played. [`tools/mix.py`](tools/mix.py) mixes
them back in, which is why the video has both voices.

## Four scenes

From [`record.sh`](record.sh)'s run of [`run.sh`](run.sh), [`evidence/record/transcript.txt`](evidence/record/transcript.txt):

```
## 1. The happy path
$ vibium go http://127.0.0.1:8765/
$ vibium click [data-testid=talk]
  Clicked element: [data-testid=talk]
$ vibium listen --json
  heard: Hi, welcome to Juniper. What can I get you?
  check greeting heard                               pass (ok)
$ vibium say Hi, can I get a large latte, please?
  Said "Hi, can I get a large latte, please?" (2.2 s, command  am_michael, cached)
$ vibium listen --json
  heard: One large latte, anything else.
  latency: 3070 ms
  check reply says 'large latte'                     pass (ok)
  check reply within 4000 ms                         pass (ok)
```

Then three planted bugs, each one that a screen-only test passes:

| Scene | The screen | What `listen` heard |
| --- | --- | --- |
| 2 · `?bug=silent` | "One large latte. Anything else?" | `no_speech: listened to session for 10.4 s, from the end of the last say, and heard no speech (peak level -120 dBFS)` |
| 3 · `?bug=mismatch` | Order: "large latte" | "One small latte, anything else." |
| 4 · `?bug=slow` | The right reply | "One large latte, anything else.", at 5520 ms against a 4000 ms budget |

`run.sh` exits 0 when every check comes out as its scene expects.

## How Juniper works

- **Ears:** the microphone from `getUserMedia`, an energy-based end of
  speech, then Whisper tiny (`Xenova/whisper-tiny.en`, transformers.js) in a
  Web Worker. Firefox has no `SpeechRecognition`.
- **Connecting:** after **Start talking**, Juniper waits 1.2 s before
  greeting, like a call connecting. A test can only start `listen` after
  `click` returns, and with recording on that took long enough to miss
  "Hi, welcome to Juniper".
- **Voice:** prerendered clips from [`site/lines.js`](site/lines.js),
  Piper's `en_US-ljspeech-high` voice (LJ Speech, public domain), played
  through Web Audio. `listen` hears Web Audio and media elements. It does not
  hear `speechSynthesis`.
- **The customer:** Kokoro's `am_michael` voice through `vibium say`'s
  command provider ([`tools/kokoro_say.py`](tools/kokoro_say.py)).
- **Vibium's ears:** whisper.cpp, `ggml-base.en`.

Two things the page does because of how Vibium listens:

- Transcription runs in a Web Worker. On the main thread, each
  transcription stalled the page for about 1.8 s. In Firefox that delayed
  the audio Vibium hears, and every later `latencyMs` read seconds too long
  (4330 ms where the reply really took about 2500 ms).
  [`tools/stall_probe.sh`](tools/stall_probe.sh) measures it.
- The microphone's `ScriptProcessor` feeds a `MediaStreamDestination`, not
  a muted path to the speakers. A second audio graph that reaches the
  speakers, even silently, broke `listen`'s capture into fragments.
  `?graph=muted` restores the old wiring to show it.

## Run it

Needs Vibium built from `main`, Firefox, Python 3.12, Node, ffmpeg and
cmake.

```sh
python3 -m venv .venv-piper && .venv-piper/bin/pip install piper-tts
python3.12 -m venv .venv-kokoro && .venv-kokoro/bin/pip install kokoro soundfile "transformers<4.47"
tools/make_clips.sh                       # Juniper's replies → site/clips/
# whisper.cpp, CPU only: Metal on an Intel Mac transcribes garbage
git clone --depth 1 https://github.com/ggml-org/whisper.cpp build/whisper.cpp
cmake -S build/whisper.cpp -B build/whisper.cpp/build -DGGML_METAL=OFF -DBUILD_SHARED_LIBS=OFF
cmake --build build/whisper.cpp/build -j --target whisper-cli
mkdir -p build/models && curl -L -o build/models/ggml-base.en.bin https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin

python3 -I tools/serve.py &               # http://127.0.0.1:8765/
. ./demo.env && "$VIBIUM" ready speech    # READY: say and listen passed
./run.sh                                  # the four scenes
./run.sh https://lana-20.github.io/vibium-demos/voice-agent/site/   # or against the live page
./record.sh                               # the same, with video and sound
.venv-kokoro/bin/python video/build.py    # the narrated video → out/
.venv-kokoro/bin/python video/build.py --music <file>   # with a soundtrack
```

## Licenses

Juniper's voice: Piper `en_US-ljspeech-high` (LJ Speech, public domain).
Customer and narrator: Kokoro-82M (Apache-2.0). Whisper models: MIT.
The soundtrack is not in this repo. `build.py` keeps it out of every
customer and Juniper line, and out of the silent agent's silence.
