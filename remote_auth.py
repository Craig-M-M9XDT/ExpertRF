"""Experimental local SCRAM-SHA-256 password proof, wrapped in HTTPS JSON.

The password and derived ClientKey stay on the respective devices. The
station saves only a salted SCRAM verifier. Native TLS is mandatory for
account mode; raw SPE clients use their separate configured IP allowlist.
"""
import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import tempfile
import threading
import time

from platform_ui import appearance_path

ITERATIONS = 600_000
NAME = re.compile(r"[A-Za-z0-9_.@-]{1,64}\Z")
NONCE = re.compile(r"[A-Za-z0-9_-]{22,96}\Z")


def encode(data):
    return base64.b64encode(data).decode("ascii")


def decode(text, size):
    if not isinstance(text,str) or len(text) > 128:
        raise ValueError("Invalid proof data")
    data = base64.b64decode(text,validate=True)
    if len(data) != size or encode(data) != text:
        raise ValueError("Invalid proof data")
    return data


def mac(key, data):
    return hmac.digest(key,data,"sha256")


@dataclass(frozen=True)
class Account:
    username: str
    salt: bytes
    stored_key: bytes
    server_key: bytes
    cert: str
    key: str

    @classmethod
    def create(cls, username, password, cert, key):
        if not NAME.fullmatch(username):
            raise ValueError("Username: 1–64 letters, numbers, . _ @ or -")
        if not 12 <= len(password) <= 128 or any(not 32 <= ord(c) <= 126 for c in password):
            raise ValueError("Use a 12–128 character printable ASCII passphrase")
        salt = secrets.token_bytes(24)
        salted = hashlib.pbkdf2_hmac("sha256",password.encode("ascii"),salt,ITERATIONS)
        return cls(username,salt,hashlib.sha256(mac(salted,b"Client Key")).digest(),
                   mac(salted,b"Server Key"),cert,key)

    def tls_context(self):
        if not self.cert or not self.key:
            raise ValueError("Choose a trusted HTTPS certificate and matching private key")
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version=ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(self.cert,self.key,password=lambda: '')
        return ctx


def account_path():
    return appearance_path().with_name("remote-login.json")


def load_account(path=None):
    p=Path(path or account_path())
    try:
        data=json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    try:
        if data.get("mode") == "digest-sha256":
            from remote_digest import DigestAccount
            if not NAME.fullmatch(data["username"]) or not re.fullmatch(r"[0-9a-f]{64}",data["ha1"]):
                raise ValueError
            return DigestAccount(data["username"],data["ha1"])
        if data.get("mode") not in (None,"scram-https"):
            raise ValueError
        if not NAME.fullmatch(data["username"]) or data["iterations"] != ITERATIONS:
            raise ValueError
        if any(not isinstance(data[k],str) or not data[k] for k in ("cert","key")):
            raise ValueError
        return Account(data["username"],decode(data["salt"],24),decode(data["stored_key"],32),
                       decode(data["server_key"],32),data["cert"],data["key"])
    except (KeyError,TypeError,ValueError,AttributeError) as exc:
        raise ValueError("Invalid local browser login configuration; repair it before starting") from exc


def save_account(account, path=None):
    p=Path(path or account_path())
    from remote_digest import DigestAccount
    account.tls_context()  # fail before replacing the prior valid settings
    if isinstance(account,DigestAccount):
        data={"mode":"digest-sha256","username":account.username,"ha1":account.ha1}
    else:
        data={"username":account.username,"iterations":ITERATIONS,
              "salt":encode(account.salt),"stored_key":encode(account.stored_key),
              "server_key":encode(account.server_key),"cert":account.cert,"key":account.key}
    p.parent.mkdir(parents=True,exist_ok=True)
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=p.parent,
                                         prefix=".remote-login-",delete=False) as f:
            temp=Path(f.name)
            json.dump(data,f)
            f.flush()
            os.fsync(f.fileno())
        temp.replace(p)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


class PasswordLogin:
    """Bounded one-use SCRAM challenges and short-lived bearer sessions."""
    def __init__(self,account):
        self.account=account
        self.lock=threading.Lock()
        self.challenges={}
        self.sessions={}
        self.attempts=[]
        self.closed=False

    def purge(self,now):
        self.challenges={k:v for k,v in self.challenges.items() if v[0]>now}
        self.sessions={k:v for k,v in self.sessions.items() if v[0]>now}
        self.attempts=[t for t in self.attempts if now-t<60]

    def begin(self,peer,username,nonce):
        if not isinstance(username,str) or not isinstance(nonce,str) or not NONCE.fullmatch(nonce):
            raise ValueError("Invalid login")
        with self.lock:
            now=time.monotonic()
            self.purge(now)
            if self.closed or len(self.attempts)>=20 or len(self.challenges)>=20:
                raise ValueError("Login temporarily unavailable")
            self.attempts.append(now)
            if username != self.account.username:
                raise ValueError("Invalid login")
            combined=nonce+secrets.token_urlsafe(24)
            first=f"n={username},r={nonce}"
            reply=f"r={combined},s={encode(self.account.salt)},i={ITERATIONS}"
            self.challenges[combined]=(now+30,peer,first,reply)
            return {"server_first":reply}

    def finish(self,peer,combined,proof):
        if not isinstance(combined,str) or not 22<=len(combined)<=144:
            raise ValueError("Invalid login")
        with self.lock:
            now=time.monotonic()
            self.purge(now)
            challenge=self.challenges.pop(combined,None)
            if self.closed or not challenge or challenge[1]!=peer:
                raise ValueError("Invalid or expired login")
            auth_message=(challenge[2]+","+challenge[3]+",c=biws,r="+combined).encode("ascii")
            proof=decode(proof,32)
            signature=mac(self.account.stored_key,auth_message)
            client_key=bytes(a^b for a,b in zip(proof,signature))
            if not hmac.compare_digest(hashlib.sha256(client_key).digest(),self.account.stored_key):
                raise ValueError("Invalid login")
            if len(self.sessions)>=8:
                raise ValueError("Too many sessions; disconnect one or restart server")
            token=secrets.token_urlsafe(32)
            self.sessions[token]=(now+3600,peer)
            return {"token":token,"server_signature":encode(mac(self.account.server_key,auth_message))}

    def authorized(self,peer,token):
        if not isinstance(token,str) or len(token)>128:
            return False
        with self.lock:
            now=time.monotonic()
            session=self.sessions.get(token)
            return bool(not self.closed and session and session[0]>now and session[1]==peer)

    def logout(self,peer,token):
        with self.lock:
            session=self.sessions.get(token)
            if session and session[1]==peer:
                self.sessions.pop(token,None)

    def close(self):
        with self.lock:
            self.closed=True
            self.challenges.clear()
            self.sessions.clear()
