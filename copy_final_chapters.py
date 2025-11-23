"""
Script to copy all final chapter files to a new folder on Desktop
"""
import shutil
from pathlib import Path

# Source directory
SOURCE_DIR = Path("/Users/prasadpagade/Desktop/Projects/ElevenLabs-audiobook gen/audio_openai_chapters")

# Destination directory on Desktop
DEST_DIR = Path("/Users/prasadpagade/Desktop/Eclipse of Fire and Ice")

# Create destination directory if it doesn't exist
DEST_DIR.mkdir(exist_ok=True)

print("=" * 60)
print("📁 Copying Final Chapter Files")
print("=" * 60)
print(f"Source: {SOURCE_DIR}")
print(f"Destination: {DEST_DIR}\n")

# Find all final chapter files
final_files = sorted(SOURCE_DIR.glob("* (final).mp3"))

if not final_files:
    print("❌ No final chapter files found!")
    exit(1)

print(f"Found {len(final_files)} final chapter file(s):\n")

copied_count = 0
for file in final_files:
    dest_file = DEST_DIR / file.name
    try:
        shutil.copy2(file, dest_file)
        print(f"✅ Copied: {file.name}")
        copied_count += 1
    except Exception as e:
        print(f"❌ Failed to copy {file.name}: {e}")

print("\n" + "=" * 60)
print(f"✅ Successfully copied {copied_count}/{len(final_files)} files")
print(f"📁 Destination: {DEST_DIR}")
print("=" * 60)

