"""Minimal FastAPI app for the Lambda packaging spike."""

import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from mangum import Mangum
from pydantic import BaseModel, Field

PRODUCTION = os.environ.get("APP_ENV", "production") == "production"

app = FastAPI(
    title="spike",
    # In production the interactive docs and the schema are not served at all.
    docs_url=None if PRODUCTION else "/docs",
    redoc_url=None if PRODUCTION else "/redoc",
    openapi_url=None if PRODUCTION else "/openapi.json",
)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # FastAPI's default 422 echoes the submitted input; return a stable code instead.
    return JSONResponse(status_code=400, content={"error": "invalid_request", "message": "The request is not valid."})


class Question(BaseModel):
    text: str = Field(min_length=1, max_length=800)


@app.get("/health")
def health():
    return {"status": "ok", "version": "spike"}


@app.post("/echo-length")
def echo_length(question: Question):
    return {"length": len(question.text)}


handler = Mangum(app, lifespan="off")
