"""
Loads the Variety / VarietyGroup / IANNumbers / REWE-combinations / agent-
address / EDEKA-GTIN reference tables (used for cross-checking scanned label
values, e.g. PUC -> GGN) into DynamoDB. Variety, VarietyGroup, IANNumbers,
EDEKA GTINs, and the agent addresses are all read directly from their live
Clarion TPS files; REWE combinations are hardcoded (see the comment above
REWE_COMBINATION_ROWS).
whatsapp-puc and whatsapp-commodity are deliberately NOT handled here --
see the comment above sync_rewe_combinations() for why. Idempotent/safe to
re-run whenever the underlying Clarion data changes -- same pattern as
sync_spec_catalog.py.

Usage:
    python tools/sync_reference_tables.py
"""
import re
import os

import boto3
from botocore.exceptions import ClientError
from striprtf.striprtf import rtf_to_text

from tpsread import TPS


def normalize_key_text(value):
    """
    Collapses whitespace runs to a single space before upper-casing, matching
    the normalization the webhook applies to values it transcribes off a
    label (which can carry a line-wrap newline where this source data has a
    plain space) -- keeps stored keys and lookup keys on the same footing.
    """
    return re.sub(r"\s+", " ", str(value)).strip().upper()


def clean_tps_field(value):
    """
    TPS STRING fields are fixed-width and null-padded at rest -- a raw read
    carries that padding through as trailing \\x00 bytes, which plain
    .strip() doesn't touch. Splitting on the first \\x00 (rather than just
    .rstrip("\\x00")) also handles the case where a field was later
    overwritten with a shorter value: the old longer value's leftover tail
    sits *after* the null terminator, not at the true end of the fixed-width
    buffer, so rstrip alone would leave that stale fragment stuck onto the
    real value (e.g. "COPACABANA\\x00CE" -- genuinely corrupted-looking data
    found in whatsapp-variety, not a one-off). Every TPS field value needs
    this before use.
    """
    if value is None:
        return ""
    return str(value).split("\x00")[0].strip()


def clean_tps_rtf_field(value):
    """
    Same null-padding strip as clean_tps_field(), plus RTF->plain-text
    extraction for the handful of TPS fields stored as RTF blobs (Clarion's
    TEXT,RTF(TEXT:FIELD) fields -- e.g. VG:LIDLDESCRIPTION). Raw RTF control
    codes would never match real label text if a field like this is ever
    used for matching, so this is the form worth storing.
    """
    text = clean_tps_field(value)
    if not text:
        return ""
    return rtf_to_text(text).strip()


REGION = "us-east-2"

# Customers.TPS and InvCode.TPS are the live Clarion tables that Agents.xlsx
# and extracted_indian_addresses.xlsx used to be one-time manual exports of
# (confirmed by field-name lineage -- InvCode's INV:INDIANADDRESS3 is
# literally where extracted_indian_addresses.xlsx's oddly-spaced
# "Inv: IndianAddress3" header came from). Reading them directly here means
# this script tracks the live DoleLabels data instead of a snapshot someone
# has to remember to re-export.
TPS_DATA_DIR = r"C:\Clarion 12 Source\DoleLabels\Data"
CUSTOMERS_TPS_PATH = os.path.join(TPS_DATA_DIR, "Customers.TPS")
INVCODE_TPS_PATH = os.path.join(TPS_DATA_DIR, "InvCode.TPS")
VARIETIES_TPS_PATH = os.path.join(TPS_DATA_DIR, "Varieties.TPS")
VARGRPS_TPS_PATH = os.path.join(TPS_DATA_DIR, "VarGrps.TPS")
IAN_TPS_PATH = os.path.join(TPS_DATA_DIR, "ian.TPS")
EDEKA_GTINS_TPS_PATH = os.path.join(TPS_DATA_DIR, "EdekaGTINS.tps")
# Commodities.TPS was tried and dropped: tpsread can't parse it (its header
# carries what looks like an offset array none of the single-table files
# here have, suggesting multiple logical tables packed into the one
# physical file). Moot anyway -- whatsapp-commodity changes rarely enough
# that the user maintains it by hand via the dashboard's Reference Tables
# tab instead, same as whatsapp-puc (owned by a separate scheduled job).
# Neither is synced by this script; see the note above sync_rewe_combinations().
TPS_ENCODING = "cp1252"

