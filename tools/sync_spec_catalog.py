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
    "description": "4.5 kg | DOLE & PRIMORE",
    "pdf_url": ""
  },
  {
    "spec_code": "1B",
    "description": "10 x 500g clamshell / heatseal punnets | Dole or Generic punnet labels / No labels",
    "pdf_url": ""
  },
  {
    "spec_code": "1C",
    "description": "DOLE FRANCE | 10 x 500g clamshell punnets | Generic punnet labels",
    "pdf_url": ""
  },
  {
    "spec_code": "1D",
    "description": "DOLE ITALY | 10 x 500g clamshell punnets | Dole Italy labels",
    "pdf_url": ""
  },
  {
    "spec_code": "1E",
    "description": "1e DOLE 11 x 500 g heat seal punnets",
    "pdf_url": ""
  },
  {
    "spec_code": "3A",
    "description": "COSTCO ES | 6x1.5kg clamshell punnets | No labels",
    "pdf_url": ""
  },
  {
    "spec_code": "4A",
    "description": "IRELAND | 11 x 500 g | heatseal punnets",
    "pdf_url": ""
  },
  {
    "spec_code": "5C",
    "description": "ALDI Nord | 6x650g ALDI ziplock bags",
    "pdf_url": ""
  },
  {
    "spec_code": "5D",
    "description": "ALDI Nord | 10x500 g clamshell punnets | ALDI underside label",
    "pdf_url": ""
  },
  {
    "spec_code": "6A",
    "description": "ALDI UK | 11x500g heat seal punnets",
    "pdf_url": ""
  },
  {
    "spec_code": "6B",
    "description": "LIDL UK | 11 x 500 g Heatseal Punnets",
    "pdf_url": ""
  },
  {
    "spec_code": "6C",
    "description": "ALDI & LIDL UK | 11x400 g heatseal punnets | SABLE SEEDLESS\u00ae",
    "pdf_url": ""
  },
  {
    "spec_code": "7A",
    "description": "BIEDRONKA | 4.5 kg carton Paper bags",
    "pdf_url": ""
  },
  {
    "spec_code": "7B",
    "description": "7b EVEREST FRESH 10 x 500 g clamshell punnets, mixed varieties (RX), no label",
    "pdf_url": ""
  },
  {
    "spec_code": "8A",
    "description": "EDEKA: | 10 x 500g clamshell punnets | GUT & G\u00dcNSTIG label",
    "pdf_url": ""
  },
  {
    "spec_code": "8B",
    "description": "EDEKA | 4.5 kg Black carton | Herzst\u00fccke paper bag",
    "pdf_url": ""
  },
  {
    "spec_code": "8C",
    "description": "EDEKA NETTO | 4.5 kg | Netto paperbag",
    "pdf_url": ""
  },
  {
    "spec_code": "8D",
    "description": "EDEKA | 10 x 500 g clamshell punnets | Netto Markttag label",
    "pdf_url": ""
  },
  {
    "spec_code": "8E",
    "description": "EDEKA | NETTO | 10x500g clamshell punnets | Trauben Mix label",
    "pdf_url": ""
  },
  {
    "spec_code": "8F",
    "description": "EDEKA | 10x400g heat seal punnets",
    "pdf_url": ""
  },
  {
    "spec_code": "8G",
    "description": "8g EDEKA 7 x 650 g ziplock - Herzstűcke",
    "pdf_url": ""
  },
  {
    "spec_code": "9A",
    "description": "LIDL EU | 4.5 kg carton | Generic Paper bag",
    "pdf_url": ""
  },
  {
    "spec_code": "9B",
    "description": "LIDL EU | 10 x 500 g clamshell punnets | LIDL labels",
    "pdf_url": ""
  },
  {
    "spec_code": "9C",
    "description": "LIDL EU | 10x500g clamshell punnets | Dole labels",
    "pdf_url": ""
  },
  {
    "spec_code": "9D",
    "description": "LIDL EU | 10 x 400 g heatseal punnets | Sable Seedless",
    "pdf_url": ""
  },
  {
    "spec_code": "10A",
    "description": "BAMA | 10x500g clamshell punnets | Bendit labels",
    "pdf_url": ""
  },
  {
    "spec_code": "10B",
    "description": "BAMA | 10x500g clamshell punnets | CEVITA label",
    "pdf_url": ""
  },
  {
    "spec_code": "12A",
    "description": "COSTCO USA | 6 x 1.36 kg (3 lbs) clamshell punnets | Fresh label & sleeve",
    "pdf_url": ""
  },
  {
    "spec_code": "12B",
    "description": "USA | DAYKA & HACKETT | for SAM'S CLUB | 6 x 1.36 kg (3 lbs) Punnets | Double sided labels",
    "pdf_url": ""
  },
  {
    "spec_code": "13A",
    "description": "PENNY | 10x500g clamshell punnets | Markise label",
    "pdf_url": ""
  },
  {
    "spec_code": "13B",
    "description": "REWE | 4.5 kg | Beste Wahl paper bags",
    "pdf_url": ""
  },
  {
    "spec_code": "13C",
    "description": "REWE | 10x500g clamshell punnets | JA! label",
    "pdf_url": ""
  },
  {
    "spec_code": "13D",
    "description": "REWE: | 10x500g clamshell punnets | Beste Wahl Mix label",
    "pdf_url": ""
  },
  {
    "spec_code": "14A",
    "description": "ISRAEL | 10 x 500g clamshell punnets | Generic / Dole / Primore label",
    "pdf_url": ""
  },
  {
    "spec_code": "14B",
    "description": "14b ISRAEL 4.5 kg sliderbags",
    "pdf_url": ""
  },
  {
    "spec_code": "15A",
    "description": "RUSSIA | 4.5 kg",
    "pdf_url": ""
  },
  {
    "spec_code": "15B",
    "description": "15b RUSSIA 10x500g clamshell punnets - RVI label",
    "pdf_url": ""
  },
  {
    "spec_code": "16A",
    "description": "DOLE NORDIC | 10 x 500g clamshell punnets | COOP plastic label",
    "pdf_url": ""
  },
  {
    "spec_code": "16B",
    "description": "DOLE NORDIC | 10 x 500g clamshell punnets | Salling label",
    "pdf_url": ""
  },
  {
    "spec_code": "16C",
    "description": "DOLE NORDIC | for Costco Nordic | 6x1.36 kg (3 lb) clamshell punnets | Dole (Nordic) labels",
    "pdf_url": ""
  },
  {
    "spec_code": "16D",
    "description": "DOLE NORDIC | 10 x 500g clamshell punnets | COOP Mer Smak AUTUMNCRISP label",
    "pdf_url": ""
  },
  {
    "spec_code": "16E",
    "description": "DOLE NORDIC | 6x750 g clamshell punnets | Salling AUTUMNCRISP label",
    "pdf_url": ""
  },
  {
    "spec_code": "16F",
    "description": "DOLE NORDIC (DK) | 10 x 500g clamshell punnets | Gestus label",
    "pdf_url": ""
  },
  {
    "spec_code": "16G",
    "description": "DOLE NORDIC | 9 x 250g clamshell punnets | Salling label",
    "pdf_url": ""
  },
  {
    "spec_code": "17A",
    "description": "MALAYSIA | 4.5 kg slider bags / 10x500 g | clamshell punnets",
    "pdf_url": ""
  },
  {
    "spec_code": "17B",
    "description": "KINGDOM OF | SAUDI ARABIA | 4.5 kg",
    "pdf_url": ""
  },
  {
    "spec_code": "17C",
    "description": "INDIA | 4.5 kg",
    "pdf_url": ""
  },
  {
    "spec_code": "17D",
    "description": "17d VIETNAM 4.5 kg",
    "pdf_url": ""
  },
  {
    "spec_code": "17E",
    "description": "INDONESIA | 4.5 kg DOLE & PRIMORE",
    "pdf_url": ""
  },
  {
    "spec_code": "20A",
    "description": "CANADA | 8.2 kg | Dole / Generic slider bags",
    "pdf_url": ""
  },
  {
    "spec_code": "20B",
    "description": "CANADA | 10 x 500g clamshell punnets | Dole EN/FR label",
    "pdf_url": ""
  },
  {
    "spec_code": "20C",
    "description": "LOBLAWS | for OPPY | 8.2 kg Generic slider bags",
    "pdf_url": ""
  },
  {
    "spec_code": "20D",
    "description": "SOBEYS & METRO | for OPPY | 8.2 kg Generic slider bags",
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
