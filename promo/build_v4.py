#!/usr/bin/env python3
"""Build kirimari_promo_v4.mp4 from frame-stepped 60fps capture.
Picks the highest-activity 16s window, adds captions, blurred end card,
BGM with sidechain ducking, and the user's narration segments.
"""
import pathlib, subprocess, sys
from PIL import Image

FRAMES = pathlib.Path("/tmp/frames60")
PROMO = pathlib.Path(__file__).parent
FONT = str(pathlib.Path.home() / ".fonts/DotGothic16-Regular.ttf")

files = sorted(FRAMES.glob("f*.jpg"))
assert len(files) >= 16 * 60, len(files)

# Activity score per frame (sampled every 6 frames), best 16s window.
scores = []
prev = None
for i, f in enumerate(files):
    if i % 6:
        continue
    im = Image.open(f).convert("L").resize((160, 90))
    px = list(im.getdata())
    scores.append(0 if prev is None else sum(abs(a - b) for a, b in zip(px, prev)) / len(px))
    prev = px
win = 16 * 10  # 16s in sampled units (10 samples/sec)
best_i, best_s = 0, -1
run = sum(scores[:win])
for i in range(len(scores) - win):
    if i:
        run += scores[i + win - 1] - scores[i - 1]
    if run > best_s:
        best_s, best_i = run, i
start_frame = best_i * 6
print(f"best window: start {start_frame/60:.1f}s activity {best_s/win:.2f}")

# Narration segments (start,end in narration.wav) -> placement delays.
segments = [(0, 1.47, 0.2), (1.91, 4.68, 2.6), (4.97, 6.81, 6.2),
            (7.10, 8.94, 9.6), (9.38, 11.95, 12.2), (12.35, 12.80, 16.1)]

cap = lambda text, a, b: (
    f"drawtext=fontfile={FONT}:text='{text}':fontsize=44:fontcolor=white:"
    f"borderw=3:bordercolor=black:x=(w-text_w)/2:y=h-92:enable='between(t,{a},{b})'"
)
captions = ",".join([
    cap("斬撃を打ち返し合う、最大6人の乱戦", 0, 5),
    cap("ジャストパリィでカウンター", 5, 10.5),
    cap("ランダムマッチ＆レート戦", 10.5, 16),
])
end_text = ",".join([
    f"drawtext=fontfile={FONT}:text='斬鞠':fontsize=160:fontcolor=white:borderw=4:bordercolor=black:x=(w-text_w)/2:y=150",
    f"drawtext=fontfile={FONT}:text='きりまり':fontsize=46:fontcolor=0x00f0ff:borderw=3:bordercolor=black:x=(w-text_w)/2:y=340",
    f"drawtext=fontfile={FONT}:text='登録不要・ブラウザで今すぐ対戦':fontsize=42:fontcolor=white:borderw=3:bordercolor=black:x=(w-text_w)/2:y=450",
    f"drawtext=fontfile={FONT}:text='kirimari.mct-official.com':fontsize=38:fontcolor=0xffcc00:borderw=3:bordercolor=black:x=(w-text_w)/2:y=530",
])

fc = []
fc.append(f"[0:v]trim=start_frame={start_frame}:end_frame={start_frame + 16*60},setpts=PTS-STARTPTS,fps=60,{captions}[game]")
fc.append(f"[0:v]trim=start_frame={start_frame + 16*60 - 1}:end_frame={start_frame + 16*60},setpts=PTS-STARTPTS,"
          f"loop=loop={3*60 - 1}:size=1:start=0,fps=60,gblur=sigma=18,eq=brightness=-0.22,{end_text}[end]")
fc.append("[game][end]concat=n=2:v=1:a=0[vout]")
# narration segments
for i, (a, b, delay) in enumerate(segments):
    fc.append(f"[2:a]atrim=start={a}:end={b},asetpts=PTS-STARTPTS,adelay={int(delay*1000)}:all=1[seg{i}]")
fc.append("".join(f"[seg{i}]" for i in range(len(segments))) +
          f"amix=inputs={len(segments)}:normalize=0,apad=whole_dur=19[voice]")
fc.append("[voice]asplit=2[voice1][voice2]")
fc.append("[1:a]aloop=loop=-1:size=2e9,atrim=0:19,volume=0.10[bgm]")
fc.append("[bgm][voice2]sidechaincompress=threshold=0.02:ratio=8:attack=5:release=250[ducked]")
fc.append("[ducked][voice1]amix=inputs=2:normalize=0,alimiter=limit=0.95[aout]")

cmd = [
    "ffmpeg", "-y", "-v", "error",
    "-framerate", "60", "-i", str(FRAMES / "f%05d.jpg"),
    "-i", str(PROMO / "bgm.wav"),
    "-i", str(PROMO / "narration.wav"),
    "-filter_complex", ";".join(fc),
    "-map", "[vout]", "-map", "[aout]",
    "-t", "19", "-r", "60",
    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium",
    "-c:a", "aac", "-b:a", "160k", "-ac", "2",
    "-movflags", "+faststart",
    str(PROMO / (sys.argv[1] if len(sys.argv) > 1 else "kirimari_promo_v4.mp4")),
]
print("running ffmpeg...")
subprocess.run(cmd, check=True)
print("done")
