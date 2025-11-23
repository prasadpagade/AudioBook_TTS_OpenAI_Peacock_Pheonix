import os
import re
import subprocess
import shutil
from pathlib import Path
from typing import List, Dict
from openai import OpenAI
from dotenv import load_dotenv

# Try to import pydub for audio merging
try:
    from pydub import AudioSegment
    PYDUB_AVAILABLE = True
except ImportError:
    PYDUB_AVAILABLE = False

# Load .env with absolute path
BASE_DIR = Path("/Users/prasadpagade/Desktop/Projects/ElevenLabs-audiobook gen")
ENV_PATH = BASE_DIR / ".env"
load_dotenv(dotenv_path=str(ENV_PATH))

# ------------------------
# CONFIG
# ------------------------
VOICE_NAME = "sage"  # calm, soothing storyteller
MODEL_NAME = "gpt-4o-mini-tts"
MAX_WORDS_PER_CHUNK = 700  # ~900-950 tokens max (conservative for 2000 token limit)
MAX_CHARS_PER_CHUNK = 5000  # ~1250 tokens max (very conservative margin)

BOOK_PATH = BASE_DIR / "book_text" / "Eclipse of Fire and Wings (1).txt"
OUTPUT_DIR = BASE_DIR / "audio_openai_chapters"
LOGS_DIR = BASE_DIR / "logs"
ERROR_LOG = LOGS_DIR / "full_book_errors.log"

# Ensure directories exist
OUTPUT_DIR.mkdir(exist_ok=True)
LOGS_DIR.mkdir(exist_ok=True)

# Initialize OpenAI client
client = OpenAI()

# Check for ffmpeg availability (required for MP3 merging)
FFMPEG_AVAILABLE = shutil.which("ffmpeg") is not None


# ------------------------
# LOGGING
# ------------------------
def log_error(message: str):
    """Log error to file and print to console"""
    error_msg = f"[ERROR] {message}\n"
    print(f"❌ {message}")
    with open(ERROR_LOG, "a", encoding="utf-8") as f:
        f.write(error_msg)


def log_info(message: str):
    """Log info message to console"""
    print(f"ℹ️  {message}")


