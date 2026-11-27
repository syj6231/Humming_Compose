import pretty_midi
import numpy as np
from music21 import converter, note as m21note, chord as m21chord

def _detect_anacrusis_offset(first_onset: float, beats: np.ndarray, onset_threshold: float = 0.02) -> float:
    if beats is None or len(beats) < 2:
        return 0.0
    nearest = beats[np.argmin(np.abs(beats - first_onset))]
    offset = first_onset - nearest
    if offset < -onset_threshold:
        return -offset
    beat_len = float(beats[1] - beats[0])
    if 0.0 < offset < 0.75 * beat_len:
        return -offset
    return 0.0

def _quantize_to_beats(times: np.ndarray, beats: np.ndarray) -> np.ndarray:
    if times.size == 0 or beats.size == 0:
        return times
    idx = np.argmin(np.abs(times.reshape(-1,1) - beats.reshape(1,-1)), axis=1)
    return beats[idx]

def _estimate_harmonic_rhythm(melody_df: 'pd.DataFrame', beats: np.ndarray) -> int:
    import pandas as pd
    if len(beats) < 8 or len(melody_df) == 0:
        return 4
    onset_times = melody_df["start_q"].to_numpy()
    bins = np.digitize(onset_times, beats) - 1
    density = pd.Series(bins).value_counts().reindex(range(len(beats)), fill_value=0).to_numpy()
    avg = float(density.mean())
    if avg >= 1.5: return 1
    if avg >= 0.8: return 2
    return 4

def normalize_key_name(name):
    return name.replace('-', 'b').replace('♯', '#')

NOTE_NAME_TO_PC = {
    'C': 0, 'C#': 1, 'Db': 1,
    'D': 2, 'D#': 3, 'Eb': 3,
    'E': 4, 'F': 5, 'F#': 6, 'Gb': 6,
    'G': 7, 'G#': 8, 'Ab': 8,
    'A': 9, 'A#': 10, 'Bb': 10,
    'B': 11
}
PC_TO_NOTE_NAME = {
    0: 'C', 1: 'C#', 2: 'D', 3: 'D#', 4: 'E', 5: 'F',
    6: 'F#', 7: 'G', 8: 'G#', 9: 'A', 10: 'A#', 11: 'B'
}

def get_relative_key_tonic(tonic_name, current_mode):
    tonic_pc = NOTE_NAME_TO_PC.get(tonic_name)
    if tonic_pc is None:
        return None
    if current_mode == 'major':
        relative_pc = (tonic_pc - 3 + 12) % 12  # C major -> A minor
        return PC_TO_NOTE_NAME.get(relative_pc)
    elif current_mode == 'minor':
        relative_pc = (tonic_pc + 3) % 12       # A minor -> C major
        return PC_TO_NOTE_NAME.get(relative_pc)
    return None

def chord_quality_from_name(chord_name: str) -> str:
    if 'dim' in chord_name:
        return 'dim'
    if 'aug' in chord_name:
        return 'aug'
    if chord_name.endswith('m'):
        return 'min'
    return 'maj'

def chord_root_from_name(chord_name: str) -> str:
    if chord_name.endswith('dim'):
        return chord_name[:-3]
    if chord_name.endswith('aug'):
        return chord_name[:-3]
    if chord_name.endswith('m'):
        return chord_name[:-1]
    return chord_name

