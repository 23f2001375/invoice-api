from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dateutil import parser
import re

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class InvoiceRequest(BaseModel):
    invoice_text: str


def parse_amount(text):
    if not text:
        return None

    m = re.search(r"[-+]?\d[\d,]*\.\d+|[-+]?\d[\d,]*", text)
    if not m:
        return None

    try:
        return float(m.group().replace(",", ""))
    except:
        return None


def parse_date(text):
    try:
        return parser.parse(text, dayfirst=True).date().isoformat()
    except:
        return None


@app.post("/extract")
def extract(req: InvoiceRequest):

    text = req.invoice_text

    result = {
        "invoice_no": None,
        "date": None,
        "vendor": None,
        "amount": None,
        "tax": None,
        "currency": None,
    }

    # ---------------------------------------------------
    # Invoice Number
    # ---------------------------------------------------

    invoice_patterns = [
        r"Invoice\s*(?:No|Number)?\s*[:#]?\s*([A-Za-z0-9\-\/]+)",
        r"Invoice\s*#\s*([A-Za-z0-9\-\/]+)",
        r"Bill\s*No\.?\s*[:#]?\s*([A-Za-z0-9\-\/]+)",
        r"Reference\s*No\.?\s*[:#]?\s*([A-Za-z0-9\-\/]+)",
    ]

    for pattern in invoice_patterns:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            result["invoice_no"] = m.group(1).strip()
            break

    # ---------------------------------------------------
    # Date
    # ---------------------------------------------------

    date_patterns = [
        r"Invoice\s*Date\s*:\s*(.+)",
        r"Billing\s*Date\s*:\s*(.+)",
        r"Date\s*:\s*(.+)",
    ]

    for pattern in date_patterns:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            result["date"] = parse_date(m.group(1).strip())
            if result["date"]:
                break

    # ---------------------------------------------------
    # Vendor
    # ---------------------------------------------------

    vendor_patterns = [
        r"Vendor\s*:\s*(.+)",
        r"Seller\s*:\s*(.+)",
        r"Supplier\s*:\s*(.+)",
        r"Company\s*:\s*(.+)",
        r"Merchant\s*:\s*(.+)",
        r"From\s*:\s*(.+)",
        r"Billed\s*By\s*:\s*(.+)",
        r"Issued\s*By\s*:\s*(.+)",
    ]

    for pattern in vendor_patterns:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            result["vendor"] = m.group(1).strip()
            break

    # Fallback vendor
    if result["vendor"] is None:
        lines = [line.strip() for line in text.splitlines() if line.strip()]

        for line in lines:

            if re.search(
                r"invoice|bill|receipt|statement",
                line,
                re.IGNORECASE,
            ):
                continue

            if re.search(
                r"invoice\s*(no|number|#)",
                line,
                re.IGNORECASE,
            ):
                continue

            if re.search(
                r"date",
                line,
                re.IGNORECASE,
            ):
                continue

            if len(line) < 3:
                continue

            result["vendor"] = line
            break

    # ---------------------------------------------------
    # Currency
    # ---------------------------------------------------

    if re.search(r"\bINR\b|Rs\.?|₹", text, re.IGNORECASE):
        result["currency"] = "INR"

    elif re.search(r"\bUSD\b|\$", text):
        result["currency"] = "USD"

    elif re.search(r"\bEUR\b|€", text):
        result["currency"] = "EUR"

    elif re.search(r"\bGBP\b|£", text):
        result["currency"] = "GBP"

    # ---------------------------------------------------
    # Amount (Subtotal BEFORE TAX)
    # ---------------------------------------------------

    subtotal_patterns = [
        r"Subtotal\s*[:.]?\s*([^\n]+)",
        r"Sub\s*Total\s*[:.]?\s*([^\n]+)",
        r"Amount\s*Before\s*Tax\s*[:.]?\s*([^\n]+)",
        r"Net\s*Amount\s*[:.]?\s*([^\n]+)",
        r"Taxable\s*Amount\s*[:.]?\s*([^\n]+)",
    ]

    for pattern in subtotal_patterns:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            result["amount"] = parse_amount(m.group(1))
            break

    # ---------------------------------------------------
    # Tax
    # ---------------------------------------------------

    tax_patterns = [
        r"GST.*?([0-9,]+\.\d{2})",
        r"VAT.*?([0-9,]+\.\d{2})",
        r"Sales\s*Tax.*?([0-9,]+\.\d{2})",
        r"Tax.*?([0-9,]+\.\d{2})",
    ]

    for pattern in tax_patterns:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            result["tax"] = parse_amount(m.group(1))
            break

    # CGST + SGST fallback
    if result["tax"] is None:
        cgst = re.search(r"CGST.*?([0-9,]+\.\d{2})", text, re.IGNORECASE)
        sgst = re.search(r"SGST.*?([0-9,]+\.\d{2})", text, re.IGNORECASE)

        if cgst or sgst:
            total_tax = 0.0

            if cgst:
                total_tax += parse_amount(cgst.group(1))

            if sgst:
                total_tax += parse_amount(sgst.group(1))

            result["tax"] = total_tax

    return result