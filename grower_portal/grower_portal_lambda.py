import base64
import json
import logging
import os
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

AWS_REGION = os.environ.get('GROWER_PORTAL_AWS_REGION', 'us-east-2')
BUCKET_NAME = os.environ.get('GROWER_PORTAL_BUCKET', 'dole-grower-portal-677513501349-us-east-2')
PRESIGNED_URL_TTL_SECONDS = 3600
WHATSAPP_API_VERSION = 'v21.0'
PORTAL_URL = os.environ.get('PORTAL_URL', 'https://growers.dolesa.co.za')
USER_POOL_ID = os.environ.get('USER_POOL_ID')

USERS_TABLE = os.environ.get('USERS_TABLE', 'grower-portal-users')
GROUPS_TABLE = os.environ.get('GROUPS_TABLE', 'grower-portal-groups')
CATEGORIES_TABLE = os.environ.get('CATEGORIES_TABLE', 'grower-portal-categories')
POSTS_TABLE = os.environ.get('POSTS_TABLE', 'grower-portal-posts')
EVENTS_TABLE = os.environ.get('EVENTS_TABLE', 'grower-portal-events')
DOCUMENTS_TABLE = os.environ.get('DOCUMENTS_TABLE', 'grower-portal-documents')
MESSAGES_TABLE = os.environ.get('MESSAGES_TABLE', 'grower-portal-messages')
NOTIFY_LOG_TABLE = os.environ.get('NOTIFY_LOG_TABLE', 'grower-portal-notify-log')

ssm = boto3.client('ssm', region_name=AWS_REGION)
s3_client = boto3.client('s3', region_name=AWS_REGION, endpoint_url=f'https://s3.{AWS_REGION}.amazonaws.com')
dynamodb = boto3.resource('dynamodb', region_name=AWS_REGION)
cognito = boto3.client('cognito-idp', region_name=AWS_REGION)


def get_ssm_param(name):
    try:
        res = ssm.get_parameter(Name=name, WithDecryption=True)
        return res['Parameter']['Value']
    except Exception as e:
        logger.error(f"Failed to fetch SSM param {name}: {e}")
        return None


# ---------- generic helpers ----------

def _decimal_default(o):
    if isinstance(o, Decimal):
        return int(o) if o % 1 == 0 else float(o)
    raise TypeError


def json_response(data, status=200):
    return {
        'statusCode': status,
        'headers': {'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*'},
        'body': json.dumps(data, default=_decimal_default),
    }


def error_response(message, status=400):
    return json_response({'error': message}, status)


def parse_body(event):
    raw = event.get('body') or '{}'
    if event.get('isBase64Encoded'):
        raw = base64.b64decode(raw).decode('utf-8')
    try:
        return json.loads(raw)
    except Exception:
        return {}


def get_claims(event):
    try:
        return event['requestContext']['authorizer']['jwt']['claims']
    except (KeyError, TypeError):
        return {}


def get_user_id(event):
    return get_claims(event).get('sub')


def get_user_email(event):
    return get_claims(event).get('email')


def is_admin(event):
    return 'Admins' in get_claims(event).get('cognito:groups', '')


def require_admin(event):
    if not is_admin(event):
        return error_response('Admin access required', 403)
    return None


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def new_id():
    return uuid.uuid4().hex


def get_user_group_ids(event):
    user_id = get_user_id(event)
    if not user_id:
        return []
    item = dynamodb.Table(USERS_TABLE).get_item(Key={'user_id': user_id}).get('Item')
    return item.get('group_ids', []) if item else []


def is_visible(item, user_group_ids):
    target = item.get('target', 'all')
    if target == 'all':
        return True
    targets = [target] if isinstance(target, str) else target
    return any(g in targets for g in user_group_ids)


def get_presigned_url(key, download_filename=None):
    if not key:
        return None
    params = {'Bucket': BUCKET_NAME, 'Key': key}
    if download_filename:
        params['ResponseContentDisposition'] = f'attachment; filename="{download_filename}"'
    try:
        return s3_client.generate_presigned_url('get_object', Params=params, ExpiresIn=PRESIGNED_URL_TTL_SECONDS)
    except ClientError as e:
        logger.error(f'Failed to presign {key}: {e}')
        return None


def document_filename(doc):
    s3_key = doc.get('s3_key', '')
    basename = s3_key.rsplit('/', 1)[-1]
    doc_id = doc.get('doc_id', '')
    prefix = f'{doc_id}_'
    return basename[len(prefix):] if basename.startswith(prefix) else basename


