import os
import re
import time
from dotenv import load_dotenv
from elevenlabs.client import ElevenLabs
from pydub import AudioSegment

# -------------------------------------------------------
# Load API Key
# -------------------------------------------------------
load_dotenv()
API_KEY = os.getenv("ELEVENLABS_API_KEY")

if not API_KEY:
    raise ValueError("❌ ELEVENLABS_API_KEY not found in .env file")


# -------------------------------------------------------
# Config
# -------------------------------------------------------
VOICE_ID = "Z3R5wn05IrDiVCyEkUrK"  # your voice
BOOK_PATH = "book_text/Eclipse of Fire and Wings (1).txt"
OUTPUT_DIR = "output"
TEMP_DIR = "temp_chunks"
LOG_DIR = "logs"

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(TEMP_DIR, exist_ok=True)

client = ElevenLabs(api_key=API_KEY)


# -------------------------------------------------------
# Helpers
# -------------------------------------------------------

def log(msg):
    with open(os.path.join(LOG_DIR, "log.txt"), "a", encoding="utf-8") as f:
        f.write(msg + "\n")


def clean_text(t):
    """Clean unicode characters that break ElevenLabs."""
    replacements = {
        "—": "-", "–": "-", "…": "...",
        "’": "'", "“": '"', "”": '"'
    }
    for bad, good in replacements.items():
        t = t.replace(bad, good)
    return t.strip()


def chunk_text(text, max_chars=8000):
    """Split long text into safe chunks."""
    chunks = []
    text = text.strip()

    while len(text) > max_chars:
        split_at = text.rfind("\n\n", 0, max_chars)
        if split_at == -1:
            split_at = max_chars

        chunks.append(text[:split_at].strip())
        text = text[split_at:].strip()

    chunks.append(text)
    return chunks


def generate_audio_chunk(text, filepath):
    """Generate audio for a text chunk."""
    retries = 3

    for attempt in range(retries):
        try:
            audio_stream = client.text_to_speech.convert(
                voice_id=VOICE_ID,
                model_id="eleven_multilingual_v2",
                output_format="mp3_44100_128",
                text=text
            )

            binary_data = b""
            for chunk in audio_stream:
                if isinstance(chunk, bytes):
                    binary_data += chunk
                else:
                    raise ValueError("❌ Non-bytes chunk (JSON error)")

            # Basic MP3 header check
            if not (binary_data[:3] == b"ID3" or binary_data.startswith(b"\xff")):
                raise ValueError("❌ Invalid MP3 header: ElevenLabs returned error JSON")

            with open(filepath, "wb") as f:
                f.write(binary_data)

            return True

        except Exception as e:
            log(f"Error generating chunk {filepath}: {e}")
            time.sleep(1)

    return False


def stitch_audio(chapter_number, chunk_files):
    """Combine multiple MP3 chunks into one final chapter file."""
    final_audio = AudioSegment.empty()

    for file in chunk_files:
        segment = AudioSegment.from_mp3(file)
        final_audio += segment

    output_file = os.path.join(
        OUTPUT_DIR, f"{chapter_number:02d}_CHAPTER_{chapter_number}.mp3"
    )
    final_audio.export(output_file, format="mp3", bitrate="128k")

    return output_file


# -------------------------------------------------------
# Load Book
# -------------------------------------------------------
with open(BOOK_PATH, "r", encoding="utf-8") as f:
    book_text = f.read()

# Remove "End of Chapter X"
book_text = re.sub(r"End of Chapter.*", "", book_text, flags=re.IGNORECASE)
book_text = clean_text(book_text)


# -------------------------------------------------------
# Split Chapters
# -------------------------------------------------------
raw_chapters = re.split(
    r"(?=^CHAPTER\s+\d+[:\-]?)",
    book_text,
    flags=re.MULTILINE | re.IGNORECASE
)

chapters = [c.strip() for c in raw_chapters if c.strip().startswith("CHAPTER")]

print(f"📚 Total chapters found: {len(chapters)}")


# -------------------------------------------------------
# Generate ONLY Chapter 1 and 2 (test)
# -------------------------------------------------------
TEST_CHAPTERS = [0, 1]

for idx in TEST_CHAPTERS:
    chapter_num = idx + 1
    chapter_text = clean_text(chapters[idx])

    print(f"\n🎧 Processing CHAPTER {chapter_num}...")

    chunks = chunk_text(chapter_text, max_chars=7000)

    chunk_files = []
    for i, chunk in enumerate(chunks):
        chunk_file = os.path.join(TEMP_DIR, f"chapter{chapter_num}_part{i+1}.mp3")

        print(f"  🔹 Generating chunk {i+1}/{len(chunks)}...")
        ok = generate_audio_chunk(chunk, chunk_file)

        if not ok:
            print(f"  ❌ Failed chunk {i+1}, check logs.")
            continue

        chunk_files.append(chunk_file)

    if not chunk_files:
        print(f"❌ Could not generate any chunks for chapter {chapter_num}.")
        continue

    print(f"  🔄 Stitching {len(chunk_files)} chunks...")
    final_output = stitch_audio(chapter_num, chunk_files)

    print(f"✅ CHAPTER {chapter_num} complete → {final_output}")
    log(f"SUCCESS: Chapter {chapter_num} saved as {final_output}")

print("\n🎉 DONE — Chapters 1 & 2 generated and stitched.\n")
