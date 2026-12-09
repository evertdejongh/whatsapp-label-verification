"""
For every spec in the Spec Catalog (whatsapp-spec-catalog, keyed by
spec_code with a pdf_url field), download its spec-sheet PDF straight
from that source URL, crop the dark-blue-and-white allowed-values
summary table (Carton/Pack code, Carton brand code, Inventory code,
Berry size, Target region/country/market code, Agent code, etc.) from
the LAST page, and save it as specs/{code}_allowed.png -- both locally
(specheets/{code}_allowed.png) and in S3, overwriting whatever is there
now. The PDF itself is never cached anywhere -- the catalog's pdf_url
is the only copy, fetched fresh each run.

Several existing {code}_allowed.png files were hand-recreated rather than
cropped from the real document, which is exactly how 13A's/9C's past
expected_pattern transcription bugs happened (see
tools/check_allowed_vs_config.py). Cropping directly from the PDF keeps
the allowed-values reference image an exact copy of the source of truth
instead of a separately hand-typed/retyped one that can silently drift
from it.

The LAST page is rendered to a high-DPI image (via PyMuPDF), then Gemini
is asked to locate that table's bounding box (Gemini's standard
"box_2d": [ymin, xmin, ymax, xmax] format, normalized 0-1000) rather than
any illustrative example label graphic shown elsewhere on the page. The
box is cropped out of the full-resolution render (not a lower-res
preview), padded slightly, and saved as the new allowed.png.

Usage:
  python tools/crop_allowed_table.py [SPEC_CODE ...]

  With no spec codes, processes every spec in the catalog that has a
  pdf_url set. Pass one or more spec codes to limit it to those.
"""
import argparse
import base64
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request

import boto3
import pymupdf
from PIL import Image

PROFILE = "evertj-dev"
REGION = "us-east-2"
BUCKET_NAME = "dole-pallet-specs-2026-677513501349-us-east-2-an"
CATALOG_TABLE_NAME = "whatsapp-spec-catalog"
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPECHEETS_DIR = os.path.join(REPO_ROOT, "specheets")

GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_MODEL = "gemini-3.5-flash-lite"

RENDER_DPI = 300
# Fraction of the crop's own width/height added on each side, so the
# table's own border/rule lines aren't shaved off by a slightly tight box.
CROP_PADDING_FRACTION = 0.015

PROMPT = (
    "This image is the last page of a produce pallet label specification "
    "document. Near the bottom of the page there is a dark-blue-and-white "
    "two-column grid summarizing ALLOWED values -- rows like \"Carton/Pack "
    "code\", \"Carton brand code\", \"Inventory code\", \"Berry size\", "
    "\"Target Region code\", \"Target Country code\", \"Target Market "
    "code\", \"Agent code\" (not every spec shows every row). Locate ONLY "
    "that table -- ignore any illustrative/example label graphic shown "
    "elsewhere on the page, and ignore any other text or table.\n"
    "Respond with ONLY a JSON object of the form "
    "{\"box_2d\": [ymin, xmin, ymax, xmax]} where each value is an integer "
    "from 0 to 1000 locating that table's bounding box (inclusive of its "
    "outer border) as a fraction of the full image, nothing else -- no "
    "commentary, no markdown fences."
)


def get_s3_client():
    session = boto3.Session(profile_name=PROFILE, region_name=REGION)
    return session.client('s3')


def get_dynamodb_resource():
    session = boto3.Session(profile_name=PROFILE, region_name=REGION)
    return session.resource('dynamodb')


def download_pdf(url):
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def get_gemini_api_key():
    session = boto3.Session(profile_name=PROFILE, region_name=REGION)
    ssm = session.client('ssm')
    res = ssm.get_parameter(Name='/whatsapp/gemini_api_key', WithDecryption=True)
    return res['Parameter']['Value']


def call_gemini(image_bytes, prompt, api_key):
    b64_image = base64.b64encode(image_bytes).decode('utf-8')
    payload = {
        "contents": [
            {"parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": "image/png", "data": b64_image}}
            ]}
        ],
        "generationConfig": {"temperature": 0}
    }
    data = json.dumps(payload).encode('utf-8')
    url = GEMINI_API_URL.format(model=GEMINI_MODEL)
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}

    max_attempts = 3
    for attempt in range(max_attempts):
        req = urllib.request.Request(url, data=data, headers=headers, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=45) as response:
                result = json.loads(response.read().decode('utf-8'))
                return result['candidates'][0]['content']['parts'][0]['text']
        except urllib.error.HTTPError as e:
            body = e.read().decode('utf-8')
            if e.code >= 500 and attempt < max_attempts - 1:
                time.sleep(3)
                continue
            raise RuntimeError(f"Gemini error {e.code}: {body}")
    return None


