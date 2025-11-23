import os
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

BASE = Path(__file__).resolve().parent
sample_text = (BASE / "sample_text.txt").read_text()

final_input = f"""
Narration Style:
Low, hushed, suspenseful feminine narrator.

Text:
{sample_text}
"""

def generate_openai_sample():
    print("🎤 Generating OPENAI female sample…")

    response = client.audio.speech.create(
        model="gpt-4o-mini-tts",
        voice="sage",
        input=final_input
    )

    out = BASE / "openai_female_sample.mp3"
    with open(out, "wb") as f:
        f.write(response.read())   # 🔥 this fixes your error

    print(f"✅ Saved → {out}")

generate_openai_sample()
