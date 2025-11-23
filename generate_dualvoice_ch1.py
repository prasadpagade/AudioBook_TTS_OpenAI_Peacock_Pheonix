import os
import re
import time
from dotenv import load_dotenv
from pydub import AudioSegment
from elevenlabs.client import ElevenLabs

# -------------------------------------------------------
# Load API Key
# -------------------------------------------------------
load_dotenv()
API_KEY = os.getenv("ELEVENLABS_API_KEY")
if not API_KEY:
    raise ValueError("❌ ELEVENLABS_API_KEY missing from .env")

client = ElevenLabs(api_key=API_KEY)

# -------------------------------------------------------
# Voices
# -------------------------------------------------------
NARRATOR_VOICE = "Z3R5wn05IrDiVCyEkUrK"
VIHAN_VOICE = "uZ9ZDAK862sFvVFUOWMa"

BOOK_PATH = "book_text/Eclipse of Fire and Wings (1).txt"
OUTPUT_DIR = "output_dual"
TEMP_DIR = "temp_dual"
LOG_DIR = "logs"

os.makedirs(OUTPUT_DIR, exist_ok=True)
os.makedirs(TEMP_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)


# -------------------------------------------------------
# Helpers
# -------------------------------------------------------
def log(msg):
    with open(f"{LOG_DIR}/dual_log.txt", "a") as f:
        f.write(msg + "\n")


def clean_text(t):
    """Remove unicode that breaks ElevenLabs."""
    replacements = {
        "—": "-", "–": "-", "…": "...",
        "’": "'", "“": '"', "”": '"'
    }
    for bad, good in replacements.items():
        t = t.replace(bad, good)
    return t.strip()


def tts(text, voice_id, outfile):
    """Send TTS request and write MP3 safely."""
    retries = 3
    for attempt in range(retries):
        try:
            audio = client.text_to_speech.convert(
                voice_id=voice_id,
                model_id="eleven_multilingual_v2",
                output_format="mp3_44100_128",
                text=text
            )

            data = b""
            for chunk in audio:
                if isinstance(chunk, bytes):
                    data += chunk
                else:
                    raise ValueError("JSON error chunk")

            if not (data.startswith(b"ID3") or data.startswith(b"\xff")):
                raise ValueError("Invalid MP3 header")

            with open(outfile, "wb") as f:
                f.write(data)

            return True

        except Exception as e:
            log(f"TTS error on {outfile}: {e}")
            time.sleep(1)

    return False


def assemble(parts, outfile):
    """Combine narrator + vihan segments in proper order."""
    final = AudioSegment.silent(200)

    for p in parts:
        segment = AudioSegment.from_mp3(p)
        final += segment
        final += AudioSegment.silent(200)

    final.export(outfile, format="mp3", bitrate="128k")
    return outfile


# -------------------------------------------------------
# Load Chapter 1
# -------------------------------------------------------
with open(BOOK_PATH, "r", encoding="utf-8") as f:
    text = f.read()

text = clean_text(text)
chapters = re.split(r"(?=^CHAPTER\s+1[:\-]?)", text, flags=re.MULTILINE)
chapter1 = chapters[1] if len(chapters) > 1 else ""

# Remove CHAPTER header for cleaner reading
chapter1 = re.sub(r"CHAPTER\s+1[:\-]?.*\n", "", chapter1, flags=re.IGNORECASE)


# -------------------------------------------------------
# Split into narrator / vihan parts
# -------------------------------------------------------
parts = []
lines = chapter1.split("\n")

current_block = ""
current_speaker = "narrator"

def flush():
    global current_block
    if current_block.strip():
        parts.append((current_speaker, current_block.strip()))
    current_block = ""


for line in lines:
    line_clean = line.strip()

    # Detect Vihan lines (simple but effective)
    if line_clean.startswith("Vihan"):
        flush()
        current_speaker = "vihan"
        current_block += line_clean.replace("Vihan:", "").strip() + "\n"

    else:
        if current_speaker != "narrator":
            flush()
            current_speaker = "narrator"
        current_block += line_clean + "\n"

flush()


# -------------------------------------------------------
# Generate dual voice audio
# -------------------------------------------------------
audio_files = []

for i, (speaker, block) in enumerate(parts, start=1):
    outfile = f"{TEMP_DIR}/ch1_part_{i}.mp3"
    voice = VIHAN_VOICE if speaker == "vihan" else NARRATOR_VOICE

    print(f"🎤 [{speaker}] generating part {i} ...")
    ok = tts(block, voice, outfile)

    if ok:
        audio_files.append(outfile)
    else:
        print(f"❌ Failed on part {i}, check logs")


# -------------------------------------------------------
# Stitch together
# -------------------------------------------------------
final_file = f"{OUTPUT_DIR}/CHAPTER_1_DUAL_VOICE.mp3"
assemble(audio_files, final_file)

print("\n🎉 DONE! Dual-voice Chapter 1 created:")
print(final_file)
