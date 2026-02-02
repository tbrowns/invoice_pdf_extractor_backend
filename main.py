"""
Invoice & Receipt Data Extractor API

A FastAPI server that extracts structured data from invoice and receipt PDFs
stored in Supabase storage using AI-powered extraction with Groq and LangChain.
"""

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import httpx
import base64
import csv
import io
import os
import uuid
from datetime import datetime
import asyncio
import json

# LangChain imports
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser
import pdfplumber
from extractor import OCRPdfService

from dotenv import load_dotenv


app = FastAPI(
    title="Invoice & Receipt Extractor",
    description="Extract structured data from invoice and receipt PDFs",
    version="1.0.0"
)

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Storage directory for generated CSV files
CSV_STORAGE_DIR = "/tmp/csv_exports"
os.makedirs(CSV_STORAGE_DIR, exist_ok=True)

load_dotenv() 
groq_api =  os.getenv("GROQ_API_KEY")

# Initialize Groq LLM
llm = ChatGroq(
    api_key=groq_api,
    model_name="llama-3.3-70b-versatile",
    temperature=0.7
)

# Reusable PDF extractor instance
extractor = OCRPdfService()


# Models
class LineItem(BaseModel):
    """Represents a single line item in an invoice"""
    description: str
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    total_price: Optional[float] = None


class InvoiceData(BaseModel):
    """Structured invoice/receipt data"""
    invoice_number: Optional[str] = None
    supplier_name: Optional[str] = None
    invoice_date: Optional[str] = None
    line_items: List[LineItem] = []
    subtotal: Optional[float] = None
    tax: Optional[float] = None
    total: Optional[float] = None
    source_url: Optional[str] = None
    extraction_status: str = "success"
    error_message: Optional[str] = None


class ExtractionRequest(BaseModel):
    """Request model for invoice extraction"""
    pdf_urls: List[str] = Field(..., description="List of PDF URLs from Supabase storage")
    include_csv: bool = Field(default=True, description="Generate CSV file for multiple invoices")


class ExtractionResponse(BaseModel):
    """Response model for invoice extraction"""
    invoices: List[InvoiceData]
    csv_download_url: Optional[str] = None
    total_processed: int
    successful: int
    failed: int


async def extract_invoice_data_with_ai( source_url: str) -> InvoiceData:
    """
    Extract invoice data using Groq AI with LangChain
    
    This function extracts text from the PDF and sends it to Groq's API
    for intelligent extraction of invoice fields.
    """
    try:
        # Extract text from PDF
        pdf_text = await extractor.extract_text_from_url(source_url)
        print(f"Extracted text: {pdf_text} ")
        
        # If PDF text is too short or couldn't be extracted, raise an error
        if not pdf_text or len(pdf_text.strip()) < 10:
            return InvoiceData(
                source_url=source_url,
                extraction_status="failed",
                error_message="Could not extract text from PDF"
            )
        
        # Create the extraction chain with LangChain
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
        result = chain.invoke({"invoice_text": pdf_text[:8000]})
        
        # Convert to InvoiceData model
        invoice_data = InvoiceData(
            invoice_number=result.get("invoice_number"),
            supplier_name=result.get("supplier_name"),
            invoice_date=result.get("invoice_date"),
            line_items=[LineItem(**item) for item in result.get("line_items", [])],
            subtotal=result.get("subtotal"),
            tax=result.get("tax"),
            total=result.get("total"),
            source_url=source_url,
            extraction_status="success"
        )
        
        return invoice_data
        
    except Exception as e:
        return InvoiceData(
            source_url=source_url,
            extraction_status="failed",
            error_message=str(e)
        )