VARIETY_TABLE = "whatsapp-variety"
VARIETY_GROUP_TABLE = "whatsapp-variety-group"
IAN_NUMBERS_TABLE = "whatsapp-ian-numbers"
REWE_COMBINATIONS_TABLE = "whatsapp-rewe-combinations"
AGENT_ADDRESSES_TABLE = "whatsapp-agent-addresses"
EDEKA_GTINS_TABLE = "whatsapp-edeka-gtins"

# Agent/importer codes are unique across every country that uses this table
# (confirmed by the user), so one shared table + one flat "Code" key covers
# all of them -- no need for a per-country namespace. Non-India rows come
# from tools/Agents.xlsx (see sync_general_agents()) rather than being
# hardcoded, now that a real source spreadsheet exists for them.
#
# One genuine cross-country code collision was found and resolved by the
# user 2026-09-10: code "XX" existed in the India sheet as a duplicate of
# "TA" (same company "SAMRIDDHI TRADE", same FSSAI -- a data-entry error in
# the original India source, not a real second consignee) and *separately*
# in Agents.xlsx as a real, different company ("PT. PARAHYANGAN SUKSES
# FOODS", Indonesia). Resolution: the India loader below explicitly skips
# "XX" (keeping only "TA" for Samriddhi Trade); Agents.xlsx's "XX" is the
# real occupant of that code going forward.
INDIA_DUPLICATE_CODES_TO_SKIP = {"XX"}

# REWE (13A/13B/13C/13D) rule 6: which GTIN/supplier-code/bilingual-name/
# packaging text is correct depends on Pack + VarietyGroup, except for a few
# variety groups that also depend on InventoryCode (BX/RX/3X on 'RH'; WS/RS/BS
# under pack A05D/A05A on 'JA'). Rather than teach the lookup engine that
# bucketing logic, every simple combination is stored under a 2-part key
# ("Pack#VarietyGroup") and each InvCode exception additionally gets a 3-part
# key ("Pack#VarietyGroup#InvCode") -- the webhook tries the 3-part key
# first, falling back to the 2-part one (see lambda_function.py's
# lookup_rules "fallback_key"). Hardcoded directly from the user's rules (no
# spreadsheet source), same pattern as sync_spec_catalog.py's embedded
# SPEC_ROWS.
REWE_COMBINATION_ROWS = []


def _add_rewe_rows(packs, variety_group, nan_puc, gtin, de, en, packaging, inv_code=None):
    for pack in packs:
        key_parts = [pack, variety_group] + ([inv_code] if inv_code else [])
        REWE_COMBINATION_ROWS.append({
            "lookup_key": "#".join(key_parts),
            "ReweNanPUC": nan_puc,
            "GTIN": gtin,
            "VarietyGroupDE": de,
            "VarietyGroupEN": en,
            "REWEPackaging": packaging,
        })


# Pack A04I / B04I bucket (4.5kg) -- no InventoryCode dependency here.
# GTINs refreshed 2026-12-11 from the live Clarion rule source the user
# pasted (ReweNanPUC/DE/EN/packaging confirmed unchanged, only the GTIN
# barcodes moved -- the old ones were stale).
_add_rewe_rows(["A04I", "B04I"], "WS", "7722245 - E4711", "4337256607520", "Trauben Hell Kernlos", "White Seedless", "4.5kg")
_add_rewe_rows(["A04I", "B04I"], "RS", "8873554 - E4711", "4337256602976", "Trauben Rot Kernlos", "Red Seedless", "4.5kg")
_add_rewe_rows(["A04I", "B04I"], "BS", "8952160 - E4711", "4337256607117", "Trauben Blau Kernlos", "Black Seedless", "4.5kg")

