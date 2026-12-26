"""Project-local entry point. Changes only this Python process and its children."""
import argparse
import os

from app.config import local_settings


def configure_local():
    values = local_settings()
    for name in ("OPENAI_API_KEY", "OPENAI_GENERATION_MODEL"):
        inherited = os.environ.pop(name, None)
        if inherited is not None and inherited.strip() != (values.get(name) or "").strip():
            print(f"Ignoring conflicting inherited {name} for this local process.")
    os.environ["UPLOADS_ENABLED"] = "false"
    os.environ["LANGSMITH_TRACING"] = "false"
    print("Local OpenAI file key configured:", bool((values.get("OPENAI_API_KEY") or "").strip()))
    print("Uploads disabled.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="Check configuration without starting the server")
    args = parser.parse_args()
    configure_local()
    if not args.check:
        import uvicorn
        uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
