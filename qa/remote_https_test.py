"""Linux CI / local integration: ephemeral trusted TLS and real HTTP exchange."""
import json
from pathlib import Path
import os
import socket
import ssl
import subprocess
import sys
import tempfile
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from amp_connection import REQUEST, parse_status
from remote_auth import Account, load_account, save_account
from remote_gateway import Gateway
from test_remote_auth import client_response
from test_remote_gateway import RemoteTests, exact


def run():
    with tempfile.TemporaryDirectory() as d:
        cert,key,store=[str(Path(d)/n) for n in ("cert.pem","key.pem","login.json")]
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                        "-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1",
                        "-keyout",key,"-out",cert],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        password="Test-only-passphrase"
        saved=Account.create("radio",password,cert,key)
        save_account(saved,store)
        assert password not in Path(store).read_text()
        account=load_account(store)
        assert account==saved
        ctx=ssl.create_default_context(cafile=cert)

        # Real dual worker, real HTTPS listener, and separate raw SPE listeners.
        from unittest.mock import patch
        test=RemoteTests()
        with patch("test_remote_gateway.Gateway",side_effect=lambda **kw:Gateway(account=account,**kw)):
            test.setUp()
        gateway=test.gateway
        def call(path,body=None,token=None):
            headers={}
            if token: headers["Authorization"]="Bearer "+token
            if body is not None: headers["Content-Type"]="application/json"
            req=Request(gateway.url+path,headers=headers,data=None if body is None else json.dumps(body).encode())
            try:
                with urlopen(req,context=ctx,timeout=5) as f: return f.status,json.loads(f.read())
            except HTTPError as err: return err.code,json.loads(err.read())
        try:
            assert gateway.url.startswith("https:")
            assert call("api/v1/auth/mode")== (200,{"password":True})
            assert call("api/v1/status",token=gateway.hub.token)[0]==401
            assert call("api/v1/status")[0]==401
            nonce="abcdefghijklmnopqrstuvwxyz123456"
            status,first=call("api/v1/auth/start",{"username":"radio","nonce":nonce})
            assert status==200
            combined,proof,expected=client_response("radio",password,nonce,first["server_first"])
            status,session=call("api/v1/auth/finish",{"nonce":combined,"proof":proof})
            assert status==200 and session["server_signature"]==expected
            token=session["token"]
            assert call("api/v1/auth/finish",{"nonce":combined,"proof":proof})[0]==401
            status,data=call("api/v1/status",token=token)
            assert status==200 and data["amplifiers"]["A"]["model"]=="2K-FA"
            assert call("api/v1/control",{"target":"A","action":"power","revision":data["revision"]},token)[0]==409
            with socket.create_connection(gateway.raw_addresses["A"],timeout=2) as sock:
                for _ in range(3):
                    sock.sendall(REQUEST+b"\r\n")
                    assert parse_status(exact(sock,75))[0]=="2K-FA"
            assert call("api/v1/auth/logout",{},token)[0]==200
            assert call("api/v1/status",token=token)[0]==401
            # Run the actual browser proof implementation using Web Crypto in Node,
            # with native HTTPS certificate verification, not a mock proof.
            from remote_dashboard import HTML
            functions=HTML[HTML.index("const enc=new TextEncoder();"):HTML.index("async function authMode()")]
            js="""const originalFetch=globalThis.fetch;
globalThis.fetch=(path,options)=>originalFetch(new URL(path,process.env.AMP_TEST_URL),options);
globalThis.window={isSecureContext:true};
globalThis.location={protocol:"https:"};
"""+functions+"""
passwordProof("radio","Test-only-passphrase").then(t=>process.stdout.write(t)).catch(e=>{console.error(e);process.exit(1);});
"""
            node_env=dict(os.environ,NODE_EXTRA_CA_CERTS=cert,AMP_TEST_URL=gateway.url)
            browser_token=subprocess.run(["node","-"],input=js,text=True,capture_output=True,
                                         env=node_env,check=True,timeout=15).stdout
            assert call("api/v1/status",token=browser_token)[0]==200
            assert call("api/v1/auth/logout",{},browser_token)[0]==200
            assert not test.bench.ports["A"].keys
            print("HTTPS password proof, local verifier storage, replay rejection, no token bypass, session revocation and Marcus TCP passed")
        finally:
            test.cleanup_station()


if __name__=="__main__":
    run()
