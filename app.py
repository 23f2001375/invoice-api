from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dateutil import parser
import re

app = FastAPI()

# Enable CORS for Cloudflare Worker
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class InvoiceRequest(BaseModel):
    invoice_text: str


def parse_amount(value):
    if value is None:
        return None

    value = value.replace(",", "")
    value = re.sub(r"(Rs\.?|INR|USD|EUR|₹|\$|€)", "", value, flags=re.IGNORECASE)
    value = value.strip()

    try:
        return float(value)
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
        "currency": None
    }

    # -----------------------------
    # Invoice Number
    # -----------------------------
    patterns = [
        r"Invoice\s*No[:#]?\s*([A-Za-z0-9\-\/]+)",
        r"Invoice\s*#[: ]?\s*([A-Za-z0-9\-\/]+)",
        r"Invoice\s*Number[: ]?\s*([A-Za-z0-9\-\/]+)"
    ]

    for p in patterns:
        m = re.search(p, text, re.I)
        if m:
            result["invoice_no"] = m.group(1).strip()
            break

    # -----------------------------
    # Date
    # -----------------------------
    m = re.search(r"Date[: ]*(.+)", text, re.I)
    if m:
        result["date"] = parse_date(m.group(1).strip())

    # -----------------------------
    # Vendor / Seller
    # -----------------------------
    vendor_patterns = [
        r"Vendor[: ]*(.+)",
        r"Seller[: ]*(.+)",
        r"Supplier[: ]*(.+)"
    ]

    for p in vendor_patterns:
        m = re.search(p, text, re.I)
        if m:
            result["vendor"] = m.group(1).strip()
            break

    # -----------------------------
    # Currency
    # -----------------------------
    if re.search(r"\bINR\b|Rs\.?|₹", text, re.I):
        result["currency"] = "INR"
    elif re.search(r"\bUSD\b|\$", text):
        result["currency"] = "USD"
    elif re.search(r"\bEUR\b|€", text):
        result["currency"] = "EUR"

    # -----------------------------
    # Amount (Subtotal)
    # -----------------------------
    subtotal_patterns = [
        r"Subtotal[:.\s]*([^\n]+)",
        r"Sub Total[:.\s]*([^\n]+)"
    ]

    for p in subtotal_patterns:
        m = re.search(p, text, re.I)
        if m:
            result["amount"] = parse_amount(m.group(1))
            break

    # -----------------------------
    # Tax
    # -----------------------------
    tax_patterns = [
        r"GST.*?([0-9,]+\.\d{2})",
        r"VAT.*?([0-9,]+\.\d{2})",
        r"Tax.*?([0-9,]+\.\d{2})"
    ]

    for p in tax_patterns:
        m = re.search(p, text, re.I)
        if m:
            result["tax"] = parse_amount(m.group(1))
            break

    return result