"""Certificate-free RFC 7616 SHA-256 login for a trusted LAN/encrypted VPN.

Only the login page uses Digest. API calls use the existing short-lived,
peer-bound bearer session, never a browser ambient credential. HTTP traffic
is NOT encrypted; do not expose the listener on an untrusted network.
"""
from dataclasses import dataclass
import hashlib
import hmac
import re
import secrets
import time

REALM="AmpSuite Remote"
def digest(value):
    return hashlib.sha256(value.encode("ascii")).hexdigest()

@dataclass(frozen=True)
class DigestAccount:
    username: str
    ha1: str
    @classmethod
    def create(cls,username,password):
        from remote_auth import NAME
        if not NAME.fullmatch(username):
            raise ValueError("Username: 1–64 letters, numbers, . _ @ or -")
        if not 4<=len(password)<=10 or any(not 32<=ord(c)<=126 for c in password):
            raise ValueError("Password must be 4–10 characters (letters, numbers or common symbols)")
        return cls(username,digest(f"{username}:{REALM}:{password}"))
    def tls_context(self):
        return None

# Digest syntax used by native browsers/curl. Strict duplicate/size rejection.
PART=re.compile(r'\s*([A-Za-z][A-Za-z0-9_-]*)\s*=\s*(?:"([^"\\\r\n]*)"|([A-Za-z0-9_.-]+))\s*(?:,|$)')
def parse_header(header):
    if not header.startswith("Digest ") or len(header)>4096:
        raise ValueError("Digest required")
    s=header[7:]
    fields={}
    while s:
        m=PART.match(s)
        if not m or m[1].lower() in fields:
            raise ValueError("Invalid digest")
        fields[m[1].lower()]=m[2] if m[2] is not None else m[3]
        s=s[m.end():]
    return fields

class DigestLogin:
    def __init__(self,account):
        from remote_auth import PasswordLogin
        self.session=PasswordLogin(account)
        self.account=account
        self.nonces={}
    def challenge(self,peer):
        with self.session.lock:
            now=time.monotonic()
            self.session.purge(now)
            self.nonces={k:v for k,v in self.nonces.items() if v[0]>now}
            if self.session.closed or len(self.nonces)>=64:
                return None
            nonce=secrets.token_urlsafe(32)
            self.nonces[nonce]=(now+60,peer)
        return f'Digest realm="{REALM}", algorithm=SHA-256, qop="auth", nonce="{nonce}"'
    def signin(self,peer,header,method,uri):
        try:
            f=parse_header(header)
        except ValueError:
            return None
        with self.session.lock:
            now=time.monotonic()
            self.session.purge(now)
            if self.session.closed or len(self.session.attempts)>=20:
                return None
            self.session.attempts.append(now)
            # A successful or wrong attempt consumes its challenge exactly once.
            entry=self.nonces.get(f.get("nonce"))
            if not entry or entry[0]<=now or entry[1]!=peer:
                return None
            self.nonces.pop(f["nonce"],None)
            try:
                if not (f["username"]==self.account.username and f["realm"]==REALM and
                        f["uri"]==uri and f["algorithm"].upper()=="SHA-256" and f["qop"]=="auth" and
                        re.fullmatch(r"[0-9a-fA-F]{8}",f["nc"]) and int(f["nc"],16)>0 and
                        1<=len(f["cnonce"])<=256 and re.fullmatch(r"[0-9a-fA-F]{64}",f["response"])):
                    return None
                ha2=digest(f"{method}:{uri}")
                response=digest(f"{self.account.ha1}:{f['nonce']}:{f['nc']}:{f['cnonce']}:auth:{ha2}")
                if not hmac.compare_digest(response,f["response"].lower()) or len(self.session.sessions)>=8:
                    return None
            except (KeyError,ValueError,UnicodeError):
                return None
            token=secrets.token_urlsafe(32)
            self.session.sessions[token]=(now+3600,peer)
            return token
    def authorized(self,peer,token):
        return self.session.authorized(peer,token)
    def logout(self,peer,token):
        self.session.logout(peer,token)
    def close(self):
        self.session.close()
        self.nonces.clear()
