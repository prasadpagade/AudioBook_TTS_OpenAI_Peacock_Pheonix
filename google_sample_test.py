import os
import requests
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("GOOGLE_API_KEY")
BASE = Path(__file__).resolve().parent

sample_text_path = BASE / "sample_text.txt"
with open(sample_text_path, "r") as f:
    sample_text = f.read()

def generate_google_tts():
    print("🎤 Generating GOOGLE TTS sample…")

    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-tts-1:generateSpeech"

    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": API_KEY
    }

    payload = {
        "input": { "text": sample_text },
        "voice": {
            "gender": "FEMALE",
            "name": "en-US-Neural2-F"
        },
        "audioConfig": {
            "audioEncoding": "MP3"
        }
    }

    response = requests.post(url, headers=headers, json=payload)

    if response.status_code != 200:
        print("❌ Error:", response.text)
        return

    audio_data = response.content
    out_file = BASE / "google_female_sample.mp3"
    
    with open(out_file, "wb") as f:
        f.write(audio_data)

    print(f"✅ Google TTS sample saved → {out_file}")

if __name__ == "__main__":
    generate_google_tts()
