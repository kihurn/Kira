"""va-blind-serve: the local listening-test page. Never serves key.json."""

import argparse
import json
import os
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from va_bakeoff.config import BakeoffSettings

PAGE = Path(__file__).parent / "static" / "index.html"
PORT = 8770


class Answer(BaseModel):
    clip_id: str
    context: str
    same_person: int | None = Field(ge=1, le=5)
    human: bool


def create_app(blind_dir: Path) -> FastAPI:
    shown = json.loads((blind_dir / "trials.json").read_text(encoding="utf-8"))
    wavs = {t["clip_id"]: blind_dir / t["wav_path"] for t in shown["trials"]}
    saved = blind_dir / "responses.json"
    app = FastAPI()

    def responses() -> dict:
        return json.loads(saved.read_text(encoding="utf-8")) if saved.exists() else {}

    @app.get("/")
    def page():
        return FileResponse(PAGE, media_type="text/html")

    @app.get("/api/state")
    def state():
        return {
            "contexts": shown["contexts"],
            "trials": [t["clip_id"] for t in shown["trials"]],
            "responses": responses(),
        }

    @app.get("/api/clip/{clip_id}")
    def clip(clip_id: str):
        if clip_id not in wavs:
            raise HTTPException(404)
        return FileResponse(wavs[clip_id], media_type="audio/wav")

    @app.post("/api/response")
    async def respond(answer: Answer):
        # async with no await: requests are handled one at a time, so no answer is overwritten
        if answer.clip_id not in wavs or answer.context not in shown["contexts"]:
            raise HTTPException(422, "unknown clip or context")
        everything = responses()
        everything[answer.clip_id] = answer.model_dump(exclude={"clip_id"})
        temp = saved.with_suffix(".tmp")
        temp.write_text(json.dumps(everything, indent=2), encoding="utf-8")
        os.replace(temp, saved)
        return {"answered": len(everything)}

    return app


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    blind_dir = BakeoffSettings(llm_model="unused").out_dir / "blind"
    print(f"open http://127.0.0.1:{PORT}")
    uvicorn.run(create_app(blind_dir), host="127.0.0.1", port=PORT, log_level="warning")