# Pack A05D / A05A bucket (10x500g). WS/RS/BS now also split on
# InventoryCode='JA' (new 2026-12-11, previously undocumented) the same way
# BX/RX/3X already split on InventoryCode='RH': default gets a 2-part key,
# the JA exception gets a 3-part key, same fallback_key lookup pattern.
_add_rewe_rows(["A05D", "A05A"], "WS", "7412355 - E4711", "4251291107428", "Trauben Hell Kernlos", "White Seedless", "10x500g")
_add_rewe_rows(["A05D", "A05A"], "WS", "7396639 - E4711", "4070308246680", "Trauben Hell Kernlos", "White Seedless", "10x500g", inv_code="JA")
_add_rewe_rows(["A05D", "A05A"], "RS", "9232885 - E4711", "4251291107442", "Trauben Dunkel Kernlos", "Red Seedless", "10x500g")
_add_rewe_rows(["A05D", "A05A"], "RS", "9382264 - E4711", "4070308243542", "Trauben Dunkel Kernlos", "Red Seedless", "10x500g", inv_code="JA")
_add_rewe_rows(["A05D", "A05A"], "BS", "9232885 - E4711", "4251291107442", "Trauben Dunkel Kernlos", "Black Seedless", "10x500g")
_add_rewe_rows(["A05D", "A05A"], "BS", "9382264 - E4711", "4070308243542", "Trauben Dunkel Kernlos", "Black Seedless", "10x500g", inv_code="JA")
# BX/RX/3X default (InventoryCode != 'RH')
for _vg in ("BX", "RX", "3X"):
    _add_rewe_rows(["A05D", "A05A"], _vg, "0377024 - E4711", "4251291107589", "Trauben Mix Kernlos", "Mixed Varieties", "10x500g")
# BX/RX/3X exception (InventoryCode == 'RH')
for _vg in ("BX", "RX", "3X"):
    _add_rewe_rows(
        ["A05D", "A05A"], _vg, "9001853 - E4711", "4337256859943",
        "Rewe Beste Wahl Tafeltrauben Mix, kernlos", "Mixed Varieties", "10x500g", inv_code="RH",
    )

dynamodb = boto3.resource("dynamodb", region_name=REGION)


def ensure_table(table_name, key_schema, attribute_definitions):
    client = dynamodb.meta.client
    try:
        client.describe_table(TableName=table_name)
        print(f"Table {table_name} already exists.")
        return
    except ClientError as e:
        if e.response["Error"]["Code"] != "ResourceNotFoundException":
            raise

    print(f"Creating table {table_name}...")
    client.create_table(
        TableName=table_name,
        KeySchema=key_schema,
        AttributeDefinitions=attribute_definitions,
        BillingMode="PAY_PER_REQUEST",
    )
    client.get_waiter("table_exists").wait(TableName=table_name)
    print(f"Table {table_name} created.")


def delete_all_items(table, key_attrs):
    """
    Wipes every item in `table` before a sync reloads it from the live TPS
    source, keyed only on `key_attrs`. batch_writer's overwrite_by_pkeys
    only ever replaces a row whose key still matches -- a row whose key
    *changes* (a Clarion rename, or a bug-fixed clean_tps_field() producing
    a different value than before) or that's gone from the source entirely
    is never deleted and lingers as a stale orphan (confirmed happening in
    whatsapp-variety: corrupted names like "COPACABANA\\x00CE" survived
    several syncs after the underlying field was fixed, because the new
    clean "COPACABANA" is a different key). Delete-all-then-reload trades a
    brief window where the table is empty/partial for the guarantee that it
    always exactly mirrors the source after the sync -- acceptable here
    since this script is run manually and these tables are small.
    """
    items = []
    scan_kwargs = {"ProjectionExpression": ", ".join(f"#k{i}" for i in range(len(key_attrs))),
                   "ExpressionAttributeNames": {f"#k{i}": attr for i, attr in enumerate(key_attrs)}}
    resp = table.scan(**scan_kwargs)
    items.extend(resp["Items"])
    while "LastEvaluatedKey" in resp:
        resp = table.scan(**scan_kwargs, ExclusiveStartKey=resp["LastEvaluatedKey"])
        items.extend(resp["Items"])

    count = 0
    with table.batch_writer() as batch:
        for item in items:
            batch.delete_item(Key={attr: item[attr] for attr in key_attrs})
            count += 1
    if count:
        print(f"{table.name}: deleted {count} existing rows before reload.")