# ------------------------
# BOOK LOADING & PARSING
# ------------------------
def load_book(path: Path) -> str:
    """Load book text from file"""
    if not path.exists():
        raise FileNotFoundError(f"Book file not found at: {path}")
    log_info(f"Loading book from: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def split_into_chapters(book_text: str) -> List[Dict]:
    """
    Splits the book into chapters based on lines starting with 'CHAPTER'.
    Returns a list of dicts: { "index": int, "title": str, "text": str }
    """
    lines = book_text.splitlines()
    chapters = []
    current_title = None
    current_lines = []
    current_index = None

    chapter_header_regex = re.compile(
        r"^\s*CHAPTER\s+(\d+)\s*[:\-]?\s*(.*)$",
        re.IGNORECASE
    )

    for line in lines:
        m = chapter_header_regex.match(line)
        if m:
            # flush previous chapter
            if current_title is not None:
                chapters.append({
                    "index": current_index,
                    "title": current_title.strip() or f"Chapter {current_index}",
                    "text": "\n".join(current_lines).strip()
                })
                current_lines = []

            current_index = int(m.group(1))
            possible_title = m.group(2).strip()
            current_title = possible_title if possible_title else f"Chapter {current_index}"
        else:
            if current_title is not None:
                current_lines.append(line)

    # flush last chapter
    if current_title is not None and current_lines:
        chapters.append({
            "index": current_index,
            "title": current_title.strip() or f"Chapter {current_index}",
            "text": "\n".join(current_lines).strip()
        })

    # sort by index just in case
    chapters.sort(key=lambda c: c["index"])
    return chapters


# ------------------------
# TEXT CHUNKING
# ------------------------
def chunk_chapter(text: str) -> List[str]:
    """
    Split chapter text into chunks that stay well under the 2000 token limit.
    Uses both word count (~1000 words) and character count (~6500 chars) for safety.
    Preserves sentence boundaries.
    """
    # Split into sentences first
    sentences = re.split(r'([.!?]+[\s\n]+)', text)
    # Rejoin sentences with their punctuation
    sentences_list = []
    i = 0
    while i < len(sentences):
        if i + 1 < len(sentences):
            sentences_list.append(sentences[i] + sentences[i + 1])
            i += 2
        else:
            sentences_list.append(sentences[i])
            i += 1

    chunks = []
    current_chunk = ""
    current_word_count = 0
    current_char_count = 0

    for sentence in sentences_list:
        sentence_word_count = len(sentence.split())
        sentence_char_count = len(sentence)
        
        # If single sentence exceeds both limits, split by words
        if sentence_word_count > MAX_WORDS_PER_CHUNK or sentence_char_count > MAX_CHARS_PER_CHUNK:
            # Flush current chunk first
            if current_chunk.strip():
                chunks.append(current_chunk.strip())
                current_chunk = ""
                current_word_count = 0
                current_char_count = 0
            
            # Split long sentence - use smaller size to be safe
            words = sentence.split()
            split_size = min(MAX_WORDS_PER_CHUNK, 600)  # Extra conservative
            for word_idx in range(0, len(words), split_size):
                chunk_words = words[word_idx:word_idx + split_size]
                chunk_text = " ".join(chunk_words)
                # Double-check character limit
                if len(chunk_text) > MAX_CHARS_PER_CHUNK:
                    # Split further by character count if needed
                    for char_idx in range(0, len(chunk_text), MAX_CHARS_PER_CHUNK):
                        chunks.append(chunk_text[char_idx:char_idx + MAX_CHARS_PER_CHUNK].strip())
                else:
                    chunks.append(chunk_text)
            continue

        # Check if adding this sentence would exceed limits (check both)
        would_exceed_words = current_word_count + sentence_word_count > MAX_WORDS_PER_CHUNK
        would_exceed_chars = current_char_count + sentence_char_count > MAX_CHARS_PER_CHUNK
        
        if would_exceed_words or would_exceed_chars:
            if current_chunk.strip():
                chunks.append(current_chunk.strip())
                current_chunk = sentence
                current_word_count = sentence_word_count
                current_char_count = sentence_char_count
            else:
                # Edge case: single sentence that's too large, split it
                if sentence_char_count > MAX_CHARS_PER_CHUNK:
                    # Split by character count
                    for j in range(0, len(sentence), MAX_CHARS_PER_CHUNK):
                        chunks.append(sentence[j:j + MAX_CHARS_PER_CHUNK].strip())
                else:
                    chunks.append(sentence.strip())
                current_word_count = 0
                current_char_count = 0
        else:
            # Add sentence to current chunk
            if current_chunk:
                current_chunk += " " + sentence
            else:
                current_chunk = sentence
            current_word_count += sentence_word_count
            current_char_count += sentence_char_count

    # Add final chunk
    if current_chunk.strip():
        chunks.append(current_chunk.strip())

    # Final safety check: ensure no chunk exceeds limits
    final_chunks = []
    for chunk in chunks:
        chunk_words = len(chunk.split())
        chunk_chars = len(chunk)
        
        if chunk_words > MAX_WORDS_PER_CHUNK or chunk_chars > MAX_CHARS_PER_CHUNK:
            # Split further if needed
            words = chunk.split()
            split_size = min(MAX_WORDS_PER_CHUNK, 600)  # Extra conservative
            for word_idx in range(0, len(words), split_size):
                final_chunks.append(" ".join(words[word_idx:word_idx + split_size]))
        else:
            final_chunks.append(chunk)

    return final_chunks if final_chunks else [text]


# ------------------------
# AUDIO GENERATION
# ------------------------
def generate_audio_chunk(text: str, output_path: Path) -> bool:
    """
    Generate audio from text using OpenAI TTS API.
    Returns True if successful, False otherwise.
    """
    try:
        log_info(f"   Generating audio: {output_path.name}")
        
        # Call OpenAI TTS API (correct current API usage)
        response = client.audio.speech.create(
            model=MODEL_NAME,
            voice=VOICE_NAME,
            input=text
        )
        
        # Read audio bytes
        audio_bytes = response.read()
        
        # Write to file
        with open(output_path, "wb") as f:
            f.write(audio_bytes)
        
        log_info(f"   ✅ Saved: {output_path.name}")
        return True
        
    except Exception as e:
        error_msg = f"Failed to generate audio for {output_path.name}: {str(e)}"
        log_error(error_msg)
        return False


# ------------------------
# AUDIO MERGING
# ------------------------
def merge_mp3_chunks(chunk_paths: List[Path], final_output_path: Path) -> bool:
    """
    Merge multiple MP3 files into a single MP3.
    Uses pydub if available, otherwise tries ffmpeg directly.
    Returns True if successful, False otherwise.
    """
    if not chunk_paths:
        log_error(f"No chunks to merge for {final_output_path.name}")
        return False
    
    if len(chunk_paths) == 1:
        # Only one chunk, just copy it
        try:
            shutil.copy2(chunk_paths[0], final_output_path)
            log_info(f"   ✅ Copied single chunk to: {final_output_path.name}")
            return True
        except Exception as e:
            log_error(f"Failed to copy single chunk: {str(e)}")
            return False

    log_info(f"   Merging {len(chunk_paths)} chunks into: {final_output_path.name}")
    
    # Try pydub first (cleaner API, same as other scripts)
    if PYDUB_AVAILABLE:
        try:
            final_audio = AudioSegment.empty()
            
            for chunk_path in chunk_paths:
                if not chunk_path.exists():
                    log_error(f"Chunk file not found: {chunk_path}")
                    continue
                
                segment = AudioSegment.from_mp3(str(chunk_path))
                final_audio += segment
            
            final_audio.export(str(final_output_path), format="mp3", bitrate="320k")
            log_info(f"   ✅ Merged successfully using pydub: {final_output_path.name}")
            return True
            
        except Exception as e:
            error_msg = f"pydub merge failed: {str(e)}"
            if "ffmpeg" in str(e).lower():
                error_msg += "\n   Note: pydub requires ffmpeg for MP3 support."
            log_error(error_msg)
            # Fall through to try ffmpeg directly
    
    # Fallback to ffmpeg directly (if pydub failed or not available)
    if FFMPEG_AVAILABLE:
        try:
            # Create a temporary file list for ffmpeg concat
            temp_list_file = final_output_path.parent / f".concat_list_{final_output_path.stem}.txt"
            with open(temp_list_file, "w", encoding="utf-8") as f:
                for chunk_path in chunk_paths:
                    # Escape single quotes and use absolute path
                    abs_path = chunk_path.resolve()
                    f.write(f"file '{abs_path}'\n")
            
            # Use ffmpeg concat demuxer (more reliable than concat protocol)
            cmd = [
                "ffmpeg",
                "-y",  # Overwrite output file
                "-f", "concat",
                "-safe", "0",
                "-i", str(temp_list_file),
                "-c", "copy",  # Copy codec (no re-encoding, faster)
                str(final_output_path)
            ]
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=False
            )
            
            # Clean up temp list file
            if temp_list_file.exists():
                temp_list_file.unlink()
            
            if result.returncode != 0:
                log_error(f"ffmpeg merge failed: {result.stderr}")
                return False
            
            log_info(f"   ✅ Merged successfully using ffmpeg: {final_output_path.name}")
            return True
            
        except Exception as e:
            log_error(f"ffmpeg merge error: {str(e)}")
            return False
    else:
        # Neither pydub nor ffmpeg available
        log_error(
            f"Cannot merge audio files - neither pydub nor ffmpeg is available.\n"
            f"   Individual chunk files are saved in: {OUTPUT_DIR}\n"
            f"   To enable merging, install ffmpeg:\n"
            f"      macOS: brew install ffmpeg\n"
            f"      Or install pydub: pip install pydub\n"
            f"      (Note: pydub also requires ffmpeg for MP3 support)"
        )
        return False


