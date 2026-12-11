"""Turn a Vibium record.zip into an MP4 with sound.

A browser recording's video has no audio track. The zip keeps what the page
played (audio/in-session.wav) and every clip say sent (audio/out-*.wav), all
on the recording's clock, as is the video's start. This places each on the
video's timeline.

    python3 -I tools/mix.py <record.zip> <out.mp4>
"""
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2])
work = Path(tempfile.mkdtemp())
with zipfile.ZipFile(src) as z:
    z.extractall(work)

video = json.loads((work / "video/index.json").read_text())["videos"][0]
audio = json.loads((work / "audio/index.json").read_text())
v0 = video["offsetMs"]

parts = []
for t in audio.get("tracks", []):
    anchor = t["clock"]["anchors"][0]
    start = anchor["timeMs"] - anchor["sample"] * 1000 / t["sampleRate"]
    parts.append((work / t["file"], start - v0))
for c in audio.get("clips", []):
    for p in c.get("plays", []):
        parts.append((work / c["file"], p["startMs"] - v0))

cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(work / video["file"])]
for f, _ in parts:
    cmd += ["-i", str(f)]
chains, labels = [], []
for i, (_, at) in enumerate(parts, start=1):
    if at >= 0:
        chains.append(f"[{i}:a]aresample=48000,adelay={at:.0f}:all=1[a{i}]")
    else:
        chains.append(f"[{i}:a]aresample=48000,atrim=start={-at / 1000:.3f},asetpts=PTS-STARTPTS[a{i}]")
    labels.append(f"[a{i}]")
graph = ";".join(chains + [f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0,alimiter=limit=0.9[a]"])
cmd += [
    "-filter_complex", graph, "-map", "0:v", "-map", "[a]",
    "-vf", "fps=30,scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
    "-c:a", "aac", "-b:a", "160k", "-shortest", str(out),
]
subprocess.run(cmd, check=True)
print(f"{out}: {len(parts)} audio parts")
