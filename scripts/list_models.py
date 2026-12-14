"""Print the models your keys can use, so you can set OPENAI_MODEL / GEMINI_MODEL (names are never hard-coded).

    python -m scripts.list_models
"""

from __future__ import annotations

import os


def main() -> int:
    if os.environ.get("OPENAI_API_KEY"):
        from openai import OpenAI

        try:
            ids = sorted(m.id for m in OpenAI().models.list())
            print("OpenAI models:", *ids, sep="\n  ")
        except Exception as e:  # noqa: BLE001 - report, do not crash (expired / revoked key is the common case)
            print(f"OpenAI: could not list models ({type(e).__name__}: {str(e)[:140]})")
    else:
        print("OPENAI_API_KEY not set: skipping OpenAI")
    if os.environ.get("GEMINI_API_KEY"):
        from google import genai

        try:
            client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
            names = sorted(m.name for m in client.models.list())
            print("Gemini models:", *names, sep="\n  ")
        except Exception as e:  # noqa: BLE001
            print(f"Gemini: could not list models ({type(e).__name__}: {str(e)[:140]})")
    else:
        print("GEMINI_API_KEY not set: skipping Gemini")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
