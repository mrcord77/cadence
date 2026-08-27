"""Audio post-processing — bakes Web Audio UI knobs into the WAV via ffmpeg."""
import os, subprocess, uuid
from config import GENERATED_DIR

EQ_MULT = 2.5


class AudioPostProcessor:

    @staticmethod
    def bake(input_path, bass=0, mid=0, treble=0, warmth=0, brightness=0,
             compression=4, volume=1.0, pace=1.0, remove_silence=False,
             reverb=0, delay=0, chorus=0):
        if not os.path.isfile(input_path):
            raise FileNotFoundError(input_path)

        all_default = (bass == 0 and mid == 0 and treble == 0 and warmth == 0
                       and brightness == 0 and compression == 4 and volume == 1.0
                       and pace == 1.0 and not remove_silence
                       and reverb == 0 and delay == 0 and chorus == 0)
        if all_default:
            return input_path

        uid = uuid.uuid4().hex[:10]
        out = os.path.join(GENERATED_DIR, f"baked_{uid}.wav")
        filters = []

        if remove_silence:
            filters.append("agate=threshold=-35dB:attack=5:release=50:ratio=10")

        bass_db = round(float(bass) * EQ_MULT, 2)
        if bass_db != 0:
            filters.append(f"lowshelf=f=200:g={bass_db}")

        mid_db = round(float(mid) * EQ_MULT, 2)
        if mid_db != 0:
            filters.append(f"equalizer=f=1000:t=q:w=2.5:g={mid_db}")

        treble_db = round(float(treble) * EQ_MULT, 2)
        if treble_db != 0:
            filters.append(f"highshelf=f=3500:g={treble_db}")

        warmth_db = round(float(warmth) * EQ_MULT, 2)
        if warmth_db != 0:
            filters.append(f"equalizer=f=300:t=q:w=3.0:g={warmth_db}")

        air_db = round(float(brightness) * EQ_MULT, 2)
        if air_db != 0:
            filters.append(f"equalizer=f=5500:t=q:w=2.5:g={air_db}")

        comp = float(compression)
        if comp != 4:
            makeup = max(0, round((comp - 1) * 2, 1))
            filters.append(
                f"acompressor=threshold=-24dB:ratio={comp}:attack=3:release=80:makeup={makeup}dB"
            )

        vol = float(volume)
        if vol != 1.0:
            filters.append(f"volume={vol}")

        if float(reverb) > 0:
            rm = min(1.0, max(0, float(reverb)))
            in_g = round(1.0 - rm * 0.3, 3)
            out_g = round(rm * 0.8, 3)
            filters.append(
                f"aecho={in_g}:{out_g}:60|120|180|240:"
                f"{round(0.7*rm,3)}|{round(0.5*rm,3)}|{round(0.3*rm,3)}|{round(0.15*rm,3)}"
            )

        if float(delay) > 0:
            dm = int(min(2000, max(10, float(delay))))
            filters.append(f"aecho=0.8:0.3:{dm}:0.3")

        if float(chorus) > 0:
            cd = round(min(1.0, max(0.1, float(chorus))), 2)
            cd2 = round(cd * 0.8, 2)
            filters.append(f"chorus=0.6:0.9:50|60:0.4|0.32:1.5|1.95:{cd}|{cd2}")

        p = float(pace)
        if p != 1.0:
            p = max(0.5, min(2.0, p))
            filters.append(f"atempo={p}")

        if not filters:
            return input_path

        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-i", input_path,
            "-af", ",".join(filters), "-ar", "24000", "-ac", "1", out,
        ], check=True)
        return out

    @staticmethod
    def process(input_path, warmth_db=2.5, brightness_db=2.0,
                compression_ratio=4, pitch_semitones=0, remove_silence=False,
                reverb_mix=0, reverb_decay=0.3,
                delay_ms=0, delay_feedback=0.3,
                chorus_depth=0, chorus_rate=1.5):
        uid = uuid.uuid4().hex[:10]
        out = os.path.join(GENERATED_DIR, f"pp_{uid}.wav")
        filters = ["highpass=f=80"]
        if remove_silence:
            filters.append("agate=threshold=-35dB:attack=5:release=50:ratio=10")
        filters.append("equalizer=f=600:t=q:w=1.5:g=-3")
        filters.append(f"equalizer=f=280:t=q:w=1.0:g={warmth_db}")
        filters.append("equalizer=f=3000:t=q:w=1.5:g=4.5")
        filters.append(f"equalizer=f=5000:t=q:w=2.0:g={brightness_db}")
        makeup = max(0, (compression_ratio - 1) * 2)
        filters.append(
            f"acompressor=threshold=-20dB:ratio={compression_ratio}:"
            f"attack=5:release=100:makeup={makeup}dB"
        )
        filters.append("loudnorm=I=-16:TP=-1:LRA=7")

        if reverb_mix > 0:
            rm = min(1.0, max(0, reverb_mix))
            rd = min(1.0, max(0.1, reverb_decay))
            in_g = round(1.0 - rm * 0.3, 3)
            out_g = round(rm * 0.8, 3)
            d1, d2, d3, d4 = 60, 120, 180, 240
            dc1 = round(rd * 0.7, 3)
            dc2 = round(rd * 0.5, 3)
            dc3 = round(rd * 0.3, 3)
            dc4 = round(rd * 0.15, 3)
            filters.append(
                f"aecho={in_g}:{out_g}:{d1}|{d2}|{d3}|{d4}:{dc1}|{dc2}|{dc3}|{dc4}"
            )

        if delay_ms > 0:
            dm = int(min(2000, max(10, delay_ms)))
            df = round(min(0.9, max(0, delay_feedback)), 3)
            filters.append(f"aecho=0.8:0.3:{dm}:{df}")

        if chorus_depth > 0:
            cd = round(min(1.0, max(0.1, chorus_depth)), 2)
            cr = round(min(5.0, max(0.1, chorus_rate)), 2)
            cd2 = round(cd * 0.8, 2)
            cr2 = round(cr * 1.3, 2)
            filters.append(
                f"chorus=0.6:0.9:50|60:0.4|0.32:{cr}|{cr2}:{cd}|{cd2}"
            )

        if pitch_semitones != 0:
            factor = 2 ** (pitch_semitones / 12)
            filters.append(f"asetrate=24000*{factor},aresample=24000")

        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-i", input_path,
            "-af", ",".join(filters), "-ar", "24000", "-ac", "1", out,
        ], check=True)
        return out