def add_document_urls(doc):
    doc['view_url'] = get_presigned_url(doc.get('s3_key'))
    doc['download_url'] = get_presigned_url(doc.get('s3_key'), download_filename=document_filename(doc))
    return doc


# ---------- WhatsApp broadcast (reuses the same Business number/credentials
# as the label-verification bot -- growers already use WhatsApp daily, so
# this is the "push notification" channel for v1, no native mobile app
# push infra needed) ----------

def get_whatsapp_credentials():
    return get_ssm_param('/whatsapp/access_token'), get_ssm_param('/whatsapp/phone_number_id')


def send_whatsapp_text(recipient_phone, text_body, access_token, phone_number_id):
    url = f"https://graph.facebook.com/{WHATSAPP_API_VERSION}/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient_phone,
        "type": "text",
        "text": {"body": text_body},
    }
    req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req) as response:
            response.read()
        return True, None
    except urllib.error.HTTPError as e:
        err_body = e.read().decode('utf-8')
        logger.error(f'WhatsApp send to {recipient_phone} rejected: {e.code} {err_body}')
        return False, err_body
    except Exception as e:
        logger.error(f'WhatsApp send to {recipient_phone} failed: {e}')
        return False, str(e)


def get_recipients_for_target(target):
    all_users = dynamodb.Table(USERS_TABLE).scan().get('Items', [])
    active = [u for u in all_users if u.get('status') == 'active' and u.get('phone')]
    if target == 'all':
        return active
    targets = [target] if isinstance(target, str) else target
    return [u for u in active if any(g in (u.get('group_ids') or []) for g in targets)]


def do_broadcast(item_type, item_id, item):
    access_token, phone_number_id = get_whatsapp_credentials()
    if not access_token or not phone_number_id:
        return {'sent': 0, 'failed': 0, 'error': 'WhatsApp credentials not configured'}

    recipients = get_recipients_for_target(item.get('target', 'all'))
    title = item.get('title') or item_type.capitalize()
    message = f"Dole Grower Portal -- new {item_type}: {title}\n{PORTAL_URL}"

    notify_table = dynamodb.Table(NOTIFY_LOG_TABLE)
    sent, failed = 0, 0
    for recipient in recipients:
        phone = recipient['phone']
        ok, err = send_whatsapp_text(phone, message, access_token, phone_number_id)
        notify_table.put_item(Item={
            'item_id': item_id,
            'sort_key': f'{now_iso()}#{phone}',
            'item_type': item_type,
            'recipient_user_id': recipient.get('user_id', ''),
            'phone': phone,
            'channel': 'whatsapp',
            'status': 'sent' if ok else 'failed',
            'error': err or '',
        })
        sent += 1 if ok else 0
        failed += 0 if ok else 1
    return {'sent': sent, 'failed': failed, 'recipients': len(recipients)}


# ---------- groups ----------

def handle_groups(event, method, parts):
    table = dynamodb.Table(GROUPS_TABLE)
    item_id = parts[1] if len(parts) > 1 else None

    if method == 'GET' and not item_id:
        if is_admin(event):
            items = table.scan().get('Items', [])
        else:
            items = [item for gid in get_user_group_ids(event)
                     for item in [table.get_item(Key={'group_id': gid}).get('Item')] if item]
        return json_response({'items': items})

    if method == 'GET' and item_id:
        item = table.get_item(Key={'group_id': item_id}).get('Item')
        return json_response(item) if item else error_response('Not found', 404)

    if method == 'POST' and not item_id:
        denied = require_admin(event)
        if denied:
            return denied
        body = parse_body(event)
        name = (body.get('name') or '').strip()
        if not name:
            return error_response('name is required')
        item = {
            'group_id': new_id(),
            'name': name,
            'description': body.get('description', ''),
            'created_by': get_user_email(event) or get_user_id(event),
            'created_at': now_iso(),
        }
        table.put_item(Item=item)
        return json_response(item, 201)

    if method == 'PUT' and item_id:
        denied = require_admin(event)
        if denied:
            return denied
        existing = table.get_item(Key={'group_id': item_id}).get('Item')
        if not existing:
            return error_response('Not found', 404)
        body = parse_body(event)
        for f in ('name', 'description'):
            if f in body:
                existing[f] = body[f]
        table.put_item(Item=existing)
        return json_response(existing)

    if method == 'DELETE' and item_id:
        denied = require_admin(event)
        if denied:
            return denied
        table.delete_item(Key={'group_id': item_id})
        return json_response({'deleted': item_id})

    return error_response('Method not allowed', 405)