def estimate_key_with_relative_disambiguation(midi_path):
    score = converter.parse(midi_path)
    elements = list(score.recurse().notesAndRests)

    k = score.analyze('key')
    initial_tonic = normalize_key_name(k.tonic.name)
    initial_mode = k.mode  # 'major' or 'minor'

    flat_notes = []
    for el in elements:
        if isinstance(el, m21note.Note):
            flat_notes.append((el.pitch, el.duration.quarterLength))
        elif isinstance(el, m21chord.Chord):
            ql = el.duration.quarterLength
            for p in el.pitches:
                flat_notes.append((p, ql))
        else:
            continue

    if len(flat_notes) < 5:
        return initial_tonic, initial_mode

    pitch_class_dur = {i: 0.0 for i in range(12)}
    for p, ql in flat_notes:
        pc = p.midi % 12
        dur = float(max(ql, 0.0))
        pitch_class_dur[pc] += dur

    total = sum(pitch_class_dur.values())
    if total == 0:
        return initial_tonic, initial_mode

    freq = {pc: pitch_class_dur[pc] / total for pc in range(12)}

    current_estimated_tonic = initial_tonic
    current_estimated_mode = initial_mode

    if initial_mode == 'minor' and initial_tonic in NOTE_NAME_TO_PC:
        tonic_pc = NOTE_NAME_TO_PC[initial_tonic]
        natural_7th_pc = (tonic_pc - 2) % 12
        raised_7th_pc  = (tonic_pc - 1) % 12

        rel_maj_tonic  = get_relative_key_tonic(initial_tonic, 'minor')
        rel_maj_pc     = NOTE_NAME_TO_PC.get(rel_maj_tonic, None)

        f_nat7 = freq[natural_7th_pc]
        f_rai7 = freq[raised_7th_pc]
        f_relM = freq.get(rel_maj_pc, 0.0) if rel_maj_pc is not None else 0.0

        if f_rai7 > f_nat7 * 1.5 and f_rai7 > 0.05:
            current_estimated_tonic, current_estimated_mode = initial_tonic, 'minor'
        elif (f_nat7 > f_rai7 * 1.5 or f_rai7 < 0.01) and f_relM > freq[tonic_pc] * 0.7:
            current_estimated_tonic, current_estimated_mode = rel_maj_tonic, 'major'

    def first_pitch_name(flat_notes):
        for p, _ in flat_notes:
            return normalize_key_name(p.name)
        return None

    def last_pitch_name(flat_notes):
        for p, _ in reversed(flat_notes):
            return normalize_key_name(p.name)
        return None

    start_name = first_pitch_name(flat_notes)
    end_name   = last_pitch_name(flat_notes)

    if current_estimated_tonic in NOTE_NAME_TO_PC:
        if current_estimated_mode == 'minor':
            relM = get_relative_key_tonic(current_estimated_tonic, 'minor')
            if start_name == current_estimated_tonic and end_name == current_estimated_tonic:
                return current_estimated_tonic, 'minor'
            if relM and (start_name == relM or end_name == relM):
                relM_pc = NOTE_NAME_TO_PC[relM]
                cur_pc  = NOTE_NAME_TO_PC[current_estimated_tonic]
                if freq.get(relM_pc, 0) > freq.get(cur_pc, 0) * 0.7:
                    return relM, 'major'
        else:
            relm = get_relative_key_tonic(current_estimated_tonic, 'major')
            if start_name == current_estimated_tonic and end_name == current_estimated_tonic:
                return current_estimated_tonic, 'major'
            if relm and (start_name == relm or end_name == relm):
                relm_pc = NOTE_NAME_TO_PC[relm]
                cur_pc  = NOTE_NAME_TO_PC[current_estimated_tonic]
                if freq.get(relm_pc, 0) > freq.get(cur_pc, 0) * 0.7:
                    return relm, 'minor'

    return current_estimated_tonic, current_estimated_mode

CHORD_INTERVALS = {
    'maj': [0, 4, 7],
    'min': [0, 3, 7],
    'dim': [0, 3, 6],
    'aug': [0, 4, 8],
}
CHORD_QUALITIES_MAJOR = ['maj', 'min', 'min', 'maj', 'maj', 'min', 'dim']
CHORD_QUALITIES_MINOR_HARM = ['min', 'dim', 'aug', 'min', 'maj', 'maj', 'dim']