def sync_variety():
    # VarietyName isn't globally unique on its own (a handful of names are
    # reused across different commodities, e.g. "EUREKA" is both a Blueberry
    # and a Lemon variety) -- Commodity is the range key so both rows survive
    # instead of one silently overwriting the other. Reads Varieties.TPS
    # directly (Clarion's live source) instead of WhatsAppTables.xlsx's
    # Variety sheet.
    ensure_table(
        VARIETY_TABLE,
        key_schema=[
            {"AttributeName": "VarietyName", "KeyType": "HASH"},
            {"AttributeName": "Commodity", "KeyType": "RANGE"},
        ],
        attribute_definitions=[
            {"AttributeName": "VarietyName", "AttributeType": "S"},
            {"AttributeName": "Commodity", "AttributeType": "S"},
        ],
    )
    table = dynamodb.Table(VARIETY_TABLE)
    delete_all_items(table, ["VarietyName", "Commodity"])
    tps = TPS(VARIETIES_TPS_PATH, encoding=TPS_ENCODING, cached=True, check=True, current_tablename="UNNAMED")
    count = 0
    with table.batch_writer(overwrite_by_pkeys=["VarietyName", "Commodity"]) as batch:
        for r in tps:
            variety_name = clean_tps_field(r.get("b'VAR:VARIETY'"))
            commodity = clean_tps_field(r.get("b'VAR:COMMODITY'"))
            if not variety_name or not commodity:
                continue
            batch.put_item(Item={
                "VarietyName": normalize_key_text(variety_name),
                "Commodity": normalize_key_text(commodity),
                "VarietyCode": clean_tps_field(r.get("b'VAR:CODE'")),
                "VarietyGroupCode": clean_tps_field(r.get("b'VAR:VARIETYGROUP'")),
            })
            count += 1
    print(f"{VARIETY_TABLE}: loaded {count} rows (from Varieties.TPS).")


def sync_variety_group():
    # VarietyGroupCode is confirmed globally unique (no two commodities reuse
    # the same code), so it's a clean single hash key. Reads VarGrps.TPS
    # directly. LidlTranslations isn't currently read by lambda_function.py
    # or the dashboard (checked both) -- kept for whatever it was meant for,
    # pulled from VG:LIDLDESCRIPTION's RTF via striprtf rather than stored as
    # raw RTF markup. VG:LIDLDESCRIPTION60MM (a second, smaller-label RTF
    # variant) isn't synced -- say if you want it added as its own field.
    ensure_table(
        VARIETY_GROUP_TABLE,
        key_schema=[{"AttributeName": "VarietyGroupCode", "KeyType": "HASH"}],
        attribute_definitions=[{"AttributeName": "VarietyGroupCode", "AttributeType": "S"}],
    )
    table = dynamodb.Table(VARIETY_GROUP_TABLE)
    delete_all_items(table, ["VarietyGroupCode"])
    tps = TPS(VARGRPS_TPS_PATH, encoding=TPS_ENCODING, cached=True, check=True, current_tablename="UNNAMED")
    count = 0
    with table.batch_writer(overwrite_by_pkeys=["VarietyGroupCode"]) as batch:
        for r in tps:
            code = clean_tps_field(r.get("b'VG:CODE'"))
            if not code:
                continue
            item = {
                "VarietyGroupCode": code,
                "Commodity": clean_tps_field(r.get("b'VG:COMMODITY'")).upper(),
            }
            lidl_translations = clean_tps_rtf_field(r.get("b'VG:LIDLDESCRIPTION'"))
            if lidl_translations:
                item["LidlTranslations"] = lidl_translations
            batch.put_item(Item=item)
            count += 1
    print(f"{VARIETY_GROUP_TABLE}: loaded {count} rows (from VarGrps.TPS).")


def sync_ian_numbers():
    # Four columns (Commodity, VarietyGroup, Pack, InventoryCode) make up the
    # real key -- DynamoDB only supports a hash+range key pair, so they're
    # concatenated into a single hash key rather than modeling a composite
    # range key for what's ultimately just an exact-match lookup. Reads
    # ian.TPS directly.
    ensure_table(
        IAN_NUMBERS_TABLE,
        key_schema=[{"AttributeName": "lookup_key", "KeyType": "HASH"}],
        attribute_definitions=[{"AttributeName": "lookup_key", "AttributeType": "S"}],
    )
    table = dynamodb.Table(IAN_NUMBERS_TABLE)
    delete_all_items(table, ["lookup_key"])
    tps = TPS(IAN_TPS_PATH, encoding=TPS_ENCODING, cached=True, check=True, current_tablename="UNNAMED")
    count = 0
    with table.batch_writer(overwrite_by_pkeys=["lookup_key"]) as batch:
        for r in tps:
            commodity = clean_tps_field(r.get("b'IAN:COMMODITY'")).upper()
            variety_group = clean_tps_field(r.get("b'IAN:VARIETYGROUP'")).upper()
            pack = clean_tps_field(r.get("b'IAN:PACK'")).upper()
            inventory_code = clean_tps_field(r.get("b'IAN:INVCODE'")).upper()
            ian_number = clean_tps_field(r.get("b'IAN:IAN'"))
            if not ian_number:
                continue
            batch.put_item(Item={
                "lookup_key": f"{commodity}#{variety_group}#{pack}#{inventory_code}",
                "Commodity": commodity,
                "VarietyGroup": variety_group,
                "Pack": pack,
                "InventoryCode": inventory_code,
                "IANNumber": ian_number,
            })
            count += 1
    print(f"{IAN_NUMBERS_TABLE}: loaded {count} rows (from ian.TPS).")


