"""Creates the Gemini chat model used by every agent."""
from langchain_google_genai import ChatGoogleGenerativeAI

from concierge import config


def get_model():
    return ChatGoogleGenerativeAI(
        model=config.GEMINI_MODEL,
        temperature=0,   # predictable answers, better for tool use and traces
        max_retries=6,   # waits and retries when the free tier says "too many requests" (429)
    )