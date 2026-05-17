# meeting-pipeline

> **One-shot meeting processing CLI.** Drop in any video / audio / text file, get back a clean transcript + structured analysis & action-item skeletons ready for an LLM (Claude / GPT / local) to fill.

```
影片 / 錄音 / 文字稿  →  逐字稿 + 會議分析骨架 + 行動清單骨架
video / audio / txt   →  transcript + analysis skeleton + action-list skeleton
```

零 Python 第三方依賴,只需 `whisper` CLI + `ffmpeg`。100 行單檔。

---

## Why this exists

兩個常見痛點:
1. **STT 工具**(Whisper / FireRedASR / pyannote) 各有設定門檻,輸出格式不一
2. **會議紀錄 skill / template** 通常只吃純文字,接不到影片或錄音

`meeting-pipeline` 是中間那條膠水:統一入口、統一輸出結構,方便後續任何 LLM agent 或人工接手填內容。

---

## Features

- ✅ **自動偵測** — 副檔名判斷 video / audio / text 自動分流
- ✅ **影片直丟** — 內建 ffmpeg 抽 16kHz mono WAV
- ✅ **本地轉錄** — OpenAI Whisper CLI(免 API key、免上傳)
- ✅ **結構化輸出** — 每次會議一個資料夾,3 個 MD 檔
- ✅ **跨平台** — Windows / macOS / Linux 都跑
- ✅ **零依賴** — Python 端不 `pip install` 任何套件

---

## Install

### Prerequisites

| 工具 | 安裝方式 |
|---|---|
| Python 3.10+ | https://python.org |
| ffmpeg | `winget install Gyan.FFmpeg` (Win) / `brew install ffmpeg` (Mac) / `apt install ffmpeg` (Linux) |
| Whisper CLI | `pip install -U openai-whisper` |

驗證:
```bash
ffmpeg -version
whisper --help
```

### Clone

```bash
git clone https://github.com/Fuyo0426/meeting-pipeline.git
cd meeting-pipeline
```

不需要建 venv,不需要 `pip install -r requirements.txt`(本 repo 故意零 Python 依賴)。

---

## Usage

### Basic

```bash
python meeting.py path/to/meeting.mp4 --topic "Q2 Roadmap"
```

### All options

```
python meeting.py <input>
                  [--topic   會議主題,用於資料夾命名 (default: 未命名會議)]
                  [--lang    zh / en / ja (default: zh)]
                  [--model   tiny/base/small/medium/large/large-v3/turbo (default: medium)]
                  [--prompt  initial_prompt 熱詞,提升專名辨識率]
                  [--out     輸出根目錄 (default: ./output)]
                  [--notes-only  跳過轉錄,直接產分析骨架(input 需是 txt/md)]
```

### Supported file types

| 類別 | 副檔名 |
|---|---|
| Video | `.mp4` `.mov` `.mkv` `.avi` `.webm` `.flv` `.wmv` |
| Audio | `.mp3` `.wav` `.m4a` `.ogg` `.flac` `.aac` `.wma` |
| Text | `.txt` `.md` `.srt` `.vtt` |

### Examples

```bash
# 一般中文會議
python meeting.py interview.m4a --topic "客戶訪談"

# 英文會議 + 大模型
python meeting.py standup.mp4 --topic "weekly-standup" --lang en --model large-v3

# 已有逐字稿,只要骨架
python meeting.py transcript.txt --topic "raw-notes" --notes-only

# 給 Whisper 熱詞 (專名辨識用)
python meeting.py demo.mp4 --topic "tech-review" \
    --prompt "Kubernetes Helm Istio ArgoCD ServiceMesh"
```

---

## Output structure

```
output/
  20260517-1430_Q2_Roadmap/
    01_逐字稿.md       # Obsidian-friendly 逐字稿(含時間戳)
    02_會議分析.md     # 結構化骨架,待 LLM / 人填內容
    03_行動清單.md     # Action items 骨架
    audio.wav          # 16kHz mono(若輸入是音訊或影片)
    raw.json           # Whisper 原始 segments(供 diarization 等後續處理)
```

### Why skeleton instead of filled-in analysis?

腳本不嘗試自己寫分析,因為高品質會議紀錄需要**對專案脈絡的判斷**(誰是誰、上次討論什麼、合作條件),這只有 LLM agent + 你的知識庫能做。本工具的職責是**把任何格式的輸入規格化成 LLM 可吃的 input**,分析交給上層。

### Recommended workflow

1. `python meeting.py xxx.mp4 --topic "client-call"`
2. 等轉錄完成
3. 把 `01_逐字稿.md` 丟給 Claude / GPT / 你的 LLM agent
4. LLM 讀逐字稿後填 `02_會議分析.md` + `03_行動清單.md`
5. 路由到你的知識庫(Obsidian / Notion / Logseq)

---

## Whisper model cheatsheet

| Model | VRAM | Speed (1 hr audio, RTX 4080) | 適用場景 |
|---|---|---|---|
| `tiny` | 1 GB | ~2 min | 快速草稿、英文短會 |
| `base` | 1 GB | ~3 min | 一般筆記 |
| `small` | 2 GB | ~5 min | 多人會議草稿 |
| `medium` | 5 GB | ~8 min | **default**,中文品質好 |
| `large-v3` | 10 GB | ~15 min | 重要會議、人名專名多 |
| `turbo` | 6 GB | ~5 min | large-v3 品質 + medium 速度 |

中文重要會議 → `--model large-v3`
高 RAM 但要快 → `--model turbo`
無 GPU → `--model small` (CPU fallback, ~30 min for 1hr audio)

首次執行會自動下載模型到 `~/.cache/whisper/`。

---

## FAQ

**Q: 為什麼預設用本地 Whisper 而不是雲端 API?**
A: 會議內容常含敏感資訊(客戶名、財務、人事),雲端上傳要簽 DPA,本地跑零顧慮。

**Q: 要分辨多個說話者怎麼辦?**
A: 本 repo 不做 speaker diarization(那需要 pyannote + HuggingFace token + 同意條款)。若有需求,可在 `transcribe()` 後接 [pyannote.audio](https://github.com/pyannote/pyannote-audio) 處理 `audio.wav`。

**Q: 為什麼不用 OpenAI Whisper API 取代本地?**
A: 可以,改寫 `transcribe()` 為 API 呼叫即可,但會增加 `openai` Python 依賴和 25MB 檔案上限的麻煩。本 repo 故意極簡,有需要請 fork。

**Q: Windows 跑出來中文亂碼?**
A: 已在 `meeting.py` 頂端 `sys.stdout.reconfigure(encoding="utf-8")`,若仍亂碼請執行 `chcp 65001` 切 console 為 UTF-8。

**Q: 可以串成 Claude / GPT 自動填分析嗎?**
A: 可以。建議做法是把這個 CLI 包成一個 LLM agent 的 `tool` / `skill`,agent 跑完 CLI 後讀 `01_逐字稿.md` 自己填 02 / 03。

---

## Roadmap (open to PR)

- [ ] 加 `--engine` 旗標,可選 `whisper` / `whisper-api` / `assemblyai` / `azure`
- [ ] 整合 pyannote diarization(輸出 `[SPEAKER_00] ...` 標籤)
- [ ] 即時串流模式(realtime transcription)
- [ ] 多語言混合場景(zh+en code-switching)

---

## License

MIT. PR welcome.

---

## Credits

- [OpenAI Whisper](https://github.com/openai/whisper) — STT engine
- [ffmpeg](https://ffmpeg.org/) — audio extraction
