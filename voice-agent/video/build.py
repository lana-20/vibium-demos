"""Build the narrated demo video from the cards, the voiceover and the
recordings in evidence/record/.

    .venv-kokoro/bin/python video/build.py

Writes out/juniper-say-listen.mp4 (1920x1080) and out/juniper-say-listen.srt.
Each scene plays its own recording, with the browser on the left and, on the
right, the commands run.sh sent and what they answered, each shown at the
second it was sent or answered.
"""
import json
import re
import subprocess
import textwrap
import zipfile
from pathlib import Path

import numpy as np
import soundfile as sf
from kokoro import KPipeline

ROOT = Path(__file__).resolve().parent.parent
REC = ROOT / "evidence/record"
CARDS = ROOT / "build/cards"
BUILD = ROOT / "build/video"
OUT = ROOT / "out"
BUILD.mkdir(parents=True, exist_ok=True)
OUT.mkdir(exist_ok=True)

W, H, FPS = 1920, 1080, 30
PAPER = "0xfbf7f1"
VOICE = "af_heart"
PAD = 0.5


def run(cmd):
    subprocess.run(cmd, check=True)


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out)


def sections():
    cur, body = None, []
    for line in (ROOT / "video/voiceover.md").read_text().splitlines():
        if line.startswith("## "):
            if cur:
                yield cur, body
            cur, body = line[3:].strip(), []
        elif cur:
            body.append(line)
    if cur:
        yield cur, body


tts = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")


def speak(text, path):
    audio = np.concatenate([a for _, _, a in tts(text, voice=VOICE)])
    sf.write(path, audio, 24000, subtype="PCM_16")
    return len(audio) / 24000


def card_segment(name, text, idx):
    wav = BUILD / f"{idx:02d}-{name}.wav"
    secs = speak(text, wav)
    seg = BUILD / f"{idx:02d}-{name}.mp4"
    total = secs + 2 * PAD
    run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS), "-t", f"{total:.3f}", "-i", str(CARDS / f"{name}.png"),
         "-i", str(wav), "-filter_complex", f"[1:a]adelay={int(PAD * 1000)}:all=1,apad,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[a]",
         "-map", "0:v", "-map", "[a]", "-t", f"{total:.3f}", "-r", str(FPS),
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-ac", "2", str(seg)])
    return seg, total, text


def ass_time(t):
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def ass_escape(s):
    return s.replace("\\", "\\\\").replace("{", "(").replace("}", ")")


def scene_lines(n):
    blocks = re.split(r"^## ", (REC / "transcript.txt").read_text(), flags=re.M)
    block = [b for b in blocks if b.startswith(f"{n}.")][0].splitlines()
    title = block[0]
    steps = sorted((line.split("\t") for line in (REC / f"scene{n}.steps").read_text().splitlines() if line),
                   key=lambda st: int(st[0]))
    return title, block[1:], steps


