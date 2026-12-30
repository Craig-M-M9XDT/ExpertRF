import base64
import hashlib
import hmac
import unittest
from unittest.mock import patch

from remote_auth import Account, PasswordLogin, ITERATIONS


def client_response(username,password,nonce,server_first):
    attrs=dict(v.split("=",1) for v in server_first.split(","))
    message=f"n={username},r={nonce},{server_first},c=biws,r={attrs['r']}".encode()
    salted=hashlib.pbkdf2_hmac("sha256",password.encode(),base64.b64decode(attrs["s"]),int(attrs["i"]))
    client=hmac.digest(salted,b"Client Key","sha256")
    signature=hmac.digest(hashlib.sha256(client).digest(),message,"sha256")
    proof=base64.b64encode(bytes(x^y for x,y in zip(client,signature))).decode()
    server=hmac.digest(hmac.digest(salted,b"Server Key","sha256"),message,"sha256")
    return attrs["r"],proof,base64.b64encode(server).decode()


class LoginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password="Example-local-passphrase"
        cls.account=Account.create("radio",cls.password,"test.crt","test.key")

    def login(self,service,peer="127.0.0.1",pw=None):
        nonce="abcdefghijklmnopqrstuv1234567890"
        start=service.begin(peer,"radio",nonce)["server_first"]
        combined,proof,expected=client_response("radio",pw or self.password,nonce,start)
        return combined,proof,expected

    def test_proof_and_server_signature_replay_rejected(self):
        s=PasswordLogin(self.account)
        c,p,sig=self.login(s)
        res=s.finish("127.0.0.1",c,p)
        self.assertEqual(res["server_signature"],sig)
        self.assertTrue(s.authorized("127.0.0.1",res["token"]))
        self.assertFalse(s.authorized("127.0.0.2",res["token"]))
        with self.assertRaises(ValueError):
            s.finish("127.0.0.1",c,p)
        s.logout("127.0.0.1",res["token"])
        self.assertFalse(s.authorized("127.0.0.1",res["token"]))

    def test_wrong_password_and_closed_server(self):
        s=PasswordLogin(self.account)
        c,p,_=self.login(s,pw="Wrong-local-passphrase")
        with self.assertRaises(ValueError):
            s.finish("127.0.0.1",c,p)
        self.assertFalse(s.sessions)
        c,p,_=self.login(s)
        res=s.finish("127.0.0.1",c,p)
        s.close()
        self.assertFalse(s.authorized("127.0.0.1",res["token"]))

    def test_expiry_rate_limit_and_peer_binding(self):
        s=PasswordLogin(self.account)
        with patch("remote_auth.time.monotonic",return_value=100):
            c,p,_=self.login(s)
        with patch("remote_auth.time.monotonic",return_value=131):
            with self.assertRaises(ValueError):
                s.finish("127.0.0.1",c,p)
        c,p,_=self.login(s)
        with self.assertRaises(ValueError):
            s.finish("127.0.0.2",c,p)
        for i in range(20):
            try:
                s.begin("127.0.0.2","unknown","abcdefghijklmnopqrstuv1234567890")
            except ValueError:
                pass
        with self.assertRaises(ValueError):
            s.begin("127.0.0.1","radio","abcdefghijklmnopqrstuv1234567890")