# whatsapp-puc and whatsapp-commodity are no longer synced by this script:
# PUC is already kept current by a separate scheduled job (confirmed with
# the user 2026-10-01 -- running this script's own version would just race
# it), and Commodity changes rarely enough that it's maintained by hand via
# the dashboard's Reference Tables tab instead. If either ever needs this
# script's help again, the old xlsx-reading implementations are in git
# history (both read from WhatsAppTables.xlsx's PUC/Commodity sheets, same
# ensure_table()/batch_writer() shape as the functions above).


def sync_rewe_combinations():
    ensure_table(
        REWE_COMBINATIONS_TABLE,
        key_schema=[{"AttributeName": "lookup_key", "KeyType": "HASH"}],
        attribute_definitions=[{"AttributeName": "lookup_key", "AttributeType": "S"}],
    )
    table = dynamodb.Table(REWE_COMBINATIONS_TABLE)
    delete_all_items(table, ["lookup_key"])
    count = 0
    with table.batch_writer(overwrite_by_pkeys=["lookup_key"]) as batch:
        for row in REWE_COMBINATION_ROWS:
            batch.put_item(Item=row)
            count += 1
    print(f"{REWE_COMBINATIONS_TABLE}: loaded {count} rows.")


def split_name_and_address(address1, *rest_lines):
    """
    Some source sheets run the company's full legal name straight into the
    first address line with no delimiter but a comma (e.g. "TENGINE SDN BHD,
    LOT 2457," or "SAHAJ LAXMI TRADERS, SHOP NO 23, GROUND FLOOR,"). Splitting
    at the first comma recovers a clean name for those rows -- the address
    fragment left over (if any) joins the rest of the address lines instead
    of staying glued to the name. Rows with no comma at all (Address1 is
    already just the name) are returned whole, unchanged. This matters
    because matching a name against the *whole* Address1 (name+address)
    would score low for a genuinely correct short name against a long
    combined string -- exactly the false-failure this split avoids. Shared
    by both the India and general-agents loaders below (same source-data
    shape, same fix).
    """
    name_part, _, addr1_remainder = address1.partition(",")
    importer_name = name_part.strip()
    address_lines = " ".join(p for p in [addr1_remainder.strip(), *rest_lines] if p)
    return importer_name, address_lines


