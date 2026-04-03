import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT_DIR = ROOT / "input_audio"
OUTPUT_DIR = ROOT / "converted_audio"

SUPPORTED = {".opus", ".webm", ".ogg"}


def find_files():
    return [f for f in INPUT_DIR.iterdir() if f.suffix.lower() in SUPPORTED]


def convert_file(file_path: Path):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    output_path = OUTPUT_DIR / f"{file_path.stem}.mp3"

    cmd = [
        "ffmpeg",
        "-y",  # overwrite
        "-i", str(file_path),
        "-vn",
        "-ab", "192k",
        str(output_path)
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg failed:\n{result.stderr}")

    return output_path


def main():
    files = find_files()

    if not files:
        print("No OPUS/WEBM files found.")
        return

    print(f"Found {len(files)} files\n")

    for i, f in enumerate(files, 1):
        print(f"[{i}/{len(files)}] Converting: {f.name}")
        try:
            out = convert_file(f)
            print(f"  -> {out.name}")
        except Exception as e:
            print(f"  -> Failed: {e}")


if __name__ == "__main__":
    main()