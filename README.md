# Invoice & Receipt Data Extractor API

A FastAPI server that extracts structured data from invoice and receipt PDFs using AI-powered extraction via Claude API.

## Features

- ✅ Extract data from single or multiple PDF invoices/receipts
- ✅ AI-powered extraction using Claude Sonnet 4
- ✅ Structured JSON output with all invoice fields
- ✅ Automatic CSV generation for batch processing
- ✅ Support for Supabase Storage URLs
- ✅ Async processing for better performance
- ✅ Automatic cleanup of temporary files
- ✅ CORS enabled for web applications

## Extracted Fields

The API extracts the following information from each invoice/receipt:

- **Invoice Number**: Unique identifier for the invoice
- **Supplier Name**: Name of the vendor/supplier
- **Invoice Date**: Date of the invoice (YYYY-MM-DD format)
- **Line Items**: Array of items with:
  - Description
  - Quantity
  - Unit Price
  - Total Price
- **Subtotal**: Amount before tax
- **Tax**: Tax amount
- **Total**: Final total amount

## Installation

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Environment (Optional)

The API is designed to work in claude.ai's computer use environment where the Anthropic API key is handled automatically. For independent deployment:

```bash
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY
```

### 3. Run the Server

```bash
python main.py
```

Or using uvicorn directly:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

The API will be available at `http://localhost:8000`

## API Usage

### Extract Invoice Data

**Endpoint**: `POST /extract`

**Request Body**:
```json
{
  "pdf_urls": [
    "https://your-supabase-storage.com/invoice1.pdf",
    "https://your-supabase-storage.com/invoice2.pdf"
  ],
  "include_csv": true
}
```

**Response**:
```json
{
  "invoices": [
    {
      "invoice_number": "INV-2024-001",
      "supplier_name": "Acme Corporation",
      "invoice_date": "2024-01-15",
      "line_items": [
        {
          "description": "Widget A",
          "quantity": 10,
          "unit_price": 25.00,
          "total_price": 250.00
        },
        {
          "description": "Service Fee",
          "quantity": 1,
          "unit_price": 50.00,
          "total_price": 50.00
        }
      ],
      "subtotal": 300.00,
      "tax": 24.00,
      "total": 324.00,
      "source_url": "https://your-supabase-storage.com/invoice1.pdf",
      "extraction_status": "success",
      "error_message": null
    }
  ],
  "csv_download_url": "/download/invoices_abc123_20240131_143022.csv",
  "total_processed": 2,
  "successful": 2,
  "failed": 0
}
```

### Download CSV

**Endpoint**: `GET /download/{filename}`

Downloads the generated CSV file containing all extracted invoice data.

**Example**:
```bash
curl -O http://localhost:8000/download/invoices_abc123_20240131_143022.csv
```

### Health Check

**Endpoint**: `GET /health`

**Response**:
```json
{
  "status": "healthy",
  "timestamp": "2024-01-31T14:30:22.123456"
}
```

## CSV Output Format

When processing multiple invoices, the API generates a CSV with the following columns:

| Column | Description |
|--------|-------------|
| Invoice Number | Invoice identifier |
| Supplier Name | Vendor/supplier name |
| Invoice Date | Date of invoice |
| Item Description | Line item description |
| Quantity | Item quantity |
| Unit Price | Price per unit |
| Item Total | Total for this line item |
| Subtotal | Invoice subtotal |
| Tax | Tax amount |
| Total | Final total |
| Source URL | Original PDF URL |
| Status | Extraction status (success/failed) |

**Note**: Each line item creates a separate row in the CSV.

## Python Client Example

```python
import httpx
import asyncio

async def extract_invoices():
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "http://localhost:8000/extract",
            json={
                "pdf_urls": [
                    "https://your-storage.com/invoice1.pdf",
                    "https://your-storage.com/invoice2.pdf"
                ],
                "include_csv": True
            },
            timeout=120.0
        )
        
        result = response.json()
        
        # Print extracted data
        for invoice in result["invoices"]:
            print(f"Invoice: {invoice['invoice_number']}")
            print(f"Supplier: {invoice['supplier_name']}")
            print(f"Total: ${invoice['total']}")
            print(f"Status: {invoice['extraction_status']}")
            print("---")
        
        # Download CSV if available
        if result["csv_download_url"]:
            csv_response = await client.get(
                f"http://localhost:8000{result['csv_download_url']}"
            )
            with open("invoices.csv", "wb") as f:
                f.write(csv_response.content)
            print("CSV downloaded successfully")

# Run the extraction
asyncio.run(extract_invoices())
```

## JavaScript/TypeScript Client Example

