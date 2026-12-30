import base64
import hashlib
import json
import logging
import os

from cryptography.fernet import Fernet

from app.channel.apprise_channel import AppriseChannel
from app.channel.twilio_call import TwilioCall

log = logging.getLogger(__name__)

KINDS = {"apprise": AppriseChannel, "twilio_call": TwilioCall}


def _fernet()->Fernet:
    key=hashlib.sha256(os.environ["FERNET_KEY"].encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))

def seal(config : dict)->str:
    return _fernet().encrypt(json.dumps(config).encode()).decode()

def unseal(token: str) -> dict:
    return json.loads(_fernet().decrypt(token.encode()))

def build_plan(rows : list[dict])->list:
    plan=[]
    for r in rows:
        try:
            cfg = json.loads(_fernet().decrypt(r['config'].encode()))
            plan.append(KINDS[r["kind"]](r["name"], **cfg))
        except Exception :
            log.warning("channel %s skipped: bad config or key", r["name"])
    return plan


