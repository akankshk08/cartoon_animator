"""Measures lip sync per language and per method. Truth = phoneme timings of the voice model, whose own offset is measured first."""
import json, shutil, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
from animora import demo                                                          # noqa: E402
from animora.audio import dsp, lipsync, voice                                     # noqa: E402
from animora.schemas import Beat                                                  # noqa: E402

SAID = {"en": ["Mama bought a purple umbrella, maybe on Monday.", "Is that the last mango?", "No, it is a very small cat.", "We found my boat behind the bamboo bridge."],
        "hi": ["मम्मी ने बाज़ार से पपीता और बड़ा आम खरीदा।", "क्या यह आखिरी आम है?", "नहीं, यह एक छोटी सी बिल्ली है।", "मेरी नाव पुल के पीछे मिली।"],
        "kn": ["ಅಮ್ಮ ಮಾವಿನ ಹಣ್ಣು ಮತ್ತು ಬೆಲ್ಲ ಬೇಕು ಎಂದರು.", "ಇದು ಕೊನೆಯ ಮಾವಿನ ಹಣ್ಣಾ?", "ಇಲ್ಲ, ಇದು ತುಂಬಾ ಚಿಕ್ಕ ಬೆಕ್ಕು.", "ನಮ್ಮ ದೋಣಿ ಸೇತುವೆಯ ಹಿಂದೆ ಸಿಕ್ಕಿತು."]}
if len(sys.argv) > 1:
    SAID = {k: v for k, v in SAID.items() if k in sys.argv[1:]}
people, out = {c.id: c for c in (demo.ZUZU, demo.GRUMBO)}, {}
for lang, said in SAID.items():
    d = Path(tempfile.mkdtemp())
    beats = [Beat(id=f"{w}{i}", kind="line", character=w, text=t, translations={lang: t}) for i, t in enumerate(said) for w in people]
    wavs = voice.synthesise(beats, people, lang, d, d)
    out[lang] = {"lines": len(beats), "timing_offset_ms": round(lipsync.timing_offset(list(wavs.values())) * 1000)}
    for name in ("cartoon voice", "natural voice"):
        got = {"rhubarb": [], "loudness": []}
        for b in beats:
            w = wavs[b.id]
            ph = json.loads(w.with_suffix(".phonemes.json").read_text(encoding="utf-8"))
            if name == "natural voice":                                           # the voice before its pitch was raised or lowered
                k = len(dsp.read(voice.natural_take(w))) / len(dsp.read(w))
                ph, w = [[s, a * k, z * k] for s, a, z in ph], voice.natural_take(w)
            truth = lipsync.from_phonemes(ph)
            got["rhubarb"].append(lipsync.agreement(lipsync.rhubarb(w, b.text, lang) or [], truth))
            got["loudness"].append(lipsync.agreement(lipsync.from_audio(w), truth))
        for k, v in got.items():
            out[lang][f"{k}, {name}"] = {"openness_correlation": round(sum(x["openness_correlation"] for x in v) / len(v), 2), "lip_closures": f"{sum(x['closures_found'] for x in v)} of {sum(x['closures_expected'] for x in v)}"}
    shutil.rmtree(d)
print(json.dumps(out, indent=1, ensure_ascii=False))
