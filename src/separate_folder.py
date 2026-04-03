import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT_DIR = ROOT / "converted_audio"
OUTPUT_DIR = ROOT / "output_audio"
TEMP_DIR = ROOT / "temp_demucs"

SUPPORTED_EXTENSIONS = {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".opus"}


def find_audio_files(folder: Path):
    return [
        p for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    ]


def run_demucs(input_file: Path):
    cmd = [
        sys.executable,
        "-m",
        "demucs",
        "--two-stems=vocals",
        "-o",
        str(TEMP_DIR),
        str(input_file),
    ]

    # Let Demucs print directly to the terminal.
    # This is more stable than buffering everything in memory.
    result = subprocess.run(cmd)

    if result.returncode != 0:
        raise RuntimeError(f"Demucs failed for {input_file.name} with exit code {result.returncode}")


def find_demucs_output(input_file: Path):
    model_dir = TEMP_DIR / "htdemucs" / input_file.stem
    instrumental_path = model_dir / "no_vocals.wav"

    if not instrumental_path.exists():
        raise FileNotFoundError(
            f"Instrumental file not found for {input_file.name}. "
            f"Expected: {instrumental_path}"
        )

    return instrumental_path


def move_instrumental_file(input_file: Path):
    instrumental_path = find_demucs_output(input_file)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    target_path = OUTPUT_DIR / f"{input_file.stem}_instrumental.wav"

    shutil.copy2(instrumental_path, target_path)
    return target_path


def cleanup_temp_for_file(input_file: Path):
    model_dir = TEMP_DIR / "htdemucs" / input_file.stem
    if model_dir.exists():
        shutil.rmtree(model_dir, ignore_errors=True)


def main():
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    TEMP_DIR.mkdir(parents=True, exist_ok=True)

    audio_files = find_audio_files(INPUT_DIR)

    if not audio_files:
        print(f"No supported audio files found in: {INPUT_DIR}")
        return

    print(f"Found {len(audio_files)} file(s) to process.\n")

    successes = []
    failures = []

    for idx, audio_file in enumerate(audio_files, start=1):
        print(f"[{idx}/{len(audio_files)}] Processing: {audio_file.name}")

        try:
            run_demucs(audio_file)
            saved_path = move_instrumental_file(audio_file)
            cleanup_temp_for_file(audio_file)

            successes.append((audio_file.name, str(saved_path)))
            print(f"  -> Saved instrumental: {saved_path.name}")

        except Exception as exc:
            failures.append((audio_file.name, str(exc)))
            print(f"  -> Failed: {exc}")

    print("\nDone.")
    print(f"Successful: {len(successes)}")
    print(f"Failed: {len(failures)}")

    if failures:
        print("\nFailures:")
        for name, reason in failures:
            print(f"- {name}: {reason}")


if __name__ == "__main__":
    main()