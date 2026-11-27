# Krumhansl-Schmuckler Key Profiles (Major & Minor)
# 출처: Krumhansl, C. L. (1990). Cognitive foundations of musical pitch.
MAJOR_PROFILE = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR_PROFILE = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])

# C Major와 A Minor로 정규화
MAJOR_PROFILE = MAJOR_PROFILE / np.sum(MAJOR_PROFILE)
MINOR_PROFILE = MINOR_PROFILE / np.sum(MINOR_PROFILE)


def generate_sample_audio(key='C', mode='major', duration=10, sr=22050):
    """샘플 오디오 생성 (특정 조성의 멜로디 시뮬레이션)"""

    # 각 조성별 주요 음계 (MIDI note numbers)
    scales = {
        'C_major': [60, 62, 64, 65, 67, 69, 71, 72],  # C D E F G A B C
        'A_minor': [69, 71, 72, 74, 76, 77, 79, 81],  # A B C D E F G A
        'G_major': [67, 69, 71, 72, 74, 76, 78, 79],  # G A B C D E F# G
    }

    scale_key = f"{key}_{mode}"
    if scale_key not in scales:
        scale_key = 'C_major'

    scale = scales[scale_key]

    # 랜덤하게 음계의 음들로 멜로디 생성
    y = np.array([])
    note_duration = 0.5  # 각 음의 길이

    for _ in range(int(duration / note_duration)):
        # 음계에서 랜덤하게 선택 (주음과 5도음 더 자주 등장)
        weights = [3, 1, 2, 1, 3, 1, 1, 2]  # 주음과 5도 강조
        note = np.random.choice(scale, p=np.array(weights)/sum(weights))

        freq = librosa.midi_to_hz(note)
        t = np.linspace(0, note_duration, int(sr * note_duration))

        # 사인파로 음 생성 (간단한 톤)
        tone = 0.3 * np.sin(2 * np.pi * freq * t)

        # ADSR 엔벨로프 적용 (간단 버전)
        envelope = np.exp(-3 * t / note_duration)
        tone = tone * envelope

        y = np.concatenate([y, tone])

    return y, sr


def compute_chromagram(y, sr):
    """Chromagram 계산"""
    # STFT 기반 Chromagram
    chroma = librosa.feature.chroma_stft(y=y, sr=sr, n_fft=4096, hop_length=512)

    # 시간축으로 평균내어 12차원 벡터로 만듦
    chroma_mean = np.mean(chroma, axis=1)

    # 정규화
    chroma_mean = chroma_mean / np.sum(chroma_mean)

    return chroma, chroma_mean


def estimate_key(chroma_mean):
    """Krumhansl-Schmuckler 알고리즘으로 조성 추정"""

    pitch_classes = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']

    max_corr = -1
    estimated_key = None
    estimated_mode = None

    # 24개 조성 모두 테스트 (12 major + 12 minor)
    for shift in range(12):
        # Major 테스트
        rotated_chroma = np.roll(chroma_mean, -shift)
        correlation = np.corrcoef(rotated_chroma, MAJOR_PROFILE)[0, 1]

        if correlation > max_corr:
            max_corr = correlation
            estimated_key = pitch_classes[shift]
            estimated_mode = 'major'

        # Minor 테스트
        correlation = np.corrcoef(rotated_chroma, MINOR_PROFILE)[0, 1]

        if correlation > max_corr:
            max_corr = correlation
            estimated_key = pitch_classes[shift]
            estimated_mode = 'minor'

    return estimated_key, estimated_mode, max_corr


def visualize_chromagram_and_key_profile(y, sr, true_key='C', true_mode='major'):
    """Chromagram과 Key Profile 비교 시각화"""

    # Chromagram 계산
    chroma_full, chroma_mean = compute_chromagram(y, sr)

    # 조성 추정
    estimated_key, estimated_mode, correlation = estimate_key(chroma_mean)

    # 시각화
    fig = plt.figure(figsize=(16, 10))
    gs = fig.add_gridspec(3, 2, hspace=0.35, wspace=0.3)

    # 제목
    fig.suptitle('Figure 4-4: Chromagram and Key Profile Comparison',
                 fontsize=18, fontweight='bold', y=0.98)



    # 2) 평균 Chromagram (12차원 벡터)
    ax2 = fig.add_subplot(gs[1, 0])
    pitch_classes = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
    colors = ['#e74c3c' if pc in ['C', 'E', 'G'] else '#3498db' for pc in pitch_classes]
    bars = ax2.bar(pitch_classes, chroma_mean, color=colors, alpha=0.7, edgecolor='black', linewidth=1.5)
    ax2.set_title('(b) Mean Chromagram (Time-averaged)', fontsize=14, fontweight='bold', pad=15)
    ax2.set_ylabel('Normalized Energy', fontsize=12)
    ax2.set_xlabel('Pitch Class', fontsize=12)
    ax2.set_ylim([0, max(chroma_mean) * 1.2])
    ax2.grid(True, alpha=0.3, axis='y')

    # 값 표시
    for bar, val in zip(bars, chroma_mean):
        ax2.text(bar.get_x() + bar.get_width()/2, val + 0.005,
                f'{val:.3f}', ha='center', va='bottom', fontsize=9)

    # 3) Krumhansl Major & Minor Profiles
    ax3 = fig.add_subplot(gs[1, 1])
    x = np.arange(len(pitch_classes))
    width = 0.35

    bars1 = ax3.bar(x - width/2, MAJOR_PROFILE, width, label='Major Profile',
                    color='#2ecc71', alpha=0.7, edgecolor='black')
    bars2 = ax3.bar(x + width/2, MINOR_PROFILE, width, label='Minor Profile',
                    color='#9b59b6', alpha=0.7, edgecolor='black')

    ax3.set_title('(c) Krumhansl-Schmuckler Key Profiles', fontsize=14, fontweight='bold', pad=15)
    ax3.set_ylabel('Weight (Normalized)', fontsize=12)
    ax3.set_xlabel('Pitch Class', fontsize=12)
    ax3.set_xticks(x)
    ax3.set_xticklabels(pitch_classes)
    ax3.legend(fontsize=11)
    ax3.grid(True, alpha=0.3, axis='y')

    # 4) 상관계수 비교 (모든 24개 조성)
    ax4 = fig.add_subplot(gs[2, :])

    correlations_major = []
    correlations_minor = []
    keys = []

    for shift in range(12):
        rotated_chroma = np.roll(chroma_mean, -shift)

        corr_major = np.corrcoef(rotated_chroma, MAJOR_PROFILE)[0, 1]
        corr_minor = np.corrcoef(rotated_chroma, MINOR_PROFILE)[0, 1]

        correlations_major.append(corr_major)
        correlations_minor.append(corr_minor)
        keys.append(pitch_classes[shift])

    x = np.arange(len(keys))
    width = 0.35

    bars1 = ax4.bar(x - width/2, correlations_major, width, label='Major',
                    color='#2ecc71', alpha=0.7, edgecolor='black')
    bars2 = ax4.bar(x + width/2, correlations_minor, width, label='Minor',
                    color='#9b59b6', alpha=0.7, edgecolor='black')

    # 최대값 강조
    max_idx = np.argmax(correlations_major + correlations_minor)
    if correlations_major[max_idx] > correlations_minor[max_idx]:
        bars1[max_idx].set_color('#e74c3c')
        bars1[max_idx].set_linewidth(3)
    else:
        bars2[max_idx].set_color('#e74c3c')
        bars2[max_idx].set_linewidth(3)

    ax4.set_title('(d) Correlation with 24 Keys', fontsize=14, fontweight='bold', pad=15)
    ax4.set_ylabel('Correlation Coefficient', fontsize=12)
    ax4.set_xlabel('Key', fontsize=12)
    ax4.set_xticks(x)
    ax4.set_xticklabels(keys)
    ax4.legend(fontsize=11)
    ax4.grid(True, alpha=0.3, axis='y')
    ax4.axhline(y=0, color='black', linestyle='--', linewidth=1)

    # 결과 텍스트 박스
    result_text = (
        f"Key Estimation Result\n"
        f"{'='*30}\n"
        f"Input Key:     {true_key} {true_mode}\n"
        f"Estimated Key: {estimated_key} {estimated_mode}\n"
        f"Correlation:   {correlation:.4f}\n"
        f"{'='*30}\n"
        f"{'CORRECT!' if estimated_key == true_key and estimated_mode == true_mode else 'MISMATCH'}"
    )

    ax4.text(0.98, 0.97, result_text, transform=ax4.transAxes,
            fontsize=11, va='top', ha='right', family='monospace',
            bbox=dict(boxstyle='round', facecolor='lightyellow', alpha=0.8, edgecolor='black', linewidth=2))

    plt.savefig('chromagram_key_profile_comparison.png', dpi=300, bbox_inches='tight')
    print("✅ 그래프 저장 완료: chromagram_key_profile_comparison.png")
    plt.show()

    return estimated_key, estimated_mode, correlation


# 실행 예시
if __name__ == "__main__":
    print("=" * 60)
    print("Chromagram and Key Profile Comparison")
    print("=" * 60)

    # 샘플 오디오 생성 (C Major)
    print("\n[1/3] Generating sample audio... (C Major)")
    y, sr = generate_sample_audio(key='C', mode='major', duration=10)

    print("[2/3] Computing chromagram and key analysis...")

    print("[3/3] Creating visualization...")
    estimated_key, estimated_mode, correlation = visualize_chromagram_and_key_profile(
        y, sr, true_key='C', true_mode='major'
    )

    print("\n" + "=" * 60)
    print("Complete!")
    print(f"Estimated Key: {estimated_key} {estimated_mode} (Correlation: {correlation:.4f})")
    print("=" * 60)