# ---------- document categories (flat shared taxonomy, visible to anyone
# authenticated -- unlike groups there's no audience restriction here) ----------

def handle_categories(event, method, parts):
    table = dynamodb.Table(CATEGORIES_TABLE)
    item_id = parts[1] if len(parts) > 1 else None

    if method == 'GET' and not item_id:
        items = table.scan().get('Items', [])
        items.sort(key=lambda i: i.get('name', ''))
        return json_response({'items': items})

    if method == 'GET' and item_id:
        item = table.get_item(Key={'category_id': item_id}).get('Item')
        return json_response(item) if item else error_response('Not found', 404)

    if method == 'POST' and not item_id:
        denied = require_admin(event)
        if denied:
            return denied
        body = parse_body(event)
        name = (body.get('name') or '').strip()
        if not name:
            return error_response('name is required')
        item = {
            'category_id': new_id(),
            'name': name,
            'created_by': get_user_email(event) or get_user_id(event),
            'created_at': now_iso(),
        }
        table.put_item(Item=item)
        return json_response(item, 201)

    if method == 'PUT' and item_id:
        denied = require_admin(event)
        if denied:
            return denied
        existing = table.get_item(Key={'category_id': item_id}).get('Item')
        if not existing:
            return error_response('Not found', 404)
        body = parse_body(event)
        if 'name' in body:
            existing['name'] = (body['name'] or '').strip()
        table.put_item(Item=existing)
        return json_response(existing)

    if method == 'DELETE' and item_id:
        denied = require_admin(event)
        if denied:
            return denied
        table.delete_item(Key={'category_id': item_id})
        return json_response({'deleted': item_id})

    return error_response('Method not allowed', 405)


# ---------- users ----------

