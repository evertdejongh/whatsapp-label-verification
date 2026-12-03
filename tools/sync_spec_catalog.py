#!/usr/bin/env python3
"""
Syncs the Dole Table Grapes Pack Specifications catalog into AWS:
  1. Creates the whatsapp-spec-catalog DynamoDB table if it doesn't exist.
  2. Downloads each spec sheet PDF from its dl.d6.co.za source URL.
  3. Uploads each PDF to S3 at specs/{SPEC_CODE}_specsheet.pdf.
  4. Writes/overwrites a DynamoDB item per spec code (spec_code, description, pdf_url, pdf_s3_key).

Safe to re-run any time you get an updated spreadsheet from Dole -- just
update SPEC_ROWS below with the new/changed rows and re-run. Existing S3
objects and DynamoDB items are simply overwritten.

Run this in AWS CloudShell (region us-east-2), not on a local machine --
it needs both real internet egress and working AWS credentials.
"""

import json
import time
import urllib.request

import boto3
from botocore.exceptions import ClientError

REGION = "us-east-2"
BUCKET_NAME = "dole-pallet-specs-2026-677513501349-us-east-2-an"
TABLE_NAME = "whatsapp-spec-catalog"

SPEC_ROWS = [
  {
    "spec_code": "1A",
    "description": "1a_DOLE_4.5 kg - Dole & Primore carton",
    "pdf_url": ""
  },
  {
    "spec_code": "1B",
    "description": "1b_DOLE_10x 500g clamshell punnets - Dole or Generic punnet label & No label",
    "pdf_url": ""
  },
  {
    "spec_code": "1C",
    "description": "1c_DOLE FRANCE_10x 500g clamshell punnets - Generic (ALDI) punnet label",
    "pdf_url": ""
  },
  {
    "spec_code": "1D",
    "description": "1d_DOLE ITALY_10 x 500 g clamshell - Dole Italy label",
    "pdf_url": ""
  },
  {
    "spec_code": "1E",
    "description": "1e_DOLE_11 x 500 g heat seal punnets",
    "pdf_url": ""
  },
  {
    "spec_code": "3A",
    "description": "3a_AMFresh Iberia_3 lbs (1.5 kg) clamshell punnets - no label",
    "pdf_url": ""
  },
  {
    "spec_code": "4A",
    "description": "4a_DOLE IE_11 x 500g Heat seal  Punnets",
    "pdf_url": ""
  },
  {
    "spec_code": "5C",
    "description": "5c_DEG_6x650g ALDI ziplock bags",
    "pdf_url": ""
  },
  {
    "spec_code": "5D",
    "description": "5d_DEG_10 x 500g clamshell punnets - ALDI  underside label",
    "pdf_url": ""
  },
  {
    "spec_code": "6A",
    "description": "6a_GRAPES DIRECT & GLOBAL PACIFIC (& RICHARD HOCHFELD)_11 x 500g Heat seal punnets",
    "pdf_url": ""
  },
  {
    "spec_code": "6B",
    "description": "6b_GRAPES DIRECT _11 x 500g Heat seal punnets",
    "pdf_url": ""
  },
  {
    "spec_code": "6C",
    "description": "6c_GRAPES DIRECT & GLOBAL PACIFIC_11 x 400g Heat seal punnets - Sable Seedless",
    "pdf_url": ""
  },
  {
    "spec_code": "7A",
    "description": "7a_EVEREST FRESH_4.5 kg carton - paper bags - WS & RS seedless",
    "pdf_url": ""
  },
  {
    "spec_code": "7B",
    "description": "7b_EVEREST FRESH_10 x 500 g clamshell punnets, mixed varieties (RX), no label",
    "pdf_url": ""
  },
  {
    "spec_code": "8A",
    "description": "8a_EDEKA_10 x 500g clamshell punnets - Güt & Gunstig label",
    "pdf_url": ""
  },
  {
    "spec_code": "8B",
    "description": "8b_EDEKA_4.5 kg Black carton - Herzstűcke paper bag",
    "pdf_url": ""
  },
  {
    "spec_code": "8C",
    "description": "8c_EDEKA_4.5 kg carton - CSS, ALI, TIM & RS varieties paper bag",
    "pdf_url": ""
  },
  {
    "spec_code": "8D",
    "description": "8d_EDEKA_10 x 500g clamshell punnets - Netto Markttag label",
    "pdf_url": ""
  },
  {
    "spec_code": "8E",
    "description": "8e_EDEKA_10 x 500g clamshell punnets - Trauben Mix label",
    "pdf_url": ""
  },
  {
    "spec_code": "8F",
    "description": "8f_EDEKA_11x400g heatseal punnets  - Sable Seedless",
    "pdf_url": ""
  },
  {
    "spec_code": "8G",
    "description": "8g_EDEKA_7 x 650 g ziplock - Herzstűcke",
    "pdf_url": ""
  },
  {
    "spec_code": "9A",
    "description": "9a_DEG_4.5 kg carton - generic paper bag",
    "pdf_url": ""
  },
  {
    "spec_code": "9B",
    "description": "9b_DEG_10 x 500g clamshell punnets - LIDL labels",
    "pdf_url": ""
  },
  {
    "spec_code": "9C",
    "description": "9c_DEG_10 x 500g clamshell punnets - Dole labels",
    "pdf_url": ""
  },
  {
    "spec_code": "9D",
    "description": "9d_DEG_10 x 400g heatseal punnets - Sable Seedless",
    "pdf_url": ""
  },
  {
    "spec_code": "10A",
    "description": "10a_BAMA_10 x 500g clamshell punnets - Bendit label",
    "pdf_url": ""
  },
  {
    "spec_code": "10B",
    "description": "10b_BAMA_10 x 500g clamshell punnets - Cevita label",
    "pdf_url": ""
  },
  {
    "spec_code": "12A",
    "description": "12a_USA_6 x 1.36 kg (3 lb) clamshell punnets - Fresh label & sleeve",
    "pdf_url": ""
  },
  {
    "spec_code": "12B",
    "description": "12b_USA_6 x 1.36kg (3 lb) clamshell punnets - double sided variety labels",
    "pdf_url": ""
  },
  {
    "spec_code": "13A",
    "description": "13a_DEG_10 x 500g Clamshell punnets - Markise label",
    "pdf_url": ""
  },
  {
    "spec_code": "13B",
    "description": "13b_DEG_4.5 kg Black carton -  Beste Wahl paper bag",
    "pdf_url": ""
  },
  {
    "spec_code": "13C",
    "description": "13c_DEG_10 x 500g Clamshell punnets -JA! label",
    "pdf_url": ""
  },
  {
    "spec_code": "13D",
    "description": "13d_DEG_10 x 500g clamshell punnets - Beste Wahl Mix label",
    "pdf_url": ""
  },
  {
    "spec_code": "14A",
    "description": "14a_ISRAEL_10 x 500g clamshell punnets - Generic / Dole / Primore label",
    "pdf_url": ""
  },
  {
    "spec_code": "14B",
    "description": "14b_ISRAEL_4.5 kg sliderbags",
    "pdf_url": ""
  },
  {
    "spec_code": "15A",
    "description": "15a_RUSSIA_4.5 kg carton",
    "pdf_url": ""
  },
  {
    "spec_code": "15B",
    "description": "15b_RUSSIA_10x500g clamshell punnets - RVI label",
    "pdf_url": ""
  },
  {
    "spec_code": "16A",
    "description": "16a_DOLE NORDIC_10 x 500g clamshell punnets - COOP Label",
    "pdf_url": ""
  },
  {
    "spec_code": "16B",
    "description": "16b_DOLE NORDIC_10 x 500g clamshell punnets - Salling label",
    "pdf_url": ""
  },
  {
    "spec_code": "16C",
    "description": "16c_DOLE NORDIC_6 x 1.36kg clamshell punnets - Dole Nordic Costco labels",
    "pdf_url": ""
  },
  {
    "spec_code": "16D",
    "description": "16d_DOLE NORDIC_10 x 500g clamshell punnets - COOP Mer Smak AUTUMNCRISP label",
    "pdf_url": ""
  },
  {
    "spec_code": "16E",
    "description": "16e_DOLE NORDIC_6 x 750g clamshell punnets - Salling AUTUMNCRISP label",
    "pdf_url": ""
  },
  {
    "spec_code": "16F",
    "description": "16f_DOLE NORDIC_10 x 500g clamshell punnets - Gestus label",
    "pdf_url": ""
  },
  {
    "spec_code": "16G",
    "description": "16g_DOLE NORDIC_6 x 750g clamshell punnets - COOP Mer Smak AUTUMNCRISP label",
    "pdf_url": ""
  },
  {
    "spec_code": "17A",
    "description": "17a_MALAYSIA_4.5 kg & 10x500g clamshell punnets",
    "pdf_url": ""
  },
  {
    "spec_code": "17B",
    "description": "17b_SAUDI ARABIA_4.5 kg",
    "pdf_url": ""
  },
  {
    "spec_code": "17C",
    "description": "17c_INDIA_4.5 kg",
    "pdf_url": ""
  },
  {
    "spec_code": "17D",
    "description": "17d_VIETNAM_4.5 kg",
    "pdf_url": ""
  },
  {
    "spec_code": "17E",
    "description": "17e_INDONESIA_4.5 kg",
    "pdf_url": ""
  },
  {
    "spec_code": "20A",
    "description": "20a_CANADA_8.2kg  Dole or generic slider bags",
    "pdf_url": ""
  },
  {
    "spec_code": "20B",
    "description": "20b_CANADA_10 x 500g clamshell punnets - DOLE EN/FR  label",
    "pdf_url": ""
  },
  {
    "spec_code": "20C",
    "description": "20c_CANADA_8.2kg  Generic slider bags",
    "pdf_url": ""
  },
  {
    "spec_code": "20D",
    "description": "20d_CANADA_8.2kg  Generic slider bags",
    "pdf_url": ""
  },
]

