
import os
from dotenv import load_dotenv
from google import genai

print("Starting Gemini connection test...")

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
model = os.getenv("GEMINI_MODEL")

if not api_key:
    raise ValueError("Gemini API key is missing!")

if not model:
    raise ValueError("Gemini model is missing!")

print("API key loaded successfully.")
print(f"Model selected: {model}")

try:
    client = genai.Client(api_key=api_key)

    print("Sending request to Gemini...")

    response = client.models.generate_content(
        model=model,
        contents="Explain SQL in two sentences."
    )

    print("\nGemini response:")
    print(response.text)

except Exception as error:
    print("\nGemini connection failed!")
    print(type(error).__name__, error)