def handle_users(event, method, parts):
    table = dynamodb.Table(USERS_TABLE)
    item_id = parts[1] if len(parts) > 1 else None
    action = parts[2] if len(parts) > 2 else None

    if method == 'GET' and item_id == 'me':
        uid = get_user_id(event)
        if not uid:
            return error_response('Unauthorized', 401)
        item = table.get_item(Key={'user_id': uid}).get('Item') or {
            'user_id': uid, 'email': get_user_email(event), 'group_ids': [],
        }
        item['is_admin'] = is_admin(event)
        return json_response(item)

    if method == 'GET' and not item_id:
        denied = require_admin(event)
        if denied:
            return denied
        return json_response({'items': table.scan().get('Items', [])})

    if method == 'GET' and item_id:
        denied = require_admin(event)
        if denied:
            return denied
        item = table.get_item(Key={'user_id': item_id}).get('Item')
        return json_response(item) if item else error_response('Not found', 404)

    if method == 'POST' and item_id and action == 'resend-invite':
        denied = require_admin(event)
        if denied:
            return denied
        if not USER_POOL_ID:
            return error_response('USER_POOL_ID not configured', 500)
        existing = table.get_item(Key={'user_id': item_id}).get('Item')
        if not existing:
            return error_response('Not found', 404)
        try:
            cognito.admin_create_user(
                UserPoolId=USER_POOL_ID,
                Username=existing['email'],
                MessageAction='RESEND',
                DesiredDeliveryMediums=['EMAIL'],
            )
        except ClientError as e:
            code = e.response.get('Error', {}).get('Code')
            if code == 'UserNotFoundException':
                return error_response('Cognito account not found for this user', 404)
            return error_response(
                'Could not resend invite -- this user may have already signed in and set their password', 400,
            )
        return json_response({'invited': item_id})

    if method == 'POST' and not item_id:
        denied = require_admin(event)
        if denied:
            return denied
        if not USER_POOL_ID:
            return error_response('USER_POOL_ID not configured', 500)
        body = parse_body(event)
        email = (body.get('email') or '').strip().lower()
        if not email:
            return error_response('email is required')
        role = body.get('role', 'grower')

        try:
            cognito_resp = cognito.admin_create_user(
                UserPoolId=USER_POOL_ID,
                Username=email,
                UserAttributes=[
                    {'Name': 'email', 'Value': email},
                    {'Name': 'email_verified', 'Value': 'true'},
                ],
                DesiredDeliveryMediums=['EMAIL'],
            )
        except ClientError as e:
            return error_response(f'Could not create Cognito user: {e}', 400)

        sub = next(a['Value'] for a in cognito_resp['User']['Attributes'] if a['Name'] == 'sub')
        cognito.admin_add_user_to_group(
            UserPoolId=USER_POOL_ID, Username=email,
            GroupName='Admins' if role == 'admin' else 'Growers',
        )

        item = {
            'user_id': sub,
            'email': email,
            'display_name': body.get('display_name', email),
            'phone': body.get('phone', ''),
            'agent_code': body.get('agent_code', ''),
            'group_ids': body.get('group_ids', []),
            'role': role,
            'status': 'active',
            'created_at': now_iso(),
        }
        table.put_item(Item=item)
        return json_response(item, 201)

    if method == 'PUT' and item_id:
        denied = require_admin(event)
        if denied:
            return denied
        existing = table.get_item(Key={'user_id': item_id}).get('Item')
        if not existing:
            return error_response('Not found', 404)
        body = parse_body(event)
        prev_role = existing.get('role', 'grower')
        prev_status = existing.get('status', 'active')
        for f in ('display_name', 'phone', 'agent_code', 'group_ids', 'status', 'role'):
            if f in body:
                existing[f] = body[f]

        new_role = existing.get('role', 'grower')
        if 'role' in body and new_role != prev_role and USER_POOL_ID:
            try:
                cognito.admin_remove_user_from_group(
                    UserPoolId=USER_POOL_ID, Username=existing['email'],
                    GroupName='Admins' if prev_role == 'admin' else 'Growers',
                )
                cognito.admin_add_user_to_group(
                    UserPoolId=USER_POOL_ID, Username=existing['email'],
                    GroupName='Admins' if new_role == 'admin' else 'Growers',
                )
            except ClientError as e:
                logger.error(f'Failed to update Cognito group for {existing["email"]}: {e}')

        new_status = existing.get('status', 'active')
        if 'status' in body and new_status != prev_status and USER_POOL_ID:
            try:
                if new_status == 'active':
                    cognito.admin_enable_user(UserPoolId=USER_POOL_ID, Username=existing['email'])
                else:
                    cognito.admin_disable_user(UserPoolId=USER_POOL_ID, Username=existing['email'])
            except ClientError as e:
                logger.error(f'Failed to update Cognito status for {existing["email"]}: {e}')

        table.put_item(Item=existing)
        return json_response(existing)

    if method == 'DELETE' and item_id:
        denied = require_admin(event)
        if denied:
            return denied
        existing = table.get_item(Key={'user_id': item_id}).get('Item')
        if not existing:
            return error_response('Not found', 404)
        existing['status'] = 'inactive'
        table.put_item(Item=existing)
        try:
            cognito.admin_disable_user(UserPoolId=USER_POOL_ID, Username=existing['email'])
        except ClientError as e:
            logger.error(f'Failed to disable Cognito user {existing["email"]}: {e}')
        return json_response({'deactivated': item_id})

    return error_response('Method not allowed', 405)


# ---------- posts / events: same broadcastable-resource shape ----------

def handle_broadcastable(table_name, id_field, item_type, body_fields, event, method, parts):
    table = dynamodb.Table(table_name)
    item_id = parts[1] if len(parts) > 1 else None

    if method == 'GET' and not item_id:
        items = table.scan().get('Items', [])
        if not is_admin(event):
            group_ids = get_user_group_ids(event)
            items = [i for i in items if is_visible(i, group_ids)]
        items.sort(key=lambda i: i.get('created_at', ''), reverse=True)
        return json_response({'items': items})

    if method == 'GET' and item_id:
        item = table.get_item(Key={id_field: item_id}).get('Item')
        if not item:
            return error_response('Not found', 404)
        if not is_admin(event) and not is_visible(item, get_user_group_ids(event)):
            return error_response('Not found', 404)
        return json_response(item)

    if method == 'POST' and not item_id:
        denied = require_admin(event)
        if denied:
            return denied
        body = parse_body(event)
        new_item_id = new_id()
        item = {
            id_field: new_item_id,
            'target': body.get('target', 'all'),
            'author': get_user_email(event) or get_user_id(event),
            'created_at': now_iso(),
        }
        for f in body_fields:
            item[f] = body.get(f, '')
        table.put_item(Item=item)
        if body.get('broadcast'):
            item['broadcast_result'] = do_broadcast(item_type, new_item_id, item)
        return json_response(item, 201)

    if method == 'PUT' and item_id:
        denied = require_admin(event)
        if denied:
            return denied
        existing = table.get_item(Key={id_field: item_id}).get('Item')
        if not existing:
            return error_response('Not found', 404)
        body = parse_body(event)
        for f in body_fields + ['target']:
            if f in body:
                existing[f] = body[f]
        table.put_item(Item=existing)
        if body.get('broadcast'):
            existing['broadcast_result'] = do_broadcast(item_type, item_id, existing)
        return json_response(existing)

    if method == 'DELETE' and item_id:
        denied = require_admin(event)
        if denied:
            return denied
        table.delete_item(Key={id_field: item_id})
        return json_response({'deleted': item_id})

    return error_response('Method not allowed', 405)


