"""
meeting.py — 會議處理一條龍入口

用法:
    python meeting.py <input_path> [--topic TOPIC] [--lang zh] [--model medium]
                                    [--prompt "熱詞A 熱詞B"] [--out OUTPUT_DIR]
                                    [--notes-only]

輸入(自動偵測):
    影片  .mp4 .mov .mkv .avi .webm .flv
    錄音  .mp3 .wav .m4a .ogg .flac .aac .wma
    文字  .txt .md   (直接視為已轉錄逐字稿,跳過 STT)

輸出(統一資料夾):
    output/<YYYYMMDD-HHMM>_<topic>/
        01_逐字稿.md
        02_會議分析.md   (預設留空骨架,給 L1 agent 或 meeting-notes skill 填)
        03_行動清單.md   (同上)
        audio.wav         (若有 STT)
        raw.json          (whisper 原始輸出)
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# Windows 主控台預設 cp950, 中文/emoji 會炸 — 強制 UTF-8
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".flv", ".wmv"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".wma"}
TEXT_EXTS = {".txt", ".md", ".srt", ".vtt"}


def detect_kind(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in VIDEO_EXTS:
        return "video"
    if ext in AUDIO_EXTS:
        return "audio"
    if ext in TEXT_EXTS:
        return "text"
    raise ValueError(f"不支援的副檔名: {ext}  ({path.name})")


def run(cmd: list[str], cwd: Path | None = None) -> None:
    print(f"[run] {' '.join(cmd)}")
    res = subprocess.run(cmd, cwd=cwd, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"指令失敗 (exit={res.returncode}): {' '.join(cmd)}")


def extract_audio(src: Path, dst_wav: Path) -> None:
    """影片或非 16k WAV → 16kHz mono WAV (whisper 標準輸入)"""
    run([
        "ffmpeg", "-y", "-i", str(src),
        "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
        str(dst_wav),
    ])


def transcribe(wav: Path, out_dir: Path, model: str, lang: str, prompt: str | None) -> Path:
    """呼叫 whisper CLI,產出 .json / .txt / .srt / .vtt 等,回傳 .json 路徑"""
    cmd = [
        "whisper", str(wav),
        "--model", model,
        "--language", lang,
        "--task", "transcribe",
        "--output_format", "all",
        "--output_dir", str(out_dir),
        "--fp16", "False",
    ]
    if prompt:
        cmd += ["--initial_prompt", prompt]
    run(cmd)
    json_path = out_dir / (wav.stem + ".json")
    if not json_path.exists():
        raise RuntimeError(f"whisper 未產出 json: {json_path}")
    return json_path


def whisper_json_to_md(json_path: Path, out_md: Path, source_name: str) -> None:
    """whisper json → Obsidian-friendly 逐字稿"""
    data = json.loads(json_path.read_text(encoding="utf-8"))
    segments = data.get("segments", [])
    lines: list[str] = [
        f"# 逐字稿 — {source_name}",
        "",
        f"- 來源: `{source_name}`",
        f"- 轉錄時間: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"- 引擎: whisper (本地)",
        f"- 段數: {len(segments)}",
        "",
        "---",
        "",
    ]
    for seg in segments:
        start = format_ts(seg.get("start", 0))
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        lines.append(f"`{start}` {text}")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


def format_ts(sec: float) -> str:
    m, s = divmod(int(sec), 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def text_to_md(src: Path, out_md: Path, source_name: str) -> None:
    """已有的 txt/md/srt/vtt → 統一成逐字稿 md"""
    raw = src.read_text(encoding="utf-8", errors="replace")
    header = [
        f"# 逐字稿 — {source_name}",
        "",
        f"- 來源: `{source_name}` (原始文字檔,未經 STT)",
        f"- 處理時間: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "",
        "---",
        "",
    ]
    out_md.write_text("\n".join(header) + raw, encoding="utf-8")


ANALYSIS_TEMPLATE = """# 會議分析 — {topic}

| 項目 | 內容 |
|---|---|
| 日期 | {date} |
| 來源 | `{source}` |
| 形式 | (面對面/線上/電話/Line) |
| 時長 | (分鐘) |
| 參與者 | (列出姓名/公司/職稱) |

> 本檔由 meeting-pipeline 產出骨架, **內容請由 L1 agent 或 `/meeting-notes` skill 讀取 `01_逐字稿.md` 後填寫**。

## 對方背景
- (待填)