def sync_agent_addresses():
    # Started as India-only (17C's consignee/agent code -> name, 3-line
    # address, FSSAI license number), generalized 2026-09-10 once 17A
    # (Malaysia) needed the exact same shape (agent code -> importer name +
    # address) -- renamed from whatsapp-india-addresses to this generic name.
    # Reads InvCode.TPS directly (Clarion's live source for this data, not a
    # manually re-exported snapshot) -- sync_general_agents() below loads the
    # non-India rows from Customers.TPS into the same table.
    #
    # Only ImporterName/AddressLines (the split results) and FSSAI are
    # actually referenced by any validation config -- the raw address
    # components aren't kept in the table at all, deliberately: this table is
    # hand-editable via the dashboard's Reference Tables tab, and keeping
    # unused raw fields alongside the derived ones they were split from would
    # let someone edit one without the other, silently drifting the two out
    # of sync.
    ensure_table(
        AGENT_ADDRESSES_TABLE,
        key_schema=[{"AttributeName": "Code", "KeyType": "HASH"}],
        attribute_definitions=[{"AttributeName": "Code", "AttributeType": "S"}],
    )
    table = dynamodb.Table(AGENT_ADDRESSES_TABLE)
    # Deletes everything in the shared table (India + general rows alike) --
    # sync_general_agents() below must NOT also delete-all, since it runs
    # after this and would wipe out the India rows just loaded here. Correct
    # only because main() always calls this before sync_general_agents().
    delete_all_items(table, ["Code"])
    tps = TPS(INVCODE_TPS_PATH, encoding=TPS_ENCODING, cached=True, check=True, current_tablename="UNNAMED")
    count = 0
    with table.batch_writer(overwrite_by_pkeys=["Code"]) as batch:
        for r in tps:
            code = normalize_key_text(clean_tps_field(r.get("b'INV:CODE'")))
            if not code or code in INDIA_DUPLICATE_CODES_TO_SKIP:
                continue
            address1 = clean_tps_field(r.get("b'INV:INDIANADDRESS'"))
            address2 = clean_tps_field(r.get("b'INV:INDIANADDRESS2'"))
            address3 = clean_tps_field(r.get("b'INV:INDIANADDRESS3'"))
            fssai = clean_tps_field(r.get("b'INV:INDIANFSSAINR'"))
            importer_name, address_lines = split_name_and_address(address1, address2, address3)
            item = {
                "Code": code,
                "ImporterName": importer_name,
                "AddressLines": address_lines,
            }
            if fssai:
                item["FSSAI"] = fssai
            batch.put_item(Item=item)
            count += 1
    print(f"{AGENT_ADDRESSES_TABLE}: loaded {count} India rows (from InvCode.TPS).")


def sync_general_agents():
    # Non-India agent/importer codes (Malaysia's 17A and onward) -- same
    # table, same Code/ImporterName/AddressLines shape as the India loader
    # above, just a different source table. Customers.TPS used to split
    # ImporterName out of a combined name+address CUS:ADDRESS1 field (via
    # split_name_and_address(), same as the India loader) because
    # CUS:CUSTOMER only held a short internal nickname -- as of 2026-12-10
    # the live table carries the real company name directly in CUS:CUSTOMER
    # and a single clean CUS:ADDRESS field (no more ADDRESS1-4), confirmed
    # against live data (e.g. code "WK" -> CUS:CUSTOMER "FRUITACE MARKETING
    # SDN BHD", CUS:ADDRESS "SUBLOT 31-32 LRG 7A DEMAK LAUT INDUSTRIAL PARK
    # JALAN BAKO PETRA JAYA 93050 KUCHING"), so no splitting is needed here
    # anymore.
    #
    # Runs after sync_agent_addresses() (same order as before this read from
    # TPS directly) so Customers.TPS wins on the one known Code overlap
    # between the two sources (code "LM" / FRESHPRO INTERNATIONAL, present
    # in both as the same company -- not a conflict like the historical "XX"
    # case below, just keeping today's precedence unchanged on principle).
    # Deliberately does NOT delete-all like the other sync_* functions --
    # sync_agent_addresses() already wiped the whole (shared) table above,
    # and doing it again here would delete the India rows that call just
    # loaded.
    ensure_table(
        AGENT_ADDRESSES_TABLE,
        key_schema=[{"AttributeName": "Code", "KeyType": "HASH"}],
        attribute_definitions=[{"AttributeName": "Code", "AttributeType": "S"}],
    )
    table = dynamodb.Table(AGENT_ADDRESSES_TABLE)
    tps = TPS(CUSTOMERS_TPS_PATH, encoding=TPS_ENCODING, cached=True, check=True, current_tablename="UNNAMED")
    count = 0
    with table.batch_writer(overwrite_by_pkeys=["Code"]) as batch:
        for r in tps:
            code = normalize_key_text(clean_tps_field(r.get("b'CUS:CODE'")))
            if not code:
                continue
            importer_name = clean_tps_field(r.get("b'CUS:CUSTOMER'"))
            address_lines = clean_tps_field(r.get("b'CUS:ADDRESS'"))
            if address_lines == "*":
                # "*" is a Clarion sentinel for "no address set on this
                # row, see the other entry for this code" -- confirmed
                # 2026-12-10 on code "WK", which has a second, placeholder
                # row ("DOLE SOURCING - FRUITACE MARK" / "*") alongside the
                # real "FRUITACE MARKETING SDN BHD" entry. Skipping it
                # means the complete row always wins regardless of which
                # one happens to come later in the file (batch_writer's
                # overwrite_by_pkeys otherwise just takes the last one
                # seen).
                continue
            batch.put_item(Item={
                "Code": code,
                "ImporterName": importer_name,
                "AddressLines": address_lines,
            })
            count += 1
    print(f"{AGENT_ADDRESSES_TABLE}: loaded {count} general-agent rows (from Customers.TPS).")


