"""
Script to regenerate Chapter 30 only.
Reuses the same chunking and generation logic as generate_full_book.py
"""
import os
import re
import shutil
from pathlib import Path
from typing import List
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
# CONFIG (same as main script)
# ------------------------
VOICE_NAME = "sage"
MODEL_NAME = "gpt-4o-mini-tts"
MAX_WORDS_PER_CHUNK = 700
MAX_CHARS_PER_CHUNK = 5000

BOOK_PATH = BASE_DIR / "book_text" / "Eclipse of Fire and Wings (1).txt"
OUTPUT_DIR = BASE_DIR / "audio_openai_chapters"

# Initialize OpenAI client
client = OpenAI()
FFMPEG_AVAILABLE = shutil.which("ffmpeg") is not None


def log_info(message: str):
    print(f"ℹ️  {message}")


def log_error(message: str):
    print(f"❌ {message}")


def load_book(path: Path) -> str:
    """Load book text from file"""
    if not path.exists():
        raise FileNotFoundError(f"Book file not found at: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def split_into_chapters(book_text: str) -> List[dict]:
    """Splits the book into chapters"""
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

    if current_title is not None and current_lines:
        chapters.append({
            "index": current_index,
            "title": current_title.strip() or f"Chapter {current_index}",
            "text": "\n".join(current_lines).strip()
        })

    chapters.sort(key=lambda c: c["index"])
    return chapters


def chunk_chapter(text: str) -> List[str]:
    """Split chapter text into chunks (same logic as main script)"""
    sentences = re.split(r'([.!?]+[\s\n]+)', text)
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
        
        if sentence_word_count > MAX_WORDS_PER_CHUNK or sentence_char_count > MAX_CHARS_PER_CHUNK:
            if current_chunk.strip():
                chunks.append(current_chunk.strip())
                current_chunk = ""
                current_word_count = 0
                current_char_count = 0
            
            words = sentence.split()
            split_size = min(MAX_WORDS_PER_CHUNK, 600)
            for word_idx in range(0, len(words), split_size):
                chunk_words = words[word_idx:word_idx + split_size]
                chunk_text = " ".join(chunk_words)
                if len(chunk_text) > MAX_CHARS_PER_CHUNK:
                    for char_idx in range(0, len(chunk_text), MAX_CHARS_PER_CHUNK):
                        chunks.append(chunk_text[char_idx:char_idx + MAX_CHARS_PER_CHUNK].strip())
                else:
                    chunks.append(chunk_text)
            continue

        would_exceed_words = current_word_count + sentence_word_count > MAX_WORDS_PER_CHUNK
        would_exceed_chars = current_char_count + sentence_char_count > MAX_CHARS_PER_CHUNK
        
        if would_exceed_words or would_exceed_chars:
            if current_chunk.strip():
                chunks.append(current_chunk.strip())
                current_chunk = sentence
                current_word_count = sentence_word_count
                current_char_count = sentence_char_count
            else:
                if sentence_char_count > MAX_CHARS_PER_CHUNK:
                    for j in range(0, len(sentence), MAX_CHARS_PER_CHUNK):
                        chunks.append(sentence[j:j + MAX_CHARS_PER_CHUNK].strip())
                else:
                    chunks.append(sentence.strip())
                current_word_count = 0
                current_char_count = 0
        else:
            if current_chunk:
                current_chunk += " " + sentence
            else:
                current_chunk = sentence
            current_word_count += sentence_word_count
            current_char_count += sentence_char_count

    if current_chunk.strip():
        chunks.append(current_chunk.strip())

    final_chunks = []
    for chunk in chunks:
        chunk_words = len(chunk.split())
        chunk_chars = len(chunk)
        
        if chunk_words > MAX_WORDS_PER_CHUNK or chunk_chars > MAX_CHARS_PER_CHUNK:
            words = chunk.split()
            split_size = min(MAX_WORDS_PER_CHUNK, 600)
            for word_idx in range(0, len(words), split_size):
                final_chunks.append(" ".join(words[word_idx:word_idx + split_size]))
        else:
            final_chunks.append(chunk)

    return final_chunks if final_chunks else [text]


def generate_audio_chunk(text: str, output_path: Path) -> bool:
    """Generate audio from text using OpenAI TTS API"""
    try:
        log_info(f"   Generating audio: {output_path.name}")
        
        response = client.audio.speech.create(
            model=MODEL_NAME,
            voice=VOICE_NAME,
            input=text
        )
        
        audio_bytes = response.read()
        
        with open(output_path, "wb") as f:
            f.write(audio_bytes)
        
        log_info(f"   ✅ Saved: {output_path.name}")
        return True
        
    except Exception as e:
        error_msg = f"Failed to generate audio for {output_path.name}: {str(e)}"
        log_error(error_msg)
        return False


def merge_mp3_chunks(chunk_paths: List[Path], final_output_path: Path) -> bool:
    """Merge multiple MP3 files into a single MP3"""
    if not chunk_paths:
        log_error(f"No chunks to merge for {final_output_path.name}")
        return False
    
    if len(chunk_paths) == 1:
        try:
            shutil.copy2(chunk_paths[0], final_output_path)
            log_info(f"   ✅ Copied single chunk to: {final_output_path.name}")
            return True
        except Exception as e:
            log_error(f"Failed to copy single chunk: {str(e)}")
            return False

    log_info(f"   Merging {len(chunk_paths)} chunks into: {final_output_path.name}")
    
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
            log_error(error_msg)
    
    log_error("Cannot merge - pydub not available or failed")
    return False


def regenerate_chapter_30():
    """Regenerate Chapter 30 only"""
    print("=" * 60)
    print("🔄 Regenerating Chapter 30: THE VOW")
    print("=" * 60)
    
    # Load book and get Chapter 30
    book_text = load_book(BOOK_PATH)
    chapters = split_into_chapters(book_text)
    
    # Find Chapter 30
    chapter_30 = None
    for chapter in chapters:
        if chapter["index"] == 30:
            chapter_30 = chapter
            break
    
    if not chapter_30:
        log_error("Chapter 30 not found!")
        return
    
    idx = chapter_30["index"]
    title = chapter_30["title"]
    text = chapter_30["text"]
    
    log_info(f"Chapter 30: {title}")
    log_info(f"Text length: {len(text)} characters, ~{len(text.split())} words")
    
    # Chunk the chapter
    chunks = chunk_chapter(text)
    log_info(f"Split into {len(chunks)} chunk(s)\n")
    
    # Generate audio for each chunk
    chunk_paths = []
    safe_title = re.sub(r"[^\w\s\-]", "", title).replace("  ", " ").strip()
    
    for i, chunk in enumerate(chunks, start=1):
        chunk_filename = f"Chapter {idx:02d} - {safe_title} - part{i}.mp3"
        chunk_path = OUTPUT_DIR / chunk_filename
        
        # Check if file already exists
        if chunk_path.exists():
            log_info(f"   ✅ Part {i}/{len(chunks)} already exists: {chunk_path.name}")
            chunk_paths.append(chunk_path)
        else:
            log_info(f"   🔄 Generating part {i}/{len(chunks)}: {chunk_path.name}")
            success = generate_audio_chunk(chunk, chunk_path)
            if success:
                chunk_paths.append(chunk_path)
            else:
                log_error(f"Failed to generate chunk {i}/{len(chunks)} for Chapter {idx:02d}")
    
    if not chunk_paths:
        log_error("No audio chunks generated for Chapter 30. Cannot merge.")
        return
    
    # Check if we have all parts
    if len(chunk_paths) < len(chunks):
        log_info(f"⚠️  Warning: Only {len(chunk_paths)}/{len(chunks)} parts generated.")
        log_info("   Merging available parts...")
    
    # Sort chunk paths by part number to ensure correct order
    def get_part_number(path):
        match = re.search(r'part(\d+)', path.name)
        return int(match.group(1)) if match else 0
    
    chunk_paths.sort(key=get_part_number)
    
    # Merge chunks into final chapter file
    final_filename = f"Chapter {idx:02d} - {safe_title} (final).mp3"
    final_path = OUTPUT_DIR / final_filename
    
    merge_success = merge_mp3_chunks(chunk_paths, final_path)
    
    if merge_success:
        log_info(f"\n✅ Chapter 30 complete: {final_path.name}")
        log_info(f"   Merged {len(chunk_paths)} parts into final file")
    else:
        log_error("Failed to merge Chapter 30, but individual chunks are saved.")
    
    print("=" * 60)
    print("✅ Chapter 30 regeneration complete!")
    print("=" * 60)


if __name__ == "__main__":
    regenerate_chapter_30()