## 核心需求 / 痛點
- (待填)

## 合作 / 決策討論
- (待填)

## Yao 揭露 / 承諾
- (待填)

## L1 視角評估
- 機會:
- 風險:
- 下一步建議:
"""

ACTION_TEMPLATE = """# 行動清單 — {topic}

| 優先 | 行動 | 執行方 | 截止 | 狀態 |
|---|---|---|---|---|
| P0 | (待填) | Yao | YYYY-MM-DD | ☐ |

## 後續追蹤
- (待填)

## 風險旗標
- (待填)
"""


def build_skeleton(out_dir: Path, topic: str, source_name: str) -> None:
    today = datetime.now().strftime("%Y-%m-%d")
    (out_dir / "02_會議分析.md").write_text(
        ANALYSIS_TEMPLATE.format(topic=topic, date=today, source=source_name),
        encoding="utf-8",
    )
    (out_dir / "03_行動清單.md").write_text(
        ACTION_TEMPLATE.format(topic=topic),
        encoding="utf-8",
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="meeting-pipeline 一條龍會議處理")
    ap.add_argument("input", type=str, help="影片 / 錄音 / 文字檔絕對路徑")
    ap.add_argument("--topic", default="未命名會議", help="會議主題(用於資料夾命名與標題)")
    ap.add_argument("--lang", default="zh", help="語言 (whisper 用),預設 zh")
    ap.add_argument("--model", default="medium",
                    choices=["tiny", "base", "small", "medium", "large", "large-v3", "turbo"],
                    help="whisper 模型大小,預設 medium")
    ap.add_argument("--prompt", default="",
                    help="initial_prompt 熱詞,提升專名(人名/公司/技術詞)辨識率,空字串表示不用")
    ap.add_argument("--out", default=None, help="輸出根目錄,預設 repo/output")
    ap.add_argument("--notes-only", action="store_true",
                    help="只產分析骨架,跳過轉錄(輸入需是 txt/md)")
    args = ap.parse_args()

    src = Path(args.input).resolve()
    if not src.exists():
        print(f"[error] 找不到檔案: {src}", file=sys.stderr)
        return 2

    kind = detect_kind(src)
    print(f"[info] 偵測類型: {kind}  ({src.name})")

    repo_root = Path(__file__).resolve().parent
    out_root = Path(args.out).resolve() if args.out else repo_root / "output"
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    safe_topic = args.topic.replace("/", "_").replace("\\", "_").replace(" ", "_")
    out_dir = out_root / f"{stamp}_{safe_topic}"
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"[info] 輸出目錄: {out_dir}")

    # 1. 取得逐字稿
    transcript_md = out_dir / "01_逐字稿.md"

    if kind == "text":
        text_to_md(src, transcript_md, src.name)
    else:
        # video / audio → 16k wav
        wav_path = out_dir / "audio.wav"
        if kind == "video":
            extract_audio(src, wav_path)
        else:
            # 音檔也統一轉 16k mono,確保 whisper 一致行為
            extract_audio(src, wav_path)

        json_path = transcribe(
            wav=wav_path,
            out_dir=out_dir,
            model=args.model,
            lang=args.lang,
            prompt=args.prompt,
        )
        whisper_json_to_md(json_path, transcript_md, src.name)

        # 保留 raw json,清掉 whisper CLI 順手產的多餘格式
        for ext in (".txt", ".srt", ".vtt", ".tsv"):
            extra = out_dir / (wav_path.stem + ext)
            if extra.exists():
                extra.unlink()
        # rename json
        target_json = out_dir / "raw.json"
        if json_path != target_json:
            shutil.move(str(json_path), str(target_json))

    # 2. 產分析 + 行動骨架
    build_skeleton(out_dir, args.topic, src.name)

    print()
    print("=" * 60)
    print(f"✅ 完成: {out_dir}")
    print(f"   01_逐字稿.md     ← STT 產出")
    print(f"   02_會議分析.md   ← 骨架 (請 L1 / meeting-notes skill 填)")
    print(f"   03_行動清單.md   ← 骨架")
    print("=" * 60)
    print()
    print("下一步建議:")
    print(f"   1) 對 Claude 說: 「整理 {out_dir.name} 的會議紀錄」")
    print(f"   2) Claude 會讀 01_逐字稿.md → 填 02 + 03 → 路由 Brain 對應夾")
    return 0


if __name__ == "__main__":
    sys.exit(main())