def sync_edeka_gtins():
    # Each source row identifies one EDEKA SKU by VarietyGroupCode +
    # VarietyCode (often blank -- EDEKA doesn't always care which specific
    # variety within a group) + InventoryCode + Pack, and carries that SKU's
    # punnet GTIN and/or carton GTIN (either can be blank -- not every SKU
    # ships both pack types). Neither GTIN column is usable as a hash key on
    # its own (both can be blank, and the webhook doesn't do a keyed GetItem
    # against this table -- see lambda_function.py's lookup_rules
    # "scan_match": a punnet label prints no Pack/InventoryCode to key off
    # of, only the barcode and the variety name, so the engine scans the
    # whole table matching GTINpunnet/GTINcarton + VarietyGroupCode instead).
    # The synthetic "lookup_key" exists only to satisfy DynamoDB's hash-key
    # requirement and give the dashboard's Reference Tables tab a stable row
    # identity -- same role as IAN Numbers' lookup_key, but unlike that
    # table, nothing ever does a GetItem against it. Reads EdekaGTINS.tps
    # directly (Clarion's live source, same TPS_DATA_DIR as the other
    # TPS-backed tables) -- this used to be a hand-maintained EdekaGTINs.xlsx
    # until EDEKA SKUs got their own table in the live DoleLabels data.
    ensure_table(
        EDEKA_GTINS_TABLE,
        key_schema=[{"AttributeName": "lookup_key", "KeyType": "HASH"}],
        attribute_definitions=[{"AttributeName": "lookup_key", "AttributeType": "S"}],
    )
    table = dynamodb.Table(EDEKA_GTINS_TABLE)
    delete_all_items(table, ["lookup_key"])
    tps = TPS(EDEKA_GTINS_TPS_PATH, encoding=TPS_ENCODING, cached=True, check=True, current_tablename="UNNAMED")

    count, skipped = 0, 0
    with table.batch_writer(overwrite_by_pkeys=["lookup_key"]) as batch:
        for r in tps:
            variety_group = clean_tps_field(r.get("b'EDE:VARIETYGROUP'")).upper()
            variety_code = clean_tps_field(r.get("b'EDE:VARIETYCODE'")).upper()
            inv_code = clean_tps_field(r.get("b'EDE:INVCODE'")).upper()
            pack = clean_tps_field(r.get("b'EDE:PACK'")).upper()
            gtin_punnet = clean_tps_field(r.get("b'EDE:GTINPUNNET'"))
            gtin_carton = clean_tps_field(r.get("b'EDE:GTINCARTON'"))

            if not variety_group or not inv_code or not pack:
                skipped += 1
                continue
            if not gtin_punnet and not gtin_carton:
                skipped += 1
                continue

            item = {
                "lookup_key": "#".join([variety_group, variety_code, inv_code, pack]),
                "VarietyGroupCode": variety_group,
                "InventoryCode": inv_code,
                "Pack": pack,
            }
            if variety_code:
                item["VarietyCode"] = variety_code
            brand = clean_tps_field(r.get("b'EDE:BRAND'"))
            if brand:
                item["Brand"] = brand
            size_count = clean_tps_field(r.get("b'EDE:SIZECOUNT'"))
            if size_count:
                item["SizeCount"] = size_count
            if gtin_punnet:
                item["GTINpunnet"] = gtin_punnet
            if gtin_carton:
                item["GTINcarton"] = gtin_carton

            batch.put_item(Item=item)
            count += 1

    print(f"{EDEKA_GTINS_TABLE}: loaded {count} rows, skipped {skipped} (missing key or both GTINs blank).")


def main():
    sync_variety()
    sync_variety_group()
    sync_ian_numbers()
    sync_rewe_combinations()
    # EDEKA GTINs comes before the Customers.TPS-dependent agent syncs below
    # so a flaky/failed TPS read there can't block this unrelated,
    # xlsx-sourced sync from running.
    sync_edeka_gtins()
    sync_agent_addresses()
    sync_general_agents()


if __name__ == "__main__":
    main()
