import crepe
import soundfile as sf
import numpy as np
import pandas as pd
import librosa
import soundfile as sf
file_path = "/content/drive/MyDrive/Music_Sample/mr_butterfly.mp3"
y, sr = librosa.load(file_path, sr=16000)

sf.write("temp.wav", y, 16000, subtype='PCM_16')

audio, _ = sf.read("temp.wav")

onset_env = librosa.onset.onset_strength(y=y, sr=sr)
tempo, _ = librosa.beat.beat_track(onset_envelope=onset_env, sr=sr)
print("추정 BPM:", tempo)

time, frequency, confidence, activation = crepe.predict(audio, sr=16000, step_size=40, viterbi=False)

from scipy.ndimage import median_filter

threshold = 0.9
valid = confidence > threshold
if not np.any(valid):
    note_df = pd.DataFrame(columns=["start", "duration", "pitch"])
else:
    f0_hz = frequency[valid]
    times = time[valid]

    if len(times) < 2:
        f0_midi = np.array([int(round(librosa.hz_to_midi(f0_hz[0])))])
        note_df = pd.DataFrame([{"start": float(times[0]), "duration": 0.0, "pitch": int(f0_midi[0])}])
    else:
        frame_duration = float(np.median(np.diff(times)))

        f0_midi = librosa.hz_to_midi(f0_hz)
        f0_midi = median_filter(f0_midi, size=3)

        stable = []
        prev = None
        eps = 0.20
        for x in f0_midi:
            if prev is None:
                prev = x
            else:
                if abs(x - prev) < eps:
                    x = prev
                prev = x
            stable.append(x)
        f0_midi = np.array(stable)

        notes = []
        current_note = None
        for t, midi in zip(times, f0_midi):
            midi_i = int(round(midi))
            if current_note is None:
                current_note = {"pitch": midi_i, "start": float(t), "duration": frame_duration}
            elif current_note["pitch"] == midi_i:
                current_note["duration"] += frame_duration
            else:
                notes.append(current_note)
                current_note = {"pitch": midi_i, "start": float(t), "duration": frame_duration}
        if current_note is not None:
            notes.append(current_note)

        note_df = pd.DataFrame(notes)

        orig_start_times = note_df["start"].copy()

        start_offset = float(note_df["start"].min())
        note_df["start"] = note_df["start"] - start_offset



        quarter_note = 60.0 / float(tempo)
        grid_unit = quarter_note / 2.0
        min_note_duration = grid_unit

        def qround_nearest(x, base):
            return np.round(x / base) * base

        def qround_floor(x, base):
            return np.floor(x / base) * base

        note_df["start"]    = qround_floor(note_df["start"].values, grid_unit)
        note_df["duration"] = qround_nearest(note_df["duration"].values, grid_unit)

        note_df.loc[note_df["duration"] < min_note_duration, "duration"] = min_note_duration

        note_df = note_df.sort_values(["start", "pitch"]).reset_index(drop=True)
        merged = []
        for _, row in note_df.sort_values("start").iterrows():
            if merged and (abs(merged[-1]["start"] + merged[-1]["duration"] - row["start"]) < 1e-6) and (merged[-1]["pitch"] == row["pitch"]):
                merged[-1]["duration"] += row["duration"]
            else:
                merged.append(row.to_dict())
        note_df = pd.DataFrame(merged)

        note_df = note_df.drop_duplicates(subset=["start", "pitch"], keep="last").sort_values("start").reset_index(drop=True)


threshold = 0.9
valid = confidence > threshold
if not np.any(valid):
    note_df = pd.DataFrame(columns=["start", "duration", "pitch"])
else:
    f0_hz = frequency[valid]
    times = time[valid]

    if len(times) < 2:
        f0_midi = np.array([int(round(librosa.hz_to_midi(f0_hz[0])))])
        note_df = pd.DataFrame([{"start": float(times[0]), "duration": 0.0, "pitch": int(f0_midi[0])}])
    else:
        frame_duration = float(np.median(np.diff(times)))

        # 1) 원본 MIDI 피치 (필터 전)
        f0_midi_raw = librosa.hz_to_midi(f0_hz)

        # 2) median filter 적용
        f0_midi_med = median_filter(f0_midi_raw, size=3)



        notes = []
        current_note = None
        for t, midi in zip(times, f0_midi):
            midi_i = int(round(midi))
            if current_note is None:
                current_note = {"pitch": midi_i, "start": float(t), "duration": frame_duration}
            elif current_note["pitch"] == midi_i:
                current_note["duration"] += frame_duration
            else:
                notes.append(current_note)
                current_note = {"pitch": midi_i, "start": float(t), "duration": frame_duration}
        if current_note is not None:
            notes.append(current_note)

        note_df = pd.DataFrame(notes)

