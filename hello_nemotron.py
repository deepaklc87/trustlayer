import os
from dotenv import load_dotenv
from openai import OpenAI, APIStatusError

load_dotenv()
key = os.getenv("NVIDIA_API_KEY")

# Check the key loaded, without showing it
print("Key found:", key is not None)
if key:
    print("Starts with nvapi-:", key.startswith("nvapi-"))
    print("Key ends with:", key[-3:])
    print("Has spaces or quotes:", key != key.strip().strip('"').strip("'"))

client = OpenAI(
    base_url="https://integrate.api.nvidia.com/v1",
    api_key=key,
)

try:
    response = client.chat.completions.create(
        model="nvidia/nemotron-3.5-super-vl-120b-a12b",
        messages=[{"role": "user", "content": "Explain a SQL LEFT JOIN in two sentences."}],
        temperature=1,
        top_p=0.95,
        max_tokens=4096,
    )
    print("\nANSWER:\n", response.choices[0].message.content)
except APIStatusError as e:
    print("\nSTATUS:", e.status_code)
    print("DETAILS:", e.response.text)
except Exception as e:
    print("\nOTHER ERROR:", e)