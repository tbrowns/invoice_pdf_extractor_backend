import asyncio
import httpx
import subprocess
import tempfile
import shutil
import os
import sys
from pathlib import Path
from typing import List, Optional
import pdfplumber

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser

from dotenv import load_dotenv

load_dotenv() 


class OCRPdfService:
    """
    Service to download a scanned PDF, run OCR, and extract text.
    """

    def __init__(
        self,
        timeout: float = 30.0,
        language: str = "eng",
        optimize_level: int = 1,
    ):
        self.timeout = timeout
        self.language = language
        self.optimize_level = optimize_level

    async def download_pdf(self, url: str) -> bytes:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(url)
            response.raise_for_status()
            return response.content

    def _run_ocr(self, input_pdf: Path, output_pdf: Path) -> None:
        """
        Blocking OCR call (run in thread).
        """
        subprocess.run(
            [
                sys.executable,
                "-m",
                "ocrmypdf",
                "--force-ocr",
                "--language", self.language,
                "--optimize", str(self.optimize_level),
                str(input_pdf),
                str(output_pdf),
            ],
            check=True,
        )

    def extract_text(self, pdf_path: Path) -> str:
        text = ""
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                text += (page.extract_text() or "") + "\n"
        return text

    async def extract_text_from_url(self, url: str) -> str:
        pdf_bytes = await self.download_pdf(url)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)

            input_pdf = tmpdir / "input.pdf"
            ocr_pdf = tmpdir / "ocr.pdf"

            input_pdf.write_bytes(pdf_bytes)

            # Run OCR safely in a worker thread
            await asyncio.to_thread(self._run_ocr, input_pdf, ocr_pdf)

            return self.extract_text(ocr_pdf)



async def main() -> None:
    url = "https://hgyufnktiikdgwkflwdr.supabase.co/storage/v1/object/public/pdf-documents/pdfs/1769962207143-invoice.pdf"


    ocr = OCRPdfService()
    text = await ocr.extract_text_from_url(url)

    print("Extracted text preview:")
    print(text[:600])

    groq_api =  os.getenv("GROQ_API_KEY")
    llm = ChatGroq(
        api_key=groq_api,
        model_name="llama-3.3-70b-versatile",
        temperature=0.7
    )

    prompt = ChatPromptTemplate.from_messages([
            ("system", """You are an expert at extracting structured data from invoices and receipts.
            
Extract the following information from this invoice or receipt and return it as a JSON object with this exact structure, ignore duplicate text that may appear due to multiple pages:
{{
  "invoice_number": "string or null",
  "supplier_name": "string or null",
  "invoice_date": "string in YYYY-MM-DD format or null",
  "line_items": [
    {{
      "description": "string",
      "quantity": number or null,
      "unit_price": number or null,
      "total_price": number or null
    }}
  ],
  "subtotal": number or null,
  "tax": number or null,
  "total": number or null
}}

Instructions:
- Extract all visible line items with their details
- Use null for any fields that are not present or unclear
- For dates, try to convert to YYYY-MM-DD format if possible
- For prices, extract as numbers without currency symbols
- Return ONLY valid JSON, no other text or explanation"""),
            ("user", "{invoice_text}")
        ])
        
        # Define the parser for JSON output
    parser = JsonOutputParser(pydantic_object={
            "type": "object",
            "properties": {
                "invoice_number": {"type": ["string", "null"]},
                "supplier_name": {"type": ["string", "null"]},
                "invoice_date": {"type": ["string", "null"]},
                "line_items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "description": {"type": "string"},
                            "quantity": {"type": ["number", "null"]},
                            "unit_price": {"type": ["number", "null"]},
                            "total_price": {"type": ["number", "null"]}
                        }
                    }
                },
                "subtotal": {"type": ["number", "null"]},
                "tax": {"type": ["number", "null"]},
                "total": {"type": ["number", "null"]}
            }
        })
        
        # Create the chain
    chain = prompt | llm | parser
        
    # Invoke the chain with the PDF text (limit to first 8000 chars to avoid token limits)
    result = chain.invoke({"invoice_text": text[:8000]})

    print("Extracted Invoice Data:")
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