def handle_posts(event, method, parts):
    return handle_broadcastable(POSTS_TABLE, 'post_id', 'post', ['title', 'body'], event, method, parts)


def handle_events(event, method, parts):
    return handle_broadcastable(
        EVENTS_TABLE, 'event_id', 'event',
        ['title', 'description', 'start', 'end', 'location'], event, method, parts,
    )


# ---------- documents (S3-backed, upload differs enough from the generic
# shape above to warrant its own handler) ----------

def handle_documents(event, method, parts):
    table = dynamodb.Table(DOCUMENTS_TABLE)
    item_id = parts[1] if len(parts) > 1 else None

    if method == 'GET' and not item_id:
        items = table.scan().get('Items', [])
        if not is_admin(event):
            group_ids = get_user_group_ids(event)
            items = [i for i in items if is_visible(i, group_ids)]
        for i in items:
            add_document_urls(i)
        items.sort(key=lambda i: i.get('uploaded_at', ''), reverse=True)
        return json_response({'items': items})

    if method == 'GET' and item_id:
        item = table.get_item(Key={'doc_id': item_id}).get('Item')
        if not item:
            return error_response('Not found', 404)
        if not is_admin(event) and not is_visible(item, get_user_group_ids(event)):
            return error_response('Not found', 404)
        add_document_urls(item)
        return json_response(item)

    if method == 'POST' and not item_id:
        denied = require_admin(event)
        if denied:
            return denied
        body = parse_body(event)
        title = (body.get('title') or '').strip()
        content_b64 = body.get('content_b64')
        if not title or not content_b64:
            return error_response('title and content_b64 are required')
        try:
            file_bytes = base64.b64decode(content_b64)
        except Exception:
            return error_response('content_b64 is not valid base64')

        doc_id = new_id()
        filename = body.get('filename', 'document')
        content_type = body.get('content_type', 'application/octet-stream')
        s3_key = f'documents/{doc_id}_{filename}'
        s3_client.put_object(Bucket=BUCKET_NAME, Key=s3_key, Body=file_bytes, ContentType=content_type)

        item = {
            'doc_id': doc_id,
            'title': title,
            's3_key': s3_key,
            'content_type': content_type,
            'target': body.get('target', 'all'),
            'category': (body.get('category') or '').strip(),
            'uploaded_by': get_user_email(event) or get_user_id(event),
            'uploaded_at': now_iso(),
        }
        table.put_item(Item=item)
        if body.get('broadcast'):
            item['broadcast_result'] = do_broadcast('document', doc_id, item)
        add_document_urls(item)
        return json_response(item, 201)

    if method == 'PUT' and item_id:
        denied = require_admin(event)
        if denied:
            return denied
        existing = table.get_item(Key={'doc_id': item_id}).get('Item')
        if not existing:
            return error_response('Not found', 404)
        body = parse_body(event)

        if 'title' in body:
            existing['title'] = body['title']
        if 'target' in body:
            existing['target'] = body['target']
        if 'category' in body:
            existing['category'] = (body['category'] or '').strip()

        if body.get('content_b64'):
            try:
                file_bytes = base64.b64decode(body['content_b64'])
            except Exception:
                return error_response('content_b64 is not valid base64')
            old_s3_key = existing.get('s3_key')
            filename = body.get('filename', 'document')
            content_type = body.get('content_type', existing.get('content_type', 'application/octet-stream'))
            new_s3_key = f'documents/{item_id}_{filename}'
            s3_client.put_object(Bucket=BUCKET_NAME, Key=new_s3_key, Body=file_bytes, ContentType=content_type)
            if old_s3_key and old_s3_key != new_s3_key:
                try:
                    s3_client.delete_object(Bucket=BUCKET_NAME, Key=old_s3_key)
                except ClientError as e:
                    logger.error(f'Failed to delete superseded S3 object {old_s3_key}: {e}')
            existing['s3_key'] = new_s3_key
            existing['content_type'] = content_type

        table.put_item(Item=existing)
        if body.get('broadcast'):
            existing['broadcast_result'] = do_broadcast('document', item_id, existing)
        add_document_urls(existing)
        return json_response(existing)

    if method == 'DELETE' and item_id:
        denied = require_admin(event)
        if denied:
            return denied
        existing = table.get_item(Key={'doc_id': item_id}).get('Item')
        if existing and existing.get('s3_key'):
            try:
                s3_client.delete_object(Bucket=BUCKET_NAME, Key=existing['s3_key'])
            except ClientError as e:
                logger.error(f'Failed to delete S3 object {existing["s3_key"]}: {e}')
        table.delete_item(Key={'doc_id': item_id})
        return json_response({'deleted': item_id})

    return error_response('Method not allowed', 405)