s3 = boto3.client("s3", region_name=REGION)
dynamodb = boto3.resource("dynamodb", region_name=REGION)


def ensure_table():
    client = dynamodb.meta.client
    try:
        client.describe_table(TableName=TABLE_NAME)
        print(f"Table {TABLE_NAME} already exists.")
        return
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceNotFoundException":
            raise

    print(f"Creating table {TABLE_NAME}...")
    client.create_table(
        TableName=TABLE_NAME,
        KeySchema=[{"AttributeName": "spec_code", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "spec_code", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
    client.get_waiter("table_exists").wait(TableName=TABLE_NAME)
    print(f"Table {TABLE_NAME} created.")


def download_pdf(url):
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def main():
    ensure_table()
    table = dynamodb.Table(TABLE_NAME)

    ok, failed = [], []
    for row in SPEC_ROWS:
        spec_code = row["spec_code"]
        description = row["description"]
        pdf_url = row["pdf_url"]
        s3_key = f"specs/{spec_code}_specsheet.pdf"

        if not pdf_url:
            print(f"[{spec_code}] skipping, no pdf_url set yet.")
            failed.append((spec_code, "no pdf_url set"))
            continue

        try:
            print(f"[{spec_code}] downloading...")
            pdf_bytes = download_pdf(pdf_url)

            print(f"[{spec_code}] uploading to s3://{BUCKET_NAME}/{s3_key} ({len(pdf_bytes)} bytes)")
            s3.put_object(
                Bucket=BUCKET_NAME,
                Key=s3_key,
                Body=pdf_bytes,
                ContentType="application/pdf",
            )

            table.put_item(
                Item={
                    "spec_code": spec_code,
                    "description": description,
                    "pdf_url": pdf_url,
                    "pdf_s3_key": s3_key,
                }
            )
            print(f"[{spec_code}] done.")
            ok.append(spec_code)
        except Exception as e:
            print(f"[{spec_code}] FAILED: {e}")
            failed.append((spec_code, str(e)))

        time.sleep(0.2)  # light throttle against the source host

    print()
    print(f"Synced {len(ok)}/{len(SPEC_ROWS)} spec sheets.")
    if failed:
        print("Failed:")
        for code, err in failed:
            print(f"  {code}: {err}")


if __name__ == "__main__":
    main()