# ------------------------
# MAIN GENERATION
# ------------------------
def generate_full_book():
    """
    Main function to generate full audiobook.
    Loads book, splits chapters, generates audio chunks, merges per chapter.
    """
    try:
        # Check dependencies at startup
        log_info("=" * 60)
        log_info("📘 Starting Audiobook Generation")
        log_info("=" * 60)
        
        if not FFMPEG_AVAILABLE and not PYDUB_AVAILABLE:
            log_info("⚠️  Warning: Audio merging will not work.")
            log_info("   Individual chunk files will still be generated.")
            log_info("   To enable merging, install ffmpeg: brew install ffmpeg")
        elif not FFMPEG_AVAILABLE:
            log_info("⚠️  Warning: ffmpeg not found. pydub requires ffmpeg for MP3 merging.")
            log_info("   Install ffmpeg: brew install ffmpeg")
        elif not PYDUB_AVAILABLE:
            log_info("ℹ️  Using ffmpeg directly for merging (pydub not installed).")
        else:
            log_info("✅ Audio merging dependencies available (pydub + ffmpeg)")
        
        log_info("")  # Blank line for readability
        
        book_text = load_book(BOOK_PATH)
        
        # Split into chapters
        log_info("Splitting book into chapters...")
        chapters = split_into_chapters(book_text)
        log_info(f"Found {len(chapters)} chapter(s).\n")
        
        if not chapters:
            log_error("No chapters found in book!")
            return
        
        # Process each chapter
        for chapter in chapters:
            idx = chapter["index"]
            title = chapter["title"]
            text = chapter["text"]
            
            # Skip empty chapters
            if not text.strip():
                log_info(f"⚠️  Skipping empty Chapter {idx:02d}: {title}\n")
                continue
            
            log_info(f"🎧 Processing Chapter {idx:02d}: {title}")
            log_info(f"   Text length: {len(text)} characters, ~{len(text.split())} words")
            
            # Chunk the chapter
            chunks = chunk_chapter(text)
            log_info(f"   Split into {len(chunks)} chunk(s)")
            
            # Generate audio for each chunk
            chunk_paths = []
            safe_title = re.sub(r"[^\w\s\-]", "", title).replace("  ", " ").strip()
            
            for i, chunk in enumerate(chunks, start=1):
                chunk_filename = f"Chapter {idx:02d} - {safe_title} - part{i}.mp3"
                chunk_path = OUTPUT_DIR / chunk_filename
                
                success = generate_audio_chunk(chunk, chunk_path)
                if success:
                    chunk_paths.append(chunk_path)
                else:
                    log_error(f"Failed to generate chunk {i}/{len(chunks)} for Chapter {idx:02d}")
                    # Continue with other chunks even if one fails
            
            if not chunk_paths:
                log_error(f"No audio chunks generated for Chapter {idx:02d}. Skipping merge.")
                continue
            
            # Merge chunks into final chapter file
            final_filename = f"Chapter {idx:02d} - {safe_title} (final).mp3"
            final_path = OUTPUT_DIR / final_filename
            
            merge_success = merge_mp3_chunks(chunk_paths, final_path)
            
            if merge_success:
                log_info(f"✅ Chapter {idx:02d} complete: {final_path.name}\n")
            else:
                log_error(f"Failed to merge Chapter {idx:02d}, but individual chunks are saved.\n")
        
        # Summary
        log_info("=" * 60)
        log_info("✅ Audiobook Generation Complete!")
        log_info(f"📁 Output directory: {OUTPUT_DIR}")
        log_info(f"📋 Error log: {ERROR_LOG}")
        log_info("=" * 60)
        
    except Exception as e:
        error_msg = f"Fatal error in generate_full_book: {str(e)}"
        log_error(error_msg)
        raise


if __name__ == "__main__":
    # Clear previous error log
    if ERROR_LOG.exists():
        ERROR_LOG.unlink()
    
    generate_full_book()