def parse_json_response(text):
    cleaned = text.strip().strip('`')
    if cleaned.lower().startswith('json'):
        cleaned = cleaned[4:].strip()
    return json.loads(cleaned)


def render_last_page(pdf_bytes, dpi=RENDER_DPI):
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        page = doc[doc.page_count - 1]
        pix = page.get_pixmap(dpi=dpi)
        return pix.tobytes("png"), pix.width, pix.height
    finally:
        doc.close()


def locate_table_box(image_bytes, api_key):
    """Returns (left, top, right, bottom) as fractions of the image (0-1),
    or raises if Gemini's response can't be parsed/validated."""
    raw = call_gemini(image_bytes, PROMPT, api_key)
    data = parse_json_response(raw)
    box = data.get('box_2d') if isinstance(data, dict) else None
    if not (isinstance(box, list) and len(box) == 4):
        raise RuntimeError(f"Unexpected box_2d response: {raw!r}")

    ymin, xmin, ymax, xmax = (float(v) / 1000.0 for v in box)
    if not (0 <= xmin < xmax <= 1 and 0 <= ymin < ymax <= 1):
        raise RuntimeError(f"box_2d out of range or inverted: {box!r}")
    return xmin, ymin, xmax, ymax


def crop_table(image_bytes, width, height, box):
    left, top, right, bottom = box
    pad_x = (right - left) * CROP_PADDING_FRACTION
    pad_y = (bottom - top) * CROP_PADDING_FRACTION

    px_left = max(0, int((left - pad_x) * width))
    px_top = max(0, int((top - pad_y) * height))
    px_right = min(width, int((right + pad_x) * width))
    px_bottom = min(height, int((bottom + pad_y) * height))

    img = Image.open(io.BytesIO(image_bytes))
    cropped = img.crop((px_left, px_top, px_right, px_bottom))
    out = io.BytesIO()
    cropped.save(out, format="PNG")
    return out.getvalue()


def find_catalog_specs(dynamodb):
    table = dynamodb.Table(CATALOG_TABLE_NAME)
    items = []
    resp = table.scan()
    items.extend(resp.get('Items', []))
    while 'LastEvaluatedKey' in resp:
        resp = table.scan(ExclusiveStartKey=resp['LastEvaluatedKey'])
        items.extend(resp.get('Items', []))
    return sorted(item['spec_code'] for item in items if item.get('pdf_url'))


def get_pdf_url(dynamodb, code):
    table = dynamodb.Table(CATALOG_TABLE_NAME)
    item = table.get_item(Key={'spec_code': code}).get('Item')
    pdf_url = item.get('pdf_url') if item else None
    if not pdf_url:
        raise RuntimeError(f"No pdf_url set for spec '{code}' in {CATALOG_TABLE_NAME}")
    return pdf_url


def process_spec(code, api_key, s3_client, dynamodb):
    pdf_url = get_pdf_url(dynamodb, code)
    pdf_bytes = download_pdf(pdf_url)

    image_bytes, width, height = render_last_page(pdf_bytes)
    box = locate_table_box(image_bytes, api_key)
    cropped_bytes = crop_table(image_bytes, width, height, box)

    local_path = os.path.join(SPECHEETS_DIR, f"{code}_allowed.png")
    with open(local_path, 'wb') as f:
        f.write(cropped_bytes)

    s3_client.put_object(
        Bucket=BUCKET_NAME,
        Key=f"specs/{code}_allowed.png",
        Body=cropped_bytes,
        ContentType="image/png",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('specs', nargs='*', help='Spec codes to process (default: every spec catalog entry with a pdf_url set)')
    args = parser.parse_args()

    try:
        api_key = get_gemini_api_key()
    except Exception as e:
        print(f"Failed to fetch Gemini API key from SSM: {e}", file=sys.stderr)
        sys.exit(1)

    s3_client = get_s3_client()
    dynamodb = get_dynamodb_resource()
    specs = [c.upper() for c in args.specs] if args.specs else find_catalog_specs(dynamodb)

    ok, failed = [], []
    for code in specs:
        print(f"[{code}] downloading PDF + locating allowed-values table...", file=sys.stderr)
        try:
            process_spec(code, api_key, s3_client, dynamodb)
            print(f"[{code}] done.", file=sys.stderr)
            ok.append(code)
        except Exception as e:
            print(f"[{code}] FAILED: {e}", file=sys.stderr)
            failed.append((code, str(e)))
        time.sleep(1)  # stay polite to Gemini's free-tier rate limits

    print()
    print(f"Processed {len(ok)}/{len(specs)} spec(s).")
    if failed:
        print("Failed:")
        for code, err in failed:
            print(f"  {code}: {err}")
        sys.exit(1)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except AttributeError:
        pass
    main()
