"""Local, free narration with Kokoro.   python audio_tools/tts.py script.txt out.wav [voice=af_heart] [speed=1.15]"""
import os
import sys

import soundfile as sf
from kokoro_onnx import Kokoro

script, out = sys.argv[1:3]
voice = sys.argv[3] if len(sys.argv) > 3 else "af_heart"
speed = float(sys.argv[4]) if len(sys.argv) > 4 else 1.15
cache = os.path.join(os.path.expanduser("~"), ".cache", "kokoro")
k = Kokoro(os.path.join(cache, "kokoro-v1.0.onnx"), os.path.join(cache, "voices-v1.0.bin"))
samples, sr = k.create(open(script, encoding="utf-8").read(), voice=voice, speed=speed, lang="en-us")
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
sf.write(out, samples, sr)
print("voice: %s  %.2fs" % (voice, len(samples) / sr))
