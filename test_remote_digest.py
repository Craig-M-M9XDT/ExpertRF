import json
from pathlib import Path
import re
import tempfile
import unittest
import urllib.error
import urllib.request
from remote_auth import save_account,load_account
from remote_digest import DigestAccount,DigestLogin,REALM,digest
from remote_gateway import Gateway

USER="radio"
PASSWORD="Test1234"

def proof(challenge, *, password=PASSWORD, uri="/", nc="00000001"):
    nonce=re.search(r'nonce="([^"]+)"',challenge)[1]
    cnonce="test-client-nonce"
    response=digest(f"{digest(f'{USER}:{REALM}:{password}')}:{nonce}:{nc}:{cnonce}:auth:{digest('GET:'+uri)}")
    return f'Digest username="{USER}", realm="{REALM}", algorithm=SHA-256, nonce="{nonce}", uri="{uri}", qop=auth, nc={nc}, cnonce="{cnonce}", response="{response}"'

class DigestTests(unittest.TestCase):
    def test_simple_passwords_and_length_boundaries(self):
        for password in ("1234","1234567890","Abcd","abcdefghij","a1b2","a1b2c3d4e5","A!7?"):
            with self.subTest(password=password):
                login=DigestLogin(DigestAccount.create(USER,password))
                token=login.signin("a",proof(login.challenge("a"),password=password),"GET","/")
                self.assertTrue(login.authorized("a",token))
                login.close()
        for password in ("","123","12345678901","ab\nc","abéc"):
            with self.subTest(password=password):
                with self.assertRaises(ValueError):
                    DigestAccount.create(USER,password)

    def test_existing_long_password_verifier_remains_compatible(self):
        password="Test-only-passphrase"
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"account.json"
            p.write_text(json.dumps({"mode":"digest-sha256","username":USER,
                      "ha1":digest(f"{USER}:{REALM}:{password}")}))
            login=DigestLogin(load_account(p))
            token=login.signin("a",proof(login.challenge("a"),password=password),"GET","/")
            self.assertTrue(login.authorized("a",token))
            login.close()

    def test_store_and_no_password(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"account.json"; a=DigestAccount.create(USER,PASSWORD)
            save_account(a,p)
            self.assertEqual(a,load_account(p))
            self.assertNotIn(PASSWORD,p.read_text())
            self.assertNotIn("pem",p.read_text().lower())
            self.assertIsNone(a.tls_context())
    def test_digest_one_use_and_peer(self):
        login=DigestLogin(DigestAccount.create(USER,PASSWORD))
        p=proof(login.challenge("a"))
        self.assertIsNone(login.signin("b",p,"GET","/"))
        t=login.signin("a",p,"GET","/")
        self.assertTrue(login.authorized("a",t))
        self.assertFalse(login.authorized("b",t))
        self.assertIsNone(login.signin("a",p,"GET","/"))
        for bad in (proof(login.challenge("a"),password="wrong"),proof(login.challenge("a"),uri="/api/v1/status"),"Basic abc"):
            self.assertIsNone(login.signin("a",bad,"GET","/"))
        login.logout("a",t)
        self.assertFalse(login.authorized("a",t))
    def test_real_http_login_and_bearer(self):
        g=Gateway("127.0.0.1",0,account=DigestAccount.create(USER,PASSWORD),lifecycle=True)
        def request(path="",header=None,data=None):
            headers={"Authorization":header} if header else {}
            if data is not None: headers["Content-Type"]="application/json"
            try:
                r=urllib.request.urlopen(urllib.request.Request(g.url+path,headers=headers,data=data),timeout=3)
            except urllib.error.HTTPError as e:
                r=e
            with r: return r.status,r.headers,r.read().decode()
        try:
            status,headers,_=request()
            self.assertEqual(status,401)
            actual=proof(headers["WWW-Authenticate"])
            status,headers,page=request(header=actual)
            self.assertEqual(status,200)
            self.assertEqual(headers["Cache-Control"],"no-store")
            token=re.search(r'let token="([A-Za-z0-9_-]+)"',page)[1]
            self.assertEqual(request(header=actual)[0],401)
            self.assertEqual(request("api/v1/status",g.hub.token)[0],401)
            self.assertEqual(request("api/v1/status","Bearer "+token)[0],503)
            self.assertEqual(request("api/v1/auth/finish",data=b"{}")[0],403)
            self.assertEqual(request("api/v1/auth/logout","Bearer "+token,b"{}")[0],200)
            self.assertEqual(request("api/v1/status","Bearer "+token)[0],401)
        finally: g.close()
