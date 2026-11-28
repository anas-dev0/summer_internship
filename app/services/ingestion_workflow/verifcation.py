import os
import time
import mimetypes
from google import genai
from pydantic import BaseModel, Field
from app.core.config import settings as _settings
from app.services.llm import make_gemini
from app.core.config import settings
import shutil
import tempfile
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

# 1. Initialize Clients
API_KEY = settings.GEMENI_API_KEY

genai_client = genai.Client(api_key=API_KEY)

llm = make_gemini(_settings.VERIFICATION_MODEL, temperature=0.0)

# 2. Updated Schema with default=None
class VerificationResult(BaseModel):
    is_correct: bool = Field(description="True if the markdown is completely accurate and valid for the document.")
    correct_markdown: str | None = Field(
        default=None,  # Ensures Pydantic sets this to None when Gemini omits it
        description="The full corrected markdown ONLY if is_correct is False. Set to null/None if is_correct is True."
    )

structured_verifier = llm.with_structured_output(VerificationResult)

SUPPORTED_MIME_TYPES = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".doc": "application/msword",
}

def verify_markdown(
    file_path: str, markdown: str, config: Optional[dict[str, Any]] = None
) -> VerificationResult:
    _, ext = os.path.splitext(file_path.lower())
    mime_type = SUPPORTED_MIME_TYPES.get(ext) or mimetypes.guess_type(file_path)[0]

    if not mime_type:
        raise ValueError(f"Unsupported file format: {ext}")

    # Create an ASCII-only temporary filename for Gemini.
    # Example:
    # "Droit du numérique Partie I.pdf"
    #        ↓
    # "document.pdf"
    temp_dir = tempfile.mkdtemp()
    safe_filename = f"document{ext}"
    safe_file_path = os.path.join(temp_dir, safe_filename)

    try:
        shutil.copy2(file_path, safe_file_path)

        logger.info("Uploading %s (%s) to Gemini Files API", safe_filename, mime_type)

        uploaded_file = genai_client.files.upload(file=safe_file_path)

        while uploaded_file.state.name == "PROCESSING":
            time.sleep(1)
            uploaded_file = genai_client.files.get(name=uploaded_file.name)

        if uploaded_file.state.name == "FAILED":
            raise RuntimeError(
                f"File upload failed: {uploaded_file.error}"
            )

        try:
            prompt = f"""
            You are an automated document verification agent in an ingestion pipeline.
            Compare the attached document against its candidate Markdown representation.

            Candidate Markdown:
            ---
            {markdown}
            ---

            Instructions:
            1. Compare key text, numbers, tables, and structures between the visual document and candidate Markdown.
            2. If the candidate Markdown accurately reflects the document:
               - Set `is_correct` to True
               - Set `correct_markdown` to null / None.
            3. If there are OCR mistakes, missing sections, or wrong data:
               - Set `is_correct` to False
               - Provide the entire fixed and corrected Markdown inside `correct_markdown`.
            """

            message = [
                {"type": "text", "text": prompt},
                {
                    "type": "file",
                    "file_id": uploaded_file.uri,
                    "mime_type": mime_type,
                },
            ]

            result = structured_verifier.invoke(
                [{"role": "user", "content": message}], config=config
            )

            return result

        finally:
            genai_client.files.delete(name=uploaded_file.name)
            logger.info("Cleaned up file from Gemini Files API")

    finally:
        # Remove the temporary ASCII-named file and directory
        shutil.rmtree(temp_dir, ignore_errors=True)