def generate_csv_from_invoices(invoices: List[InvoiceData]) -> str:
    """
    Generate a CSV file from extracted invoice data
    
    Returns the filepath of the generated CSV
    """
    # Generate unique filename
    filename = f"invoices_{uuid.uuid4().hex[:8]}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    filepath = os.path.join(CSV_STORAGE_DIR, filename)
    
    # Prepare CSV data
    with open(filepath, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile)
        
        # Write header
        writer.writerow([
            'Invoice Number',
            'Supplier Name',
            'Invoice Date',
            'Item Description',
            'Quantity',
            'Unit Price',
            'Item Total',
            'Subtotal',
            'Tax',
            'Total',
        ])
        
        # Write data
        for invoice in invoices:
            if invoice.line_items:
                # Write one row per line item
                for item in invoice.line_items:
                    writer.writerow([
                        invoice.invoice_number or '',
                        invoice.supplier_name or '',
                        invoice.invoice_date or '',
                        item.description or '',
                        item.quantity if item.quantity is not None else '',
                        item.unit_price if item.unit_price is not None else '',
                        item.total_price if item.total_price is not None else '',
                        invoice.subtotal if invoice.subtotal is not None else '',
                        invoice.tax if invoice.tax is not None else '',
                        invoice.total if invoice.total is not None else ''
                    ])
            else:
                # Write one row for invoice without line items
                writer.writerow([
                    invoice.invoice_number or '',
                    invoice.supplier_name or '',
                    invoice.invoice_date or '',
                    '',
                    '',
                    '',
                    '',
                    invoice.subtotal if invoice.subtotal is not None else '',
                    invoice.tax if invoice.tax is not None else '',
                    invoice.total if invoice.total is not None else ''
                ])
    
    return filepath


async def cleanup_old_csv_files():
    """Background task to cleanup old CSV files (older than 1 hour)"""
    import time
    current_time = time.time()
    for filename in os.listdir(CSV_STORAGE_DIR):
        filepath = os.path.join(CSV_STORAGE_DIR, filename)
        if os.path.isfile(filepath):
            file_age = current_time - os.path.getmtime(filepath)
            # Delete files older than 1 hour (3600 seconds)
            if file_age > 3600:
                try:
                    os.remove(filepath)
                except Exception:
                    pass


# API Endpoints
@app.post("/extract", response_model=ExtractionResponse)
async def extract_invoices(
    request: ExtractionRequest,
    background_tasks: BackgroundTasks
):
    """
    Extract data from one or more invoice/receipt PDFs
    
    - **pdf_urls**: List of URLs to PDF files (from Supabase storage)
    - **include_csv**: Whether to generate a CSV file (default: true for multiple files)
    
    Returns extracted invoice data and optionally a CSV download URL
    """
    print(f"Processing request: {request}")
    
    invoices = []
    successful = 0
    failed = 0
    
    # Process each PDF
    for url in request.pdf_urls:
        try:
            
            # Extract data using AI
            invoice_data = await extract_invoice_data_with_ai(url)
            
            if invoice_data.extraction_status == "success":
                successful += 1
            else:
                failed += 1
            
            invoices.append(invoice_data)
            
        except Exception as e:
            failed += 1
            invoices.append(InvoiceData(
                source_url=str(url),
                extraction_status="failed",
                error_message=f"Failed to process PDF: {str(e)}"
            ))
    
    print(f"Extraction complete: {successful} successful, {failed} failed")
    # Generate CSV if requested and there are multiple invoices
    csv_url = None
    if request.include_csv and len(invoices) > 1:
        try:
            csv_filepath = generate_csv_from_invoices(invoices)
            csv_filename = os.path.basename(csv_filepath)
            # Create download URL (this assumes the API is accessible at a base URL)
            csv_url = f"/download/{csv_filename}"
            
        except Exception as e:
            print(f"Failed to generate CSV: {e}")
    
    # Schedule cleanup of old CSV files
    background_tasks.add_task(cleanup_old_csv_files)
    
    return ExtractionResponse(
        invoices=invoices,
        csv_download_url=csv_url,
        total_processed=len(invoices),
        successful=successful,
        failed=failed
    )


@app.get("/download/{filename}")
async def download_csv(filename: str):
    """
    Download a generated CSV file
    
    - **filename**: The filename of the CSV to download
    """
    filepath = os.path.join(CSV_STORAGE_DIR, filename)
    
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="CSV file not found")
    
    # Security check: ensure filename doesn't contain path traversal
    if ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    
    return FileResponse(
        filepath,
        media_type="text/csv",
        filename=filename,
        headers={
            "Content-Disposition": f"attachment; filename={filename}"
        }
    )


@app.get("/")
async def root():
    """API information endpoint"""
    return {
        "name": "Invoice & Receipt Data Extractor API",
        "version": "1.0.0",
        "endpoints": {
            "extract": "POST /extract - Extract data from invoice PDFs",
            "download": "GET /download/{filename} - Download generated CSV files",
            "health": "GET /health - Health check"
        }
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat()
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, port=8000)