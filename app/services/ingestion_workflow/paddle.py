import json
import logging
import os
import asyncio
import httpx
from app.core.config import settings

JOB_URL = "https://paddleocr.aistudio-app.com/api/v2/ocr/jobs"
TOKEN = settings.PADDLE_API_KEY
MODEL = "PaddleOCR-VL-1.6"
logger = logging.getLogger(__name__)

headers = {
    "Authorization": f"Bearer {TOKEN}",  # Capital 'B' is standard
}

optional_payload = {
    "useDocOrientationClassify": True,
    "useDocUnwarping": False,
    "useChartRecognition": True,
}

async def paddle_ocr(file_path: str) -> str:
    logger.info("PaddleOCR processing %s", file_path)

    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found at {file_path}")

    data = {
        "model": MODEL,
        "optionalPayload": json.dumps(optional_payload)
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        # 1. Submit Job
        with open(file_path, "rb") as f:
            files = {"file": f}
            job_response = await client.post(JOB_URL, headers=headers, data=data, files=files)

        if job_response.status_code != 200:
            logger.error("PaddleOCR job submission failed: %s", job_response.text)
            job_response.raise_for_status()

        job_id = job_response.json()["data"]["jobId"]
        logger.info("PaddleOCR job submitted: %s", job_id)

        # 2. Poll for Status
        jsonl_url = ""
        while True:
            job_result_response = await client.get(f"{JOB_URL}/{job_id}", headers=headers)
            job_result_response.raise_for_status()
            
            res_data = job_result_response.json()["data"]
            state = res_data.get("state")

            if state in ["pending", "running"]:
                progress = res_data.get("extractProgress", {})
                total = progress.get("totalPages", "N/A")
                extracted = progress.get("extractedPages", "N/A")
                logger.debug("PaddleOCR job %s: %s | pages %s/%s", job_id, state, extracted, total)
            elif state == "done":
                logger.info("PaddleOCR job %s completed", job_id)
                jsonl_url = res_data["resultUrl"]["jsonUrl"]
                break
            elif state == "failed":
                error_msg = res_data.get("errorMsg", "Unknown error")
                raise RuntimeError(f"PaddleOCR Job failed: {error_msg}")

            await asyncio.sleep(3)  # Async sleep so event loop stays free

        # 3. Fetch and Parse Result
        if jsonl_url:
            jsonl_response = await client.get(jsonl_url)
            jsonl_response.raise_for_status()
            
            markdown_pages = []
            lines = jsonl_response.text.strip().split("\n")

            for line_num, line in enumerate(lines, start=1):
                if not line.strip():
                    continue
                page_data = json.loads(line)
                
                # Combine markdown elements for this page
                page_text = ""
                for res in page_data["result"].get("layoutParsingResults", []):
                    page_text += res["markdown"]["text"] + "\n"

                markdown_pages.append(page_text)

            return "\n\n".join(markdown_pages)

    return ""