```typescript
async function extractInvoices() {
  const response = await fetch('http://localhost:8000/extract', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      pdf_urls: [
        'https://your-storage.com/invoice1.pdf',
        'https://your-storage.com/invoice2.pdf'
      ],
      include_csv: true
    })
  });

  const result = await response.json();
  
  // Process invoices
  result.invoices.forEach(invoice => {
    console.log(`Invoice: ${invoice.invoice_number}`);
    console.log(`Supplier: ${invoice.supplier_name}`);
    console.log(`Total: $${invoice.total}`);
  });

  // Download CSV if available
  if (result.csv_download_url) {
    const csvUrl = `http://localhost:8000${result.csv_download_url}`;
    window.open(csvUrl, '_blank');
  }
}
```

## cURL Examples

### Extract from a single invoice

```bash
curl -X POST "http://localhost:8000/extract" \
  -H "Content-Type: application/json" \
  -d '{
    "pdf_urls": ["https://your-storage.com/invoice.pdf"],
    "include_csv": false
  }'
```

### Extract from multiple invoices with CSV

```bash
curl -X POST "http://localhost:8000/extract" \
  -H "Content-Type: application/json" \
  -d '{
    "pdf_urls": [
      "https://your-storage.com/invoice1.pdf",
      "https://your-storage.com/invoice2.pdf",
      "https://your-storage.com/invoice3.pdf"
    ],
    "include_csv": true
  }' | jq .
```

## API Documentation

Once the server is running, you can access:

- **Interactive API docs (Swagger UI)**: http://localhost:8000/docs
- **Alternative API docs (ReDoc)**: http://localhost:8000/redoc
- **OpenAPI schema**: http://localhost:8000/openapi.json

## Architecture

### Key Components

1. **PDF Processing**: Downloads PDFs from provided URLs
2. **AI Extraction**: Uses Claude API to intelligently extract invoice data
3. **Data Validation**: Validates extracted data using Pydantic models
4. **CSV Generation**: Creates downloadable CSV files for batch results
5. **File Cleanup**: Automatically removes old CSV files (1 hour retention)

### Error Handling

The API handles various error scenarios:

- Invalid PDF URLs
- Network failures during download
- PDF parsing errors
- API extraction failures
- Missing or malformed invoice data

Each invoice in the response includes an `extraction_status` field:
- `"success"`: Data extracted successfully
- `"failed"`: Extraction failed (see `error_message` field)

## Performance Considerations

- **Async Processing**: All PDF downloads and extractions are async
- **Concurrent Processing**: Multiple PDFs are processed concurrently
- **Timeout Settings**: 
  - PDF download: 30 seconds
  - AI extraction: 60 seconds
- **CSV Retention**: Files are kept for 1 hour then automatically deleted

## Limitations

- PDF size: Recommended max 10MB per file
- Batch size: Recommended max 20 files per request
- CSV files are temporary (1-hour retention)
- Requires network access to download PDFs from Supabase

## Deployment

### Docker Deployment

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Build and run:
```bash
docker build -t invoice-extractor .
docker run -p 8000:8000 invoice-extractor
```

### Production Considerations

For production deployment:

1. **Add authentication** (API keys, OAuth, etc.)
2. **Use environment variables** for configuration
3. **Set up proper logging** (structured logs)
4. **Add rate limiting** to prevent abuse
5. **Use persistent storage** for CSV files (S3, Cloud Storage)
6. **Monitor API usage** and costs
7. **Add request validation** and sanitization
8. **Configure HTTPS** with proper certificates
9. **Set up health checks** and monitoring

## CSV Feature - Advice

**Your Question**: Is generating a CSV useful for multiple files?

**Answer**: **Yes, it's very useful!** Here's why:

### Advantages:
1. **Batch Analysis**: Users can open all invoices in Excel/Google Sheets at once
2. **Easy Import**: Direct import into accounting software (QuickBooks, Xero, etc.)
3. **Data Processing**: Easier to filter, sort, and analyze multiple invoices
4. **Reporting**: Generate summaries, totals, and reports across all invoices
5. **Backup**: CSV provides a simple backup of extracted data

### When CSV is Most Valuable:
- Processing 5+ invoices at once
- Monthly/quarterly invoice reconciliation
- Bulk data entry into accounting systems
- Creating financial reports
- Sharing data with accountants/bookkeepers

### Implementation Notes:
The current implementation:
- ✅ Only generates CSV for multiple files (`len(invoices) > 1`)
- ✅ Optional (can be disabled via `include_csv: false`)
- ✅ Temporary files (auto-cleanup after 1 hour)
- ✅ Each line item gets its own row for detailed analysis

**Recommendation**: Keep the CSV feature as it adds significant value for batch processing with minimal overhead.

## License

MIT License - feel free to use and modify as needed.

## Support

For issues or questions:
1. Check the `/docs` endpoint for API documentation
2. Review error messages in the `error_message` field
3. Ensure PDF URLs are publicly accessible
4. Verify PDF files are valid and not corrupted

## Changelog

### v1.0.0
- Initial release
- AI-powered invoice extraction
- Batch processing support
- CSV export functionality
- Auto-cleanup of temporary files