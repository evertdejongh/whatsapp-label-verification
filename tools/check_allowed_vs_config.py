"""
Sanity check: for every spec's local {code}_config.json, verify each
field_checks entry's expected_pattern actually matches the value(s) shown
for that field on the LAST PAGE of that spec's own catalog spec-sheet PDF
(downloaded live from the Spec Catalog's own pdf_url -- nothing is cached
in S3) -- and, with --fix, rewrite expected_pattern to match the PDF
instead of just reporting the mismatch.

This exists because the engine never cross-checks a hard-coded
expected_pattern against the document it's supposedly derived from -- a
transcription slip (like 13A's InventoryCode being "^RD$" when the actual
allowed value is "PN") sits undetected until a correctly-labeled real
pallet gets wrongly rejected. Run this (ideally with --fix) before uploading
any edited spec config to S3, so the spec-sheet PDF stays the actual source
of truth instead of a separately hand-typed regex (or a hand-recreated
summary image) that can silently drift from it.

The PDF's last page is rendered to an image (via PyMuPDF) and read with the
same vision-LLM approach used elsewhere in this project, rather than parsed
as PDF text -- the embedded text layer's extraction order doesn't follow the
table's visual row/column layout, so positionally matching label->value
pairs from raw text would need bespoke per-layout logic. The prompt
explicitly tells the model to use ONLY the dark-blue-and-white allowed-values
summary table and to ignore any illustrative example label graphic shown
elsewhere on the same page, which can show different sample values (e.g.
13A's page 4 shows an example label with Inv Code "RD" purely as a mockup,
while the actual allowed-values table on the same page says "PN" -- almost
certainly how the original config bug happened, if someone read the mockup
instead of the summary table when the config was first written).

A field is only checked if it's actually shown as a value in that summary
table for that spec -- fields the table doesn't list for a given spec (e.g.
punnet specs have no Inventory code at all) are silently skipped, not
treated as a mismatch. When the table lists several permitted values for one
field as a single "/"-separated string (e.g. "Regular / L / XL"), each
listed value is treated as its own allowed candidate.

Usage:
  python tools/check_allowed_vs_config.py [--fix] [SPEC_CODE ...]

  With no spec codes, checks/fixes every base spec that has both a
  {code}_config.json locally and a pdf_url set in the Spec Catalog. Pass
  one or more spec codes to limit it to those. --fix rewrites
  expected_pattern in the local config file for any field that doesn't
  match the PDF -- review the diff and upload to S3 yourself afterwards,
  same as any other config edit.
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
CATALOG_TABLE_NAME = "whatsapp-spec-catalog"
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGES_DIR = os.path.join(REPO_ROOT, "images")

GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_MODEL = "gemini-3.5-flash-lite"

# Matches a base spec's config file only -- deliberately excludes variant
# configs like "13A_config_punnet.json", since those have no corresponding
# catalog spec-sheet PDF of their own.
SPEC_CONFIG_RE = re.compile(r'^([A-Za-z0-9]+)_config\.json$')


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


def find_base_specs():
    specs = []
    for fname in sorted(os.listdir(IMAGES_DIR)):
        m = SPEC_CONFIG_RE.match(fname)
        if m:
            specs.append(m.group(1))
    return specs


def build_pattern(candidates):
    """Builds an exact-match regex covering every allowed candidate value,
    single literal for one candidate, alternation for several."""
    escaped = [re.escape(c) for c in candidates]
    if len(escaped) == 1:
        return f"^{escaped[0]}$"
    return f"^({'|'.join(escaped)})$"


EXPECTED_PATTERN_VALUE_RE = re.compile(r'"expected_pattern":\s*"((?:[^"\\]|\\.)*)"')


def patch_expected_pattern(raw_text, field_name, new_pattern):
    """Rewrites just one field_checks entry's expected_pattern value in the
    raw file text, leaving every other byte (formatting, key order,
    unrelated compact-vs-expanded arrays) untouched -- re-serializing the
    whole document via json.dump reformats unrelated parts of the file
    (e.g. collapses/expands single-line arrays), which would bury the one
    real change in unreviewable diff noise.
    """
    field_anchor = f'"field": "{field_name}"'
    count = raw_text.count(field_anchor)
    if count == 0:
        raise RuntimeError(f'Could not locate "field": "{field_name}" in config text')
    if count > 1:
        raise RuntimeError(f'"field": "{field_name}" is ambiguous ({count} occurrences) -- refusing to auto-patch')

    anchor_idx = raw_text.index(field_anchor)
    pattern_key_idx = raw_text.index('"expected_pattern"', anchor_idx)

    m = EXPECTED_PATTERN_VALUE_RE.match(raw_text, pattern_key_idx)
    if not m:
        raise RuntimeError(f"Could not parse expected_pattern value near field {field_name}")

    new_escaped = json.dumps(new_pattern)[1:-1]  # JSON-escape, strip the surrounding quotes
    replacement = f'"expected_pattern": "{new_escaped}"'
    return raw_text[:pattern_key_idx] + replacement + raw_text[m.end():]


def render_last_page(pdf_bytes, dpi=200):
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        page = doc[doc.page_count - 1]
        pix = page.get_pixmap(dpi=dpi)
        return pix.tobytes("png")
    finally:
        doc.close()


def fetch_allowed_values(code, field_checks, api_key, dynamodb):
    """Returns a dict mapping each field_checks field name to the list of
    allowed candidate value(s) read off the last page of that spec's
    catalog spec-sheet PDF, or None if that spec has no pdf_url in the
    catalog at all."""
    table = dynamodb.Table(CATALOG_TABLE_NAME)
    item = table.get_item(Key={'spec_code': code}).get('Item')
    pdf_url = item.get('pdf_url') if item else None
    if not pdf_url:
        return None
    pdf_bytes = download_pdf(pdf_url)

    image_bytes = render_last_page(pdf_bytes)

    field_list = "\n".join(
        f'- "{fc["field"]}" (printed on the image under a heading meaning "{fc["name"]}")'
        for fc in field_checks
    )
    prompt = (
        "This image is the last page of a produce pallet label specification "
        "document. Near the bottom of the page there is a dark-blue-and-white "
        "summary table listing ALLOWED values (rows like \"Carton/Pack code\", "
        "\"Inventory code\", \"Carton trade mark code\", \"Berry size\", "
        "\"Target Region code\", \"Target Country code\", \"Target Market code\", "
        "\"Agent code\"). Use ONLY that summary table as your source -- ignore "
        "any example/illustrative label graphic shown elsewhere on the page, "
        "which may show different sample values that are NOT the authoritative "
        "allowed values.\n"
        "For each of the following fields, find its value in that summary "
        "table. If a field is not present in that table, map it to null -- "
        "do not guess or infer a value.\n"
        "A field can list more than one allowed value -- as a single "
        "\"/\"-separated line (e.g. \"L / XL\"), or as several lines/rows "
        "each giving one code with its own parenthetical description (e.g. "
        "\"CP (generic punnet label)\" on one line, \"P5 (Dole punnet "
        "label)\" on the next). In either case, respond with a JSON array "
        "of just the bare codes (e.g. [\"CP\", \"P5\", \"P8\"]), stripping "
        "any parenthetical description text -- never include the "
        "description in the code string itself. If a field has exactly "
        "one allowed value, respond with that single value as a plain "
        "string, not a one-element array.\n"
        f"{field_list}\n"
        "Respond with ONLY a JSON object mapping each field name (exactly "
        "as given above) to its value (a string or array as described "
        "above) or null, nothing else -- no commentary, no markdown fences."
    )

    values = None
    last_error = None
    for attempt in range(2):
        raw = call_gemini(image_bytes, prompt, api_key)
        try:
            values = parse_json_response(raw)
            break
        except json.JSONDecodeError as e:
            last_error = e
            continue
    if values is None:
        raise RuntimeError(f"Gemini returned unparseable JSON twice: {last_error}")

    result = {}
    for fc in field_checks:
        value = values.get(fc['field'])
        if value is None or (isinstance(value, str) and not value.strip()):
            result[fc['field']] = None
            continue
        if isinstance(value, list):
            result[fc['field']] = [str(v).strip() for v in value if str(v).strip()]
        else:
            # Fallback for a model response that still uses a single
            # "/"-separated string for a multi-value field (e.g. "L/XL")
            # instead of the requested JSON array.
            result[fc['field']] = [v.strip() for v in str(value).split('/') if v.strip()]
    return result


def check_spec(code, api_key, dynamodb, fix=False):
    """Returns (mismatches, status, fixed_fields) where status is one of
    'no_pdf', 'no_checks', or 'ok'. fixed_fields is only populated when
    fix=True and is a list of (field, name, old_pattern, new_pattern)."""
    config_path = os.path.join(IMAGES_DIR, f"{code}_config.json")

    with open(config_path, 'r', encoding='utf-8') as f:
        raw_text = f.read()
    config = json.loads(raw_text)

    field_checks = config.get('field_checks', [])
    if not field_checks:
        return [], 'no_checks', []

    allowed_values = fetch_allowed_values(code, field_checks, api_key, dynamodb)
    if allowed_values is None:
        return [], 'no_pdf', []

    mismatches = []
    fixed_fields = []

    for fc in field_checks:
        field = fc['field']
        pattern = fc.get('expected_pattern')
        if not pattern:
            continue
        candidates = allowed_values.get(field)
        if not candidates:
            continue  # not shown in this spec's spec-sheet PDF -- skip

        # re.search with IGNORECASE, not re.fullmatch -- must mirror
        # evaluate_zone's actual matching call in whatsapp_webhook/
        # lambda_function.py exactly, since some expected_patterns are
        # deliberately unanchored at the end (e.g. a GTIN prefix check like
        # "^4311" with no trailing "$", matched against a full GTIN that has
        # more digits after the prefix) -- fullmatch would reject those
        # correctly-configured fields as false mismatches.
        bad_candidates = [v for v in candidates if not re.search(pattern, v, re.IGNORECASE)]
        if not bad_candidates:
            continue

        if fix:
            new_pattern = build_pattern(candidates)
            if new_pattern != pattern:
                raw_text = patch_expected_pattern(raw_text, field, new_pattern)
                fixed_fields.append((field, fc['name'], pattern, new_pattern))
        else:
            shown_value = candidates[0] if len(candidates) == 1 else f"{'/'.join(candidates)!r} (failing part(s): {', '.join(bad_candidates)})"
            mismatches.append((field, fc['name'], shown_value, pattern))

    if fixed_fields:
        with open(config_path, 'w', encoding='utf-8') as f:
            f.write(raw_text)

    return mismatches, 'ok', fixed_fields


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('specs', nargs='*', help='Spec codes to check (default: all base specs with a config + catalog spec-sheet PDF)')
    parser.add_argument('--fix', action='store_true', help='Rewrite expected_pattern in the local config to match the spec-sheet PDF instead of just reporting mismatches')
    args = parser.parse_args()

    specs = [c.upper() for c in args.specs] if args.specs else find_base_specs()

    try:
        api_key = get_gemini_api_key()
    except Exception as e:
        print(f"Failed to fetch Gemini API key from SSM: {e}", file=sys.stderr)
        sys.exit(1)

    dynamodb = get_dynamodb_resource()

    all_mismatches = []
    all_fixed = []
    no_pdf, no_checks, errored = [], [], []

    for code in specs:
        print(f"Checking {code}...", file=sys.stderr)
        try:
            mismatches, status, fixed_fields = check_spec(code, api_key, dynamodb, fix=args.fix)
        except FileNotFoundError:
            print(f"  No config found for {code}, skipping.", file=sys.stderr)
            continue
        except Exception as e:
            print(f"  ERROR checking {code}: {e}", file=sys.stderr)
            errored.append(code)
            continue

        if status == 'no_pdf':
            no_pdf.append(code)
        elif status == 'no_checks':
            no_checks.append(code)
        else:
            for field, name, value, pattern in mismatches:
                all_mismatches.append((code, field, name, value, pattern))
            for field, name, old_pattern, new_pattern in fixed_fields:
                all_fixed.append((code, field, name, old_pattern, new_pattern))

        time.sleep(1)  # stay polite to Gemini's free-tier rate limits

    print(f"\n{'=' * 60}")
    print(f"Checked {len(specs)} spec(s).")
    if no_pdf:
        print(f"Skipped (no pdf_url set in Spec Catalog): {', '.join(no_pdf)}")
    if no_checks:
        print(f"Skipped (no field_checks configured): {', '.join(no_checks)}")
    if errored:
        print(f"Errored out: {', '.join(errored)}")

    if args.fix:
        if all_fixed:
            print(f"\n{len(all_fixed)} FIELD(S) FIXED (local config files updated -- review the diff, then upload to S3 yourself):\n")
            for code, field, name, old_pattern, new_pattern in all_fixed:
                print(f"  [{code}] {name} (field: {field})")
                print(f"      old expected_pattern: {old_pattern!r}")
                print(f"      new expected_pattern: {new_pattern!r}\n")
        else:
            print("\nNo fixes needed -- all configs already match their spec-sheet PDFs.")
    elif all_mismatches:
        print(f"\n{len(all_mismatches)} MISMATCH(ES) FOUND (re-run with --fix to correct them):\n")
        for code, field, name, value, pattern in all_mismatches:
            print(f"  [{code}] {name} (field: {field})")
            print(f"      spec-sheet PDF shows: {value!r}")
            print(f"      config expected_pattern: {pattern!r}\n")
        sys.exit(1)
    else:
        print("\nNo mismatches found.")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except AttributeError:
        pass
    main()
