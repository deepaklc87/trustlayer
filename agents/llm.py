"""
One place that talks to Nemotron, so every agent uses the same model and settings.
"""
import os
import re
import time
from pathlib import Path

from dotenv import load_dotenv
from openai import APIStatusError, OpenAI

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"
client = OpenAI(base_url="https://integrate.api.nvidia.com/v1", api_key=os.getenv("NVIDIA_API_KEY"))


def ask(system, user, temperature=0.2, max_tokens=4096, retries=3):
    """Send one question to the model and return its text reply."""
    for attempt in range(retries):
        try:
            response = client.chat.completions.create(
                model=MODEL,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                temperature=temperature,
                top_p=0.95,
                max_tokens=max_tokens,
            )
            text = response.choices[0].message.content or ""
            # some reasoning models include their thinking; keep only the final answer
            return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
        except APIStatusError as e:
            busy = e.status_code in (429, 500, 502, 503, 504)
            if busy and attempt < retries - 1:
                wait = 10 * (attempt + 1)
                print(f"  (model busy, status {e.status_code}, trying again in {wait}s)")
                time.sleep(wait)
                continue
            raise


def extract_sql(text):
    """Pull the SQL out of a reply that may wrap it in ```sql ... ``` fences."""
    blocks = re.findall(r"```(?:sql)?\s*(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    sql = blocks[-1] if blocks else text
    return sql.strip().rstrip(";").strip()