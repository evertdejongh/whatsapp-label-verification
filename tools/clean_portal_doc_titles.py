#!/usr/bin/env python3
"""
Re-runs the spec title cleanup (spec_title_normalize.py) over the titles of
documents already uploaded to the Grower Portal (grower-portal-documents).

Spec sheets were uploaded with the catalog description as their title, so
they carry the same OCR artifacts: "EDEKA | NETTO", "KINGDOM OF SAUDI ARABIA
4.5 kg", "Herzstűcke", "GüNSTIG".

Dry run by default: prints every title that would change and writes nothing.
Pass --apply to write the cleaned titles.

Usage:
  python tools/clean_portal_doc_titles.py           # show changes
  python tools/clean_portal_doc_titles.py --apply   # write them
"""
import argparse
import sys

import boto3

from spec_title_normalize import normalize_title

PROFILE = "evertj-dev"
REGION = "us-east-2"
TABLE_NAME = "grower-portal-documents"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--apply', action='store_true', help='Write the cleaned titles (default: dry run)')
    args = parser.parse_args()

    session = boto3.Session(profile_name=PROFILE, region_name=REGION)
    table = session.resource('dynamodb').Table(TABLE_NAME)

    items = []
    resp = table.scan()
    items.extend(resp.get('Items', []))
    while 'LastEvaluatedKey' in resp:
        resp = table.scan(ExclusiveStartKey=resp['LastEvaluatedKey'])
        items.extend(resp.get('Items', []))

    changes = []
    for item in items:
        old = item.get('title') or ''
        new = normalize_title(old)
        if new != old:
            changes.append((item['doc_id'], old, new))

    for doc_id, old, new in sorted(changes, key=lambda c: c[1]):
        print(f"{old}\n  -> {new}")

    if not args.apply:
        print(f"\n{len(changes)} of {len(items)} title(s) would change. Re-run with --apply to write them.")
        return

    for doc_id, _, new in changes:
        table.update_item(
            Key={'doc_id': doc_id},
            UpdateExpression='SET title = :t',
            ExpressionAttributeValues={':t': new},
        )
    print(f"\nUpdated {len(changes)} of {len(items)} title(s).")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except AttributeError:
        pass
    main()
