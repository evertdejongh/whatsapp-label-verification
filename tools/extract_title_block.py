"""
Replaces each spec's catalog description with the text transcribed from
the solid-blue title block on the FIRST page of its own spec-sheet PDF
(S3 specs/{code}_specsheet.pdf) -- e.g. a block reading "USA" / "DAYKA &
HACKETT for SAM'S CLUB" / "6 x 1.36 kg (3 lbs) Punnets" / "Double sided
labels" becomes the description "USA | DAYKA & HACKETT for SAM'S CLUB |
6 x 1.36 kg (3 lbs) Punnets | Double sided labels".

Updates both tools/sync_spec_catalog.py's SPEC_ROWS (so a future full
catalog re-sync keeps this description) and the live whatsapp-spec-catalog
DynamoDB table directly (--no-live to skip that and only touch the local
script). pdf_url/pdf_s3_key on existing DynamoDB items are left alone --
only description is overwritten.

Usage:
  python tools/extract_title_block.py [--no-live] [SPEC_CODE ...]

  With no spec codes, processes every spec that has a
  specs/{code}_specsheet.pdf in S3.
"""
import argparse
import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

import boto3
import pymupdf

PROFILE = "evertj-dev"
REGION = "us-east-2"
BUCKET_NAME = "dole-pallet-specs-2026-677513501349-us-east-2-an"
TABLE_NAME = "whatsapp-spec-catalog"
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SYNC_SCRIPT_PATH = os.path.join(REPO_ROOT, "tools", "sync_spec_catalog.py")

GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_MODEL = "gemini-3.5-flash-lite"
RENDER_DPI = 200

PROMPT = (
    "This image is the first page of a produce pallet label "
    "specification document. Near the top of the page there is a solid "
    "blue rectangular title block containing several lines of white text "
    "identifying the destination market/country, the customer, the pack "
    "format, and the label type (e.g. \"USA\", \"DAYKA & HACKETT for "
    "SAM'S CLUB\", \"6 x 1.36 kg (3 lbs) Punnets\", \"Double sided "
    "labels\"). Transcribe each line of text inside that block exactly "
    "as printed, in reading order top to bottom. Ignore everything else "
    "on the page.\n"
    "Respond with ONLY a JSON array of strings, one per line, nothing "
    "else -- no commentary, no markdown fences."
)


def get_s3_client():
    session = boto3.Session(profile_name=PROFILE, region_name=REGION)
    return session.client('s3')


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


def render_first_page(pdf_bytes, dpi=RENDER_DPI):
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        page = doc[0]
        pix = page.get_pixmap(dpi=dpi)
        return pix.tobytes("png")
    finally:
        doc.close()


def extract_description(code, api_key, s3_client):
    obj = s3_client.get_object(Bucket=BUCKET_NAME, Key=f"specs/{code}_specsheet.pdf")
    pdf_bytes = obj['Body'].read()
    image_bytes = render_first_page(pdf_bytes)

    raw = call_gemini(image_bytes, PROMPT, api_key)
    lines = parse_json_response(raw)
    if not (isinstance(lines, list) and lines and all(isinstance(l, str) for l in lines)):
        raise RuntimeError(f"Unexpected response: {raw!r}")

    return " | ".join(line.strip() for line in lines if line.strip())


def find_cached_specs(s3_client):
    specs = []
    paginator = s3_client.get_paginator('list_objects_v2')
    for page in paginator.paginate(Bucket=BUCKET_NAME, Prefix="specs/"):
        for obj in page.get('Contents', []):
            fname = obj['Key'].rsplit('/', 1)[-1]
            if fname.endswith('_specsheet.pdf'):
                specs.append(fname[:-len('_specsheet.pdf')])
    return sorted(specs)


DESCRIPTION_LINE_RE = re.compile(r'("spec_code":\s*"(?P<code>[^"]+)"[^}]*?"description":\s*")(?P<desc>(?:[^"\\]|\\.)*)(")')


def patch_sync_script(new_descriptions):
    with open(SYNC_SCRIPT_PATH, 'r', encoding='utf-8') as f:
        content = f.read()

    def repl(m):
        code = m.group('code')
        if code not in new_descriptions:
            return m.group(0)
        new_desc_escaped = json.dumps(new_descriptions[code])[1:-1]
        return m.group(1) + new_desc_escaped + m.group(4)

    new_content = DESCRIPTION_LINE_RE.sub(repl, content)
    with open(SYNC_SCRIPT_PATH, 'w', encoding='utf-8') as f:
        f.write(new_content)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('specs', nargs='*', help='Spec codes to process (default: every spec with a specs/{code}_specsheet.pdf in S3)')
    parser.add_argument('--no-live', action='store_true', help="Don't update the live whatsapp-spec-catalog DynamoDB table, only the local sync script")
    args = parser.parse_args()

    try:
        api_key = get_gemini_api_key()
    except Exception as e:
        print(f"Failed to fetch Gemini API key from SSM: {e}", file=sys.stderr)
        sys.exit(1)

    s3_client = get_s3_client()
    specs = [c.upper() for c in args.specs] if args.specs else find_cached_specs(s3_client)

    new_descriptions = {}
    failed = []
    for code in specs:
        print(f"[{code}] rendering first page + transcribing title block...", file=sys.stderr)
        try:
            desc = extract_description(code, api_key, s3_client)
            print(f"[{code}] -> {desc}", file=sys.stderr)
            new_descriptions[code] = desc
        except Exception as e:
            print(f"[{code}] FAILED: {e}", file=sys.stderr)
            failed.append((code, str(e)))
        time.sleep(1)  # stay polite to Gemini's free-tier rate limits

    if new_descriptions:
        patch_sync_script(new_descriptions)

        if not args.no_live:
            session = boto3.Session(profile_name=PROFILE, region_name=REGION)
            table = session.resource('dynamodb').Table(TABLE_NAME)
            for code, desc in new_descriptions.items():
                table.update_item(
                    Key={'spec_code': code},
                    UpdateExpression='SET description = :d',
                    ExpressionAttributeValues={':d': desc},
                )

    print()
    print(f"Updated {len(new_descriptions)}/{len(specs)} description(s) "
          f"(local script{'' if args.no_live else ' + live DynamoDB table'}).")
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
