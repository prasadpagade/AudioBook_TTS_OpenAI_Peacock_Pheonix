"""
Script to re-merge all chapter parts with higher bitrate (320k instead of 128k)
This will regenerate all final chapter files with the correct bitrate
"""
import re
import shutil
from pathlib import Path
from typing import List

# Try to import pydub for audio merging
try:
    from pydub import AudioSegment
    PYDUB_AVAILABLE = True
except ImportError:
    PYDUB_AVAILABLE = False
    print("❌ pydub not available. Cannot merge audio files.")
    exit(1)

# Directories
BASE_DIR = Path("/Users/prasadpagade/Desktop/Projects/ElevenLabs-audiobook gen")
OUTPUT_DIR = BASE_DIR / "audio_openai_chapters"
DEST_DIR = Path("/Users/prasadpagade/Desktop/Eclipse of Fire and Ice")

def log_info(message: str):
    print(f"ℹ️  {message}")

def log_error(message: str):
    print(f"❌ {message}")

def merge_mp3_chunks(chunk_paths: List[Path], final_output_path: Path) -> bool:
    """Merge multiple MP3 files into a single MP3 with 320k bitrate"""
    if not chunk_paths:
        log_error(f"No chunks to merge for {final_output_path.name}")
        return False
    
    if len(chunk_paths) == 1:
        try:
            # Even for single chunk, re-export with higher bitrate
            audio = AudioSegment.from_mp3(str(chunk_paths[0]))
            audio.export(str(final_output_path), format="mp3", bitrate="320k")
            log_info(f"   ✅ Re-exported single chunk with 320k bitrate: {final_output_path.name}")
            return True
        except Exception as e:
            log_error(f"Failed to re-export single chunk: {str(e)}")
            return False

    log_info(f"   Merging {len(chunk_paths)} chunks with 320k bitrate: {final_output_path.name}")
    
    try:
        final_audio = AudioSegment.empty()
        
        for chunk_path in chunk_paths:
            if not chunk_path.exists():
                log_error(f"Chunk file not found: {chunk_path}")
                continue
            
            segment = AudioSegment.from_mp3(str(chunk_path))
            final_audio += segment
        
        final_audio.export(str(final_output_path), format="mp3", bitrate="320k")
        log_info(f"   ✅ Merged successfully with 320k bitrate: {final_output_path.name}")
        return True
        
    except Exception as e:
        error_msg = f"pydub merge failed: {str(e)}"
        log_error(error_msg)
        return False

def remerge_all_chapters():
    """Re-merge all chapters with higher bitrate"""
    print("=" * 60)
    print("🔄 Re-merging All Chapters with 320k Bitrate")
    print("=" * 60)
    
    # Find all final files to see which chapters we have
    existing_finals = sorted(OUTPUT_DIR.glob("* (final).mp3"))
    
    if not existing_finals:
        log_error("No final chapter files found!")
        return
    
    log_info(f"Found {len(existing_finals)} existing final files\n")
    
    # Process each chapter
    success_count = 0
    for final_file in existing_finals:
        # Extract chapter number and title from filename
        match = re.match(r"Chapter (\d+) - (.+) \(final\)\.mp3", final_file.name)
        if not match:
            log_error(f"Could not parse filename: {final_file.name}")
            continue
        
        chapter_num = int(match.group(1))
        title = match.group(2)
        
        log_info(f"Processing Chapter {chapter_num:02d}: {title}")
        
        # Find all parts for this chapter
        safe_title = re.sub(r"[^\w\s\-]", "", title).replace("  ", " ").strip()
        part_pattern = f"Chapter {chapter_num:02d} - {re.escape(safe_title)} - part*.mp3"
        
        # Find all part files
        part_files = sorted(OUTPUT_DIR.glob(f"Chapter {chapter_num:02d} - {safe_title} - part*.mp3"))
        
        if not part_files:
            log_error(f"   No part files found for Chapter {chapter_num:02d}")
            continue
        
        # Sort by part number
        def get_part_number(path):
            match = re.search(r'part(\d+)', path.name)
            return int(match.group(1)) if match else 0
        
        part_files.sort(key=get_part_number)
        
        log_info(f"   Found {len(part_files)} part(s)")
        
        # Re-merge with higher bitrate
        if merge_mp3_chunks(part_files, final_file):
            success_count += 1
            log_info(f"   ✅ Chapter {chapter_num:02d} complete\n")
        else:
            log_error(f"   ❌ Failed to re-merge Chapter {chapter_num:02d}\n")
    
    print("=" * 60)
    print(f"✅ Successfully re-merged {success_count}/{len(existing_finals)} chapters")
    print("=" * 60)
    
    # Copy updated files to Desktop folder
    if DEST_DIR.exists():
        log_info("\n📁 Copying updated files to Desktop folder...")
        copied = 0
        for final_file in existing_finals:
            dest_file = DEST_DIR / final_file.name
            try:
                shutil.copy2(final_file, dest_file)
                copied += 1
            except Exception as e:
                log_error(f"Failed to copy {final_file.name}: {e}")
        
        log_info(f"✅ Copied {copied}/{len(existing_finals)} files to Desktop folder")

if __name__ == "__main__":
    remerge_all_chapters()