def scene_segment(n, idx):
    mp4 = REC / f"scene{n}.mp4"
    with zipfile.ZipFile(REC / f"scene{n}.zip") as z:
        started = json.loads(z.read("video/index.json"))["videos"][0]["startedAt"]
    title, lines, steps = scene_lines(n)
    length = duration(mp4)

    events, si, at = [], 0, 0.3
    for raw in lines:
        if not raw.strip() or raw.startswith(("Every check", "Some checks")):
            continue
        if raw.startswith("$ vibium go"):
            text, style, at = raw, "Cmd", 0.3
        elif raw.startswith("$ vibium"):
            t0, t1, _ = steps[si]
            si += 1
            text, style, at = raw, "Cmd", (int(t0) - started) / 1000
            end_at = (int(t1) - started) / 1000
            events.append((at, text, style))
            at = end_at
            continue
        else:
            text = raw.strip()
            m = re.match(r"check (.+?)\s+(pass|fail) \((ok|UNEXPECTED)\)$", text)
            if m:
                label, got, _ = m.groups()
                if got == "pass":
                    text, style = f"✓ {label}", "Pass"
                else:
                    text, style = f"✗ {label} — bug caught", "Fail"
            elif text.startswith(("Navigated", "Clicked element", "Said ")):
                continue
            else:
                style = "Out"
        events.append((at, text, style))

    x0, y0, lh, width = 1318, 150, 30, 40
    rows, y = [], y0
    for t, text, style in events:
        for part in textwrap.wrap(text, width, subsequent_indent="  ") or [""]:
            rows.append((t, part, style, y))
            y += lh
    overflow = max(0, y - (H - 70))
    ass = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV",
        "Style: Cmd,Menlo,21,&H00FFFFFF,&H00000000,&H00000000,1,0,1,0,0,7,0,0,0",
        "Style: Out,Menlo,21,&H00C8D6D0,&H00000000,&H00000000,0,0,1,0,0,7,0,0,0",
        "Style: Pass,Menlo,21,&H007FD3A6,&H00000000,&H00000000,1,0,1,0,0,7,0,0,0",
        "Style: Fail,Menlo,21,&H006B7BF2,&H00000000,&H00000000,1,0,1,0,0,7,0,0,0",
        "Style: Title,Helvetica Neue,40,&H002E2A1F,&H00000000,&H00000000,1,0,1,0,0,7,0,0,0",
        "Style: Tag,Helvetica Neue,22,&H00706B5B,&H00000000,&H00000000,0,0,1,0,0,7,0,0,0",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        f"Dialogue: 0,{ass_time(0)},{ass_time(length + 5)},Title,,0,0,0,,{{\\pos(40,28)}}{ass_escape(title)}",
        f"Dialogue: 0,{ass_time(0)},{ass_time(length + 5)},Tag,,0,0,0,,{{\\pos(40,1030)}}Recorded by Vibium in Firefox. The customer's voice is mixed in from the recording: live, it goes only to the page's microphone.",
        f"Dialogue: 0,{ass_time(0)},{ass_time(length + 5)},Tag,,0,0,0,,{{\\pos(1318,100)}}run.sh — what Vibium sent and heard",
    ]
    for t, part, style, yy in rows:
        ass.append(f"Dialogue: 1,{ass_time(t)},{ass_time(length + 5)},{style},,0,0,0,,{{\\pos({x0},{yy - overflow})}}{ass_escape(part)}")
    ass_path = BUILD / f"scene{n}.ass"
    ass_path.write_text("\n".join(ass) + "\n")

    seg = BUILD / f"{idx:02d}-scene{n}-rec.mp4"
    tail = 1.5
    total = length + tail
    graph = (
        f"color=c={PAPER}:s={W}x{H}:r={FPS}:d={total:.3f}[bg];"
        f"[0:v]scale=-2:900,tpad=stop_mode=clone:stop_duration={tail}[v];"
        f"[bg][v]overlay=40:90,"
        f"drawbox=x=1288:y=90:w=592:h=900:color=0x1f2a2e:t=fill,"
        f"subtitles={ass_path}:fontsdir=/System/Library/Fonts[out];"
        f"[0:a]apad,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[a]"
    )
    run(["ffmpeg", "-v", "error", "-y", "-i", str(mp4), "-filter_complex", graph, "-map", "[out]", "-map", "[a]",
         "-t", f"{total:.3f}", "-r", str(FPS), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
         "-c:a", "aac", "-ar", "48000", "-ac", "2", str(seg)])
    return seg, total, None


segments = []
idx = 0
for name, body in sections():
    text = " ".join(line.strip() for line in body if line.strip() and not line.startswith("["))
    scene = [int(m.group(1)) for line in body if (m := re.match(r"\[scene (\d)\]", line.strip()))]
    idx += 1
    segments.append(card_segment(name, text, idx))
    for n in scene:
        idx += 1
        segments.append(scene_segment(n, idx))

lst = BUILD / "segments.txt"
lst.write_text("".join(f"file '{s}'\n" for s, _, _ in segments))
final = OUT / "juniper-say-listen.mp4"
run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:v", "libx264", "-pix_fmt", "yuv420p",
     "-crf", "20", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(final)])

def srt_time(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


srt, t = [], 0.0
for i, (_, secs, text) in enumerate(segments):
    if text:
        srt.append(f"{len(srt) + 1}\n{srt_time(t + PAD)} --> {srt_time(t + secs - PAD)}\n{text}\n")
    t += secs
(OUT / "juniper-say-listen.srt").write_text("\n".join(srt))
print(f"{final}: {t:.1f} s, {len(segments)} segments")
