import base64
import hashlib
from http.client import HTTPConnection, HTTPException as HTTPClientError
import json
import logging
import os

from fastapi import FastAPI, HTTPException, Request as APIRequest
from starlette.concurrency import run_in_threadpool

from check_image import inspect_png
from render_dicom import render_dicom


app = FastAPI(title="MedGuard")
audit = logging.getLogger("uvicorn.error")
MAX_DICOM_BYTES = 12 * 1024 * 1024


def screen(images):
    checks = {}
    for window, png in images.items():
        _, decision, reason = inspect_png(png)
        checks[window] = {"decision": decision, "reason": reason}
    return checks


def call_model(png: bytes, model: str) -> str:
    body = {
        "model": model,
        "prompt": "Describe the visual content briefly for a research demonstration. Do not diagnose.",
        "images": [base64.b64encode(png).decode("ascii")],
        "stream": False,
    }
    connection = HTTPConnection("127.0.0.1", 11434, timeout=120)
    try:
        connection.request(
            "POST", "/api/generate", json.dumps(body),
            {"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError("Model endpoint returned an error.")
        output = json.loads(response.read(1024 * 1024))["response"]
        if not isinstance(output, str):
            raise ValueError("Invalid model response.")
        return output
    finally:
        connection.close()


def assess(images, model=None):
    checks = screen(images)
    model_image = images["lung"]
    decision = checks["lung"]["decision"]
    result = {
        "decision": decision,
        "checks": checks,
        "model_input_sha256": hashlib.sha256(model_image).hexdigest(),
        "forwarded": False,
        "model_status": "blocked" if decision == "REVIEW" else "disabled",
    }
    if decision == "ALLOW" and model:
        try:
            result["model_response"] = call_model(model_image, model)
            result.update(forwarded=True, model_status="completed")
        except (HTTPClientError, OSError, ValueError, KeyError, TypeError):
            result["model_status"] = "error"
    audit.info(
        "medguard decision=%s model_status=%s checks=%s",
        decision,
        result["model_status"],
        checks,
    )
    return result


@app.post("/screen")
async def screen_dicom(request: APIRequest):
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/dicom":
        raise HTTPException(415, "Send the DICOM bytes as application/dicom.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_DICOM_BYTES:
            raise HTTPException(413, "DICOM exceeds 12 MiB.")
        data.extend(chunk)
    try:
        images = await run_in_threadpool(render_dicom, bytes(data))
    except (ValueError, AttributeError, TypeError, OSError, EOFError, RuntimeError) as error:
        audit.info("medguard invalid_dicom error_type=%s", type(error).__name__)
        raise HTTPException(422, "Unable to render supported CT DICOM.") from error
    return await run_in_threadpool(assess, images, os.getenv("MEDGUARD_MODEL"))