# ---------- group messages (flat append-only thread per group) ----------

def handle_messages(event, method, qs):
    table = dynamodb.Table(MESSAGES_TABLE)

    if method == 'GET':
        group_id = qs.get('group_id')
        if not group_id:
            return error_response('group_id query param is required')
        if not is_admin(event) and group_id not in get_user_group_ids(event):
            return error_response('Not a member of this group', 403)
        res = table.query(KeyConditionExpression=Key('group_id').eq(group_id))
        return json_response({'items': res.get('Items', [])})

    if method == 'POST':
        body = parse_body(event)
        group_id = body.get('group_id')
        text = (body.get('body') or '').strip()
        if not group_id or not text:
            return error_response('group_id and body are required')
        if not is_admin(event) and group_id not in get_user_group_ids(event):
            return error_response('Not a member of this group', 403)
        ts = now_iso()
        item = {
            'group_id': group_id,
            'sort_key': f'{ts}#{new_id()}',
            'sender_id': get_user_id(event),
            'sender_email': get_user_email(event),
            'body': text,
            'created_at': ts,
        }
        table.put_item(Item=item)
        return json_response(item, 201)

    return error_response('Method not allowed', 405)


# ---------- manual/standalone broadcast trigger ----------

def handle_broadcast(event, method):
    if method != 'POST':
        return error_response('Method not allowed', 405)
    denied = require_admin(event)
    if denied:
        return denied
    body = parse_body(event)
    item_type = body.get('item_type')
    item_id = body.get('item_id')
    table_map = {'post': (POSTS_TABLE, 'post_id'), 'event': (EVENTS_TABLE, 'event_id'), 'document': (DOCUMENTS_TABLE, 'doc_id')}
    if item_type not in table_map or not item_id:
        return error_response('item_type (post|event|document) and item_id are required')
    table_name, id_field = table_map[item_type]
    item = dynamodb.Table(table_name).get_item(Key={id_field: item_id}).get('Item')
    if not item:
        return error_response('Not found', 404)
    return json_response(do_broadcast(item_type, item_id, item))


# ---------- router ----------

def lambda_handler(event, context):
    method = event.get('requestContext', {}).get('http', {}).get('method', event.get('httpMethod', 'GET'))
    path = event.get('rawPath') or event.get('path') or '/'
    parts = [p for p in path.strip('/').split('/') if p]
    qs = event.get('queryStringParameters') or {}

    try:
        if not parts:
            return error_response('Not found', 404)
        resource = parts[0]

        if resource == 'groups':
            return handle_groups(event, method, parts)
        if resource == 'categories':
            return handle_categories(event, method, parts)
        if resource == 'users':
            return handle_users(event, method, parts)
        if resource == 'posts':
            return handle_posts(event, method, parts)
        if resource == 'events':
            return handle_events(event, method, parts)
        if resource == 'documents':
            return handle_documents(event, method, parts)
        if resource == 'messages':
            return handle_messages(event, method, qs)
        if resource == 'broadcast':
            return handle_broadcast(event, method)

        return error_response('Not found', 404)
    except Exception as e:
        logger.exception('Unhandled error')
        return error_response(f'Internal error: {e}', 500)