def generate_diatonic_chords(key_name, mode, base_octave=4):
    tonic_pc = NOTE_NAME_TO_PC[key_name]
    tonic_midi = 12 * base_octave + tonic_pc

    scale = [0, 2, 4, 5, 7, 9, 11] if mode == 'major' else [0, 2, 3, 5, 7, 8, 10]
    qualities = CHORD_QUALITIES_MAJOR if mode == 'major' else CHORD_QUALITIES_MINOR_HARM

    chords = {}
    for i in range(7):
        degree_pc = (tonic_pc + scale[i]) % 12
        root_name = PC_TO_NOTE_NAME[degree_pc]
        quality = qualities[i]
        intervals = CHORD_INTERVALS[quality]
        root_midi = tonic_midi + scale[i]
        chord_pitches = [root_midi + iv for iv in intervals]

        if quality == 'min':
            name = f"{root_name}m"
        elif quality == 'dim':
            name = f"{root_name}dim"
        elif quality == 'aug':
            name = f"{root_name}aug"
        else:
            name = root_name

        chords[name] = chord_pitches
    return chords

def harmonize_melody(midi_path, output_path, tempo=120):
    try:
        midi = pretty_midi.PrettyMIDI(midi_path)
    except Exception as e:
        print(f"MIDI 파일 로드 오류: {e}")
        return
    if not midi.instruments:
        print("MIDI 파일에 악기가 없습니다.")
        return

    melody = max(
        midi.instruments,
        key=lambda inst: np.mean([n.pitch for n in inst.notes]) if inst.notes else -1
    )
    note_df = [
        {"pitch": n.pitch, "start": n.start, "end": n.end, "dur": n.end - n.start}
        for n in melody.notes
    ]
    if not note_df:
        print("멜로디 악기에 음표가 없습니다.")
        return

    note_df = pd.DataFrame(note_df)

    first_onset = float(note_df["start"].min())
    last_time   = float(note_df["end"].max())
    global_offset = first_onset

    note_df["start"] -= global_offset
    note_df["end"]   -= global_offset
    first_onset = 0.0
    last_time  -= global_offset

    for inst in midi.instruments:
        for n in inst.notes:
            n.start -= global_offset
            n.end   -= global_offset

    qn = 60.0 / tempo
    beat_len = qn
    beats_abs = np.arange(0.0, last_time + 8 * beat_len, beat_len)

    bar_offset = _detect_anacrusis_offset(first_onset, beats_abs, onset_threshold=0.02)
    beats = beats_abs + bar_offset


    note_df["start_q"] = _quantize_to_beats(note_df["start"].to_numpy(), beats)

    key_name, mode = estimate_key_with_relative_disambiguation(midi_path)
    if key_name not in NOTE_NAME_TO_PC or mode not in ("major", "minor"):
        print(f"키 추정 실패/비정상 결과({key_name}, {mode}) → C major로 폴백")
        key_name, mode = "C", "major"
    print(f"추정된 조성: {key_name} {mode}")

    chord_dict = generate_diatonic_chords(key_name, mode)
    print(f"생성된 다이아토닉 코드: {list(chord_dict.keys())}")

    tonic_pc = NOTE_NAME_TO_PC[key_name]
    dom_pc   = (tonic_pc + 7) % 12

    dominant_candidates = [
        name for name, pitches in chord_dict.items()
        if NOTE_NAME_TO_PC[chord_root_from_name(name)] == dom_pc
    ]
    dominant_name = dominant_candidates[0] if dominant_candidates else None

    tonic_candidates = [
        name for name, pitches in chord_dict.items()
        if NOTE_NAME_TO_PC[chord_root_from_name(name)] == tonic_pc
    ]
    tonic_name = None
    for nm in tonic_candidates:
        q = chord_quality_from_name(nm)
        if (mode == "major" and q == "maj") or (mode == "minor" and q == "min"):
            tonic_name = nm
            break
    if tonic_name is None and tonic_candidates:
        tonic_name = tonic_candidates[0]

    hr_beats = _estimate_harmonic_rhythm(note_df, beats)  # 1/2/4
    change_idx = np.arange(0, len(beats), hr_beats)
    chord_change_times = beats[change_idx]

    mask = (
        (chord_change_times >= first_onset - 1e-6)
        & (chord_change_times <= (last_time + 2 * beat_len))
    )
    chord_change_times = chord_change_times[mask]

    if len(chord_change_times) < 2:
        chord_change_times = np.array([first_onset, last_time + beat_len])
    else:
        if chord_change_times[0] < first_onset - 1e-6:
            chord_change_times[0] = first_onset

    def overlap(a_start, a_end, b_start, b_end):
        return max(0.0, min(a_end, b_end) - max(a_start, b_start))

    estimated = []
    prev_chord = None
    seg_starts_for_chords = []
    seg_ends_for_chords = []

    for i in range(len(chord_change_times) - 1):
        seg_start_grid = float(chord_change_times[i])
        seg_end        = float(chord_change_times[i + 1])

        seg_notes = []
        for _, n in note_df.iterrows():
            ov = overlap(seg_start_grid, seg_end, float(n["start"]), float(n["end"]))
            if ov > 1e-6:
                seg_notes.append({
                    "pc": int(n["pitch"]) % 12,
                    "w": ov,
                    "start": float(n["start"]),
                })

        if not seg_notes:
            estimated.append(prev_chord)
            seg_starts_for_chords.append(seg_start_grid)
            seg_ends_for_chords.append(seg_end)
            continue

        first_note_in_seg = min(s["start"] for s in seg_notes)
        chord_seg_start = max(seg_start_grid, first_note_in_seg)

        dur_sum = {}
        for s in seg_notes:
            dur_sum[s["pc"]] = dur_sum.get(s["pc"], 0.0) + s["w"]
        pcs = set(dur_sum.keys())
        total_w = max(sum(dur_sum.values()), 1e-9)

        best = (None, -1.0)
        for chord_name, chord_midis in chord_dict.items():
            chord_pcs = {p % 12 for p in chord_midis}
            inter_w = sum(dur_sum.get(pc, 0.0) for pc in pcs & chord_pcs)
            score = inter_w / total_w

            root_pc = chord_midis[0] % 12
            quality = chord_quality_from_name(chord_name)
            third_interval = 4 if quality in ("maj", "aug") else 3
            third_pc = (chord_midis[0] + third_interval) % 12

            if root_pc in pcs:
                score += 0.05
            if third_pc in pcs:
                score += 0.05

            if score > best[1]:
                best = (chord_name, score)
            elif abs(score - best[1]) < 1e-6:
                if chord_name == tonic_name:
                    best = (chord_name, score)
                elif (
                    dominant_name
                    and chord_name == dominant_name
                    and best[0] != tonic_name
                ):
                    best = (chord_name, score)

        chord_pick, sc = best

        if sc < 0.35:
            if prev_chord is None:
                if tonic_name is not None:
                    chord_pick = tonic_name
                else:
                    chord_pick = best[0]
            else:
                chord_pick = prev_chord

        estimated.append(chord_pick)
        prev_chord = chord_pick

        seg_starts_for_chords.append(chord_seg_start)
        seg_ends_for_chords.append(seg_end)

    accompaniment = pretty_midi.Instrument(program=0)
    bass          = pretty_midi.Instrument(program=32)

    for i, chord_name in enumerate(estimated):
        if not chord_name:
            continue
        if i >= len(seg_starts_for_chords):
            break

        seg_start = float(seg_starts_for_chords[i])
        seg_end   = float(seg_ends_for_chords[i])
        if seg_end - seg_start <= 1e-4:
            continue

        pitches = chord_dict[chord_name]
        root = pitches[0] - 12

        bass.notes.append(pretty_midi.Note(
            velocity=70,
            pitch=int(root),
            start=seg_start,
            end=seg_end,
        ))
        for p in pitches:
            accompaniment.notes.append(pretty_midi.Note(
                velocity=80,
                pitch=int(p),
                start=seg_start,
                end=seg_end,
            ))

    midi.instruments.append(bass)
    midi.instruments.append(accompaniment)

    try:
        midi.write(output_path)
        print(f"하모나이즈된 MIDI 파일이 {output_path}에 저장되었습니다.")
    except Exception as e:
        print(f"MIDI 파일 저장 오류: {e}")