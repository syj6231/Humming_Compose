#  Eaream (이어름): 비정형 오디오 데이터 정제 및 자동 작곡 ETL 파이프라인

> **고노이즈 허밍 음성(Raw Audio)의 시계열 신호 정제·양자화 및 정형 음악 시퀀스(MIDI) 변환·자동 반주 생성 파이프라인**

사용자의 스마트폰으로 녹음된 비정형 허밍 음성(`3gp` / `wav` / `mp3`)을 입력받아 **노이즈 필터링 → 딥러닝 기반 피치 추출(CREPE) → 리듬 양자화(Quantization) 및 단선율 정제 → 조성 분석(Krumhansl-Schmuckler) → 자동 반주 및 악보(MusicXML) 생성**까지 End-to-End로 처리하는 자동 작곡 데이터 파이프라인입니다.

## 목차

1. [프로젝트 개요 및 담당 역할](#1-프로젝트-개요-및-담당-역할)
2. [데이터 파이프라인 아키텍처](#2-데이터-파이프라인-아키텍처)
3. [핵심 데이터 처리 단계 (Audio-to-MIDI ETL)](#3-핵심-데이터-처리-단계-audio-to-midi-etl)
4. [트러블슈팅 및 정량적 성능 검증 (Benchmarks)](#4-트러블슈팅-및-정량적-성능-검증-benchmarks)
5. [프로젝트 구조 및 실행 방법](#5-프로젝트-구조-및-실행-방법)
6. [한계점 및 향후 고도화 방향](#6-한계점-및-향후-고도화-방향)

---

## 1. 프로젝트 개요 및 담당 역할

### 배경 및 해결 과제

기존의 음성-MIDI 변환 도구는 단순 주파수 추출에만 머물러, 실제 사람의 허밍에서 발생하는 **미세한 피치 흔들림(Vibrato/Jitter), 숨소리 노이즈, 첫 박자 밀림(못갖춘마디), 오디오-MIDI 간 시간 오프셋 누적**으로 인해 악보나 반주로 바로 활용하기 어려운 한계가 있었습니다. 본 프로젝트에서는 고노이즈 비정형 시계열 데이터를 다운스트림 서비스가 즉시 소비할 수 있는 정형 음악 이벤트 데이터(MIDI / MusicXML)로 변환하는 정밀 전처리·변환 파이프라인을 구축했습니다.

### 팀 구성 및 본인 기여도 (Role & Contribution)

* **신윤재 (조장 / Core Data & Algorithm Lead — 본인):**
  * **1단계 (`preprocessing.py`):** 16kHz 모노 오디오 표준화, BPM 추정, CREPE 기반 Pitch Tracking 및 `Confidence(0.9) + Median Filter + eps smoothing` 이상치 제거 파이프라인 설계
  * **2단계 (`pitch_to_midi.py`):** 연속 주파수 시계열의 이산화, 16분음표(`subdivisions=4`) 리듬 양자화, 연속 동일 피치 병합 및 단선율 충돌 해소(`enforce_monophonic`) 후 MIDI 직렬화 엔진 구현
  * **3단계 (`accompaniment.py`):** `Krumhansl-Schmuckler` 및 나란한조 판별 알고리즘 기반 조성 분석, `Anacrusis Offset` 보정, `Melody-Chord Alignment` 자동 반주(피아노 + 베이스) 합성 알고리즘 개발
* **협업 인터페이스 (Backend & Client):**
  * FastAPI + GCP(Compute Engine, Cloud Storage, Firestore) 백엔드 서버 및 Android(Kotlin/Jetpack Compose) 클라이언트 팀원과 연동하여 `3gp → wav` 변환부터 결과물(`MIDI`, `OSMD 악보 HTML`) 서빙까지 통합 파이프라인 완성

---

##  2. 데이터 파이프라인 아키텍처

원천 음성 파일이 정형 악보 및 반주 음원으로 변환되는 전체 처리 흐름입니다.

<p align="center">
  <img src="./docs/2.1.png" width="750" alt="전체 시스템 아키텍처 다이어그램">
  <br>
  <sub><b>[그림 1]</b> GCP 및 FastAPI 기반 클라이언트-서버 전체 아키텍처</sub>
</p>

```text
[Raw Audio Input: Android Client (.3gp / .wav / .mp3)]
       │ (REST API Upload via FastAPI / CLI Entrypoint)
       ▼
┌──────────────────────────────────────────────────────────────────────┐
│ 1. EXTRACT & CLEANSING (preprocessing.py)                            │
│  ├─ 포맷 표준화 & BPM 추정: 16kHz Mono PCM 정규화 + Librosa Beat Track │
│  ├─ Pitch Tracking: CREPE 모델 기반 (time, frequency, confidence) 추출 │
│  └─ 노이즈 & 이상치 제거: Confidence(>0.9) 필터링 + Median/eps 스무딩 │
└──────────────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────────┐
│ 2. TRANSFORM & SERIALIZE (pitch_to_midi.py)                          │
│  ├─ Rhythm Quantization: 첫 음표 영점 정렬 및 16분음표 그리드 스냅      │
│  ├─ Note Merging & Monophonic: 인접 동일 피치 병합 + 동시 발성 충돌 해소│
│  └─ Melody Serialization: PrettyMIDI 기반 멜로디 MIDI(.mid) 직렬화     │
└──────────────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────────┐
│ 3. ENRICHMENT & LOAD (accompaniment.py)                              │
│  ├─ 조성 분석: Music21 + 7음/나란한조 빈도 비교 기반 24개 키 정밀 판별   │
│  ├─ 타임라인 보정 & 반주: Anacrusis Offset 보정 + 다이아토닉 화성/베이스│
│  └─ Output Serving: Harmonized MIDI & MusicXML(OSMD) → GCS 적재/공유 │
└──────────────────────────────────────────────────────────────────────┘
```

---

## 3. 핵심 데이터 처리 단계 (Audio-to-MIDI ETL)

<p align="center">
  <img src="./docs/3.1.png" width="800" alt="MIDI 변환 프로세스 다이어그램">
  <img src="./docs/3.1.2.png" width="800" alt="MIDI 변환 프로세스 다이어그램">
  <br>
  <sub><b>[그림 2]</b> 음성 피치 추출부터 MIDI 직렬화까지의 단계별 데이터 처리 파이프라인</sub>
</p>

### 3.1. CREPE 기반 Pitch Tracking 및 이상치 필터링 (`preprocessing.py`)

* **입력 표준화 및 템포 추정:** 다양한 모바일 기기에서 유입되는 오디오를 `16kHz` 모노 PCM WAV로 통일하고(`try...finally` 기반 임시 파일 자동 정리), `librosa.beat.beat_track`을 통해 곡의 기준 BPM을 추출했습니다.
* **유음 구간 분리 및 이중 스무딩:** `confidence > 0.9` 임계값으로 무음·숨소리 노이즈를 제거한 뒤, 연속 MIDI 피치 값에 `Median Filter(size=3)`와 `eps=0.20` 허용 오차 스무딩을 순차 적용하여 순간적인 배음 오류(옥타브 점프)와 미세 떨림을 억제했습니다.

### 3.2. 리듬 양자화 및 단선율 MIDI 직렬화 (`pitch_to_midi.py`)

* **리듬 양자화 및 단편화 병합 (`quantize_and_merge_notes`):** 첫 음표 시작점 기준으로 영점을 맞춘 뒤 16분음표(`subdivisions=4`) 그리드에 스냅하고, 인접한 동일 음높이 노트를 신뢰도 가중 평균(`conf_mean`)과 함께 병합하여 불필요한 노트 파편화를 제거했습니다.
* **단선율 정합성 보장 (`enforce_monophonic`):** 양자화 과정에서 발생할 수 있는 시간 중첩(Overlap) 이벤트를 신뢰도 우선순위(`priority="conf"`) 기반으로 자동 정리한 뒤 `PrettyMIDI` 객체로 직렬화했습니다.

### 3.3. 조성 분석 및 화성 정렬 (`accompaniment.py`)

* **나란한조 보정 조성 판별 (`estimate_key_with_relative_disambiguation`):** `Krumhansl-Schmuckler` 기반 초기 조성 분석 결과에 더해, 단조의 이끈음(Raised 7th) 출현 빈도와 시작·종지음 피치 클래스 분포를 비교하여 장·단조 나란한조 오판별을 보정했습니다.
* **타임라인 보정 및 반주 합성 (`harmonize_melody`):** `Anacrusis Offset` 보정으로 못갖춘마디 시작점을 정렬하고, 멜로디 리듬 밀도(`_estimate_harmonic_rhythm`)에 맞춰 코드 전환 주기를 동적으로 결정한 뒤 피아노 코드 트랙(`program=0`)과 어쿠스틱 베이스 트랙(`program=32`)을 합성했습니다.

---

## 4. 트러블슈팅 및 정량적 성능 검증 (Benchmarks)

### Case 1. C3~C6 전 음역대 Pitch Tracking 정확도 검증

* **검증 방법:** 기준 주파수 대비 추출된 피치의 오차(cents)를 C3~C6 음역대에서 정량 계측했습니다.
* **결과:** 저음역 경계인 C3(`+11 cents`)를 제외한 전 음역대(E3~G5)에서 **0 ~ 5 cents 이내(목표 기준 ±10 cents 충족)**의 높은 피치 추출 정확도를 달성했습니다.

<p align="center">
  <img src="./docs/4.1.png" width="700" alt="CREPE Pitch Tracking 추정 오차 그래프">
  <br>
  <sub><b>[그림 3]</b> 음역대별(C3~C6) Pitch Tracking 추정 오차 분포 (±10 cents 허용 기준선)</sub>
</p>

### Case 2. Median Filter + eps 스무딩을 통한 시계열 이상치(Spike) 제거

* **문제 상황:** 원본 허밍 데이터 변환 시 주변 잡음과 배음 간섭으로 인해 특정 프레임에서 피치가 급격히 튀는 현상이 발생했습니다.
* **해결 및 결과:** `Median Filter + eps smoothing` 후처리 파이프라인을 도입하여 불필요한 피치 스파이크를 제거하고, 연속 동일 음높이 병합(Duration Merge)을 통해 단편화된 노트를 **40% 축소**하여 악보 가독성을 크게 높였습니다.

### Case 3. Audio-MIDI Alignment 보정을 통한 타임라인 지연 오차 87% 개선

* **문제 상황:** 초기 변환 파이프라인에서는 녹음 시작 지연과 양자화 누적 오차로 인해 생성된 MIDI 이벤트가 실제 오디오 발성 시점(Audio Onset)보다 평균 **146.7ms** 뒤로 밀리는 현상이 발생했습니다.
* **해결 방법:** 첫 음표 시작점 기반의 `Anacrusis Offset Correction` 및 마디 강박 재정렬 로직을 파이프라인에 추가했습니다.
* **개선 결과:**
  * **MAE (평균 절대 오차):** `146.7ms` → **`19.1ms`** (**87.0% 개선**)
  * **RMSE (평균 제곱근 오차):** `149.7ms` → **`23.8ms`** (**84.1% 개선**)
  * **Max Error (최대 오차):** `209.3ms` → **`62.3ms`**로 감소하며 전 구간 이벤트 오차가 `±20ms` 이내로 수렴했습니다.

<p align="center">
  <img src="./docs/4.2.png" width="800" alt="Audio-MIDI Alignment 평가 지표 그래프">
  <br>
  <sub><b>[그림 4]</b> 타임라인 정렬(Alignment) 적용 전·후 오차 분포 및 MAE/RMSE 개선 비교</sub>
</p>

### 핵심 성능 지표 요약

| 평가 항목 | 보정 전 (Baseline) | 보정 후 (Final Pipeline) | 개선율 / 달성 기준 |
| :--- | :---: | :---: | :---: |
| **Pitch 추출 정확도 (E3~G5)** | 노이즈 스파이크 다수 발생 | **0 ~ 5 cents 오차** | **±10 cents 기준 충족** |
| **리듬 양자화(Quantization) 정확도** | 그리드 불일치 다수 | **83.3% (5/6 패턴 일치)** | 16분음표 그리드 정렬 |
| **Audio-MIDI 타임라인 MAE** | 146.7 ms | **19.1 ms** | **87.0% 오차 감소** |
| **Audio-MIDI 타임라인 RMSE** | 149.7 ms | **23.8 ms** | **84.1% 오차 감소** |

---

## 5. 프로젝트 구조 및 실행 방법

> **Note:** 본 알고리즘 파이프라인은 **Google Colab (Python 3.11)** 환경에서 실험·검증된 후, 독립 실행 가능한 모듈형 Python 패키지로 리팩토링되어 FastAPI 백엔드 서버의 비동기 워커로 통합되었습니다.

### 디렉터리 구조

```text
├── notebooks/
│   └── eaream_audio_to_midi_pipeline.ipynb   # CREPE 피치 추출, 양자화, Alignment 실험 및 시각화 노트북
├── src/
│   ├── preprocessing.py      # 1단계: 16kHz 리샘플링, Confidence(0.9) 필터링, Median/eps 스무딩
│   ├── pitch_to_midi.py      # 2단계: 16분음표 Quantization, 단선율 정렬 및 멜로디 MIDI 생성
│   ├── accompaniment.py      # 3단계: 조성 판별, Anacrusis 오프셋 보정 및 반주/베이스 합성
│   └── pipeline_runner.py    # End-to-End 파이프라인 통합 실행기 (CLI Entrypoint)
├── samples/
│   └── music_sample.mp3    # 파이프라인 테스트용 입력 허밍 오디오 샘플
├── docs/                     # 시스템 아키텍처, 파이프라인 다이어그램, 성능 검증 그래프
├── requirements.txt
└── README.md
```

### 로컬 환경 설치 및 실행

```bash
# 1. 의존성 패키지 설치
pip install -r requirements.txt
# 주요 패키지: crepe, tensorflow, librosa, soundfile, music21, pretty_midi, numpy, pandas, scipy

# 2. 샘플 허밍 음성(.wav / .mp3 / .3gp)을 입력하여 멜로디 MIDI 및 반주 합성 MIDI 생성
python src/pipeline_runner.py --input ./samples/music_sample.mp3 --output_dir ./output

# (선택) 신뢰도 임계값 및 그리드 분할 단위 지정 실행
python src/pipeline_runner.py --input ./samples/music_sample.mp3 --output_dir ./output --conf 0.85 --subdivisions 4
```

---

## 6. 한계점 및 향후 고도화 방향

1. **추론 파이프라인 경량화 및 지연 시간 단축:** 현재 CREPE 딥러닝 모델 추론 및 후처리 응답 시간(5초 이내 목표)을 **2초 이내**로 단축하기 위해 모델 양자화(Quantization) 및 동일 요청 해시 기반 캐싱 전략 도입
2. **배치(Batch) 처리 및 비동기 작업 큐 확장:** 다수 사용자의 동시 업로드 트래픽에 대응하기 위해 오디오 변환 작업을 Celery/Redis 기반 비동기 태스크 큐로 분리하여 처리량(Throughput) 확장
3. **화성 생성 알고리즘 고도화:** 현재의 기본 다이아토닉 코드 진행에서 나아가 차용 화음(Mode Mixture)을 적용한 다채로운 반주 패턴 생성 지원