def enforce_monophonic(
    note_df: pd.DataFrame,
    *,
    priority: str = "conf",
    overlap: str = "keep_prev",
    gap: float = 0.0,
    min_duration: float = 1e-4
) -> pd.DataFrame:

    if note_df is None or len(note_df) == 0:
        return note_df

    df = note_df.copy()


    need = {"start", "duration", "pitch"}
    miss = need - set(df.columns)
    if miss:
        raise ValueError(f"note_df에 필요한 컬럼이 없습니다: {miss}")

    df = df.replace([np.inf, -np.inf], np.nan).dropna(subset=["start", "duration", "pitch"])
    df["start"] = df["start"].astype(float)
    df["duration"] = df["duration"].astype(float)
    df["pitch"] = df["pitch"].astype(float)
    if "conf_mean" not in df.columns:
        df["conf_mean"] = 1.0

    def pick_one(g: pd.DataFrame) -> pd.DataFrame:
        if priority == "conf":
            g = g.sort_values("conf_mean", ascending=False)
        elif priority == "dur":
            g = g.sort_values("duration", ascending=False)
        elif priority == "high":
            g = g.sort_values("pitch", ascending=False)
        elif priority == "low":
            g = g.sort_values("pitch", ascending=True)
        return g.iloc[:1]

    df = (
        df.sort_values(["start", "pitch"])
          .groupby("start", as_index=False, group_keys=False)
          .apply(pick_one)
          .reset_index(drop=True)
    )

    df["end"] = df["start"] + df["duration"]
    df = df.sort_values(["start", "end"]).reset_index(drop=True)

    mono = []
    for _, r in df.iterrows():
        s, e, p, c = float(r["start"]), float(r["end"]), int(round(r["pitch"])), float(r["conf_mean"])

        if not mono:
            mono.append({"start": s, "end": e, "pitch": p, "conf_mean": c})
            continue

        prev = mono[-1]
        prev_end = prev["end"]

        if s >= prev_end + gap:
            mono.append({"start": s, "end": e, "pitch": p, "conf_mean": c})
        else:
            if overlap == "keep_prev":
                s_new = prev_end + gap
                if e <= s_new + min_duration:
                    continue
                mono.append({"start": s_new, "end": e, "pitch": p, "conf_mean": c})

            elif overlap == "keep_current":
                new_prev_end = max(prev["start"], s - gap)
                if new_prev_end <= prev["start"] + min_duration:
                    mono.pop()
                else:
                    prev["end"] = new_prev_end
                if e <= s + min_duration:
                    continue
                mono.append({"start": s, "end": e, "pitch": p, "conf_mean": c})

            elif overlap == "skip_current":
                continue

    mono = pd.DataFrame(mono)
    mono["duration"] = mono["end"] - mono["start"]
    mono = mono[mono["duration"] >= min_duration].copy()
    mono = mono.drop(columns=["end"]).sort_values(["start"]).reset_index(drop=True)

    mono = mono.drop_duplicates(subset=["start", "pitch"], keep="last").reset_index(drop=True)
    return mono

note_df_mono = enforce_monophonic(
    note_df,
    priority="conf",
    overlap="keep_prev",
    gap=0.0,
    min_duration=1e-4
)



note_df_mono = note_df_mono.replace([np.inf, -np.inf], np.nan).dropna(subset=["start", "duration", "pitch"])
note_df_mono["duration"] = np.maximum(note_df_mono["duration"].astype(float), 1e-4)
note_df_mono["pitch"] = np.clip(np.round(note_df_mono["pitch"]).astype(int), 0, 127)



note_df_mono["start"] = np.where(np.abs(note_df_mono["start"]) < 1e-6, 0.0, note_df_mono["start"])


midi = pretty_midi.PrettyMIDI(initial_tempo=float(tempo))
instrument = pretty_midi.Instrument(program=0)  # 0: Acoustic Grand Piano

for _, row in note_df_mono.iterrows():
    note = pretty_midi.Note(
        velocity=70,
        pitch=int(row["pitch"]),
        start=float(row["start"]),
        end=float(row["start"] + row["duration"])
    )
    instrument.notes.append(note)

midi.instruments.append(instrument)
midi.write("output.mid")