"""Real HTTP login with the shipped browser proof, no secure-context Web Crypto."""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from remote_dashboard import HTML
from remote_digest import DigestAccount
from remote_gateway import Gateway


def main():
    password = "Test-only! passphrase 52"
    username = "radio"
    gateway = Gateway("127.0.0.1", 0, account=DigestAccount.create(username, password))
    try:
        functions = HTML[HTML.index("const enc=new TextEncoder();"):HTML.index("async function hmac256")]
        vectors = ["", "abc", "a"*55, "a"*56, "a"*64, "a"*128, "!"*240, "radio:AmpSuite Remote:Test1234"]
        expected = [sha256(v.encode("ascii")).hexdigest() for v in vectors]
        script = """
const originalFetch = globalThis.fetch;
const c = globalThis.crypto;
Object.defineProperty(globalThis, "crypto", {value:{getRandomValues:c.getRandomValues.bind(c)}});
globalThis.fetch=(path,options)=>{
 if(options.body.includes(process.env.DIGEST_TEST_PASSWORD))throw Error("Password was sent");
 return originalFetch(new URL(path,process.env.DIGEST_TEST_URL),options);
};
""" + functions + """
(async()=>{
 const vectors=JSON.parse(process.env.DIGEST_TEST_VECTORS);
 if(JSON.stringify(vectors.map(sha256Ascii))!==process.env.DIGEST_TEST_EXPECTED)throw Error("SHA-256 vector mismatch");
 let rejected=false;
 try{await digestProof("radio","wrong");}catch(_){rejected=true;}
 if(!rejected)throw Error("Wrong password accepted");
 const token=await digestProof("radio",process.env.DIGEST_TEST_PASSWORD);
 process.stdout.write(token);
})().catch(e=>{console.error(e.message);process.exit(1);});
"""
        env = dict(os.environ, DIGEST_TEST_URL=gateway.url, DIGEST_TEST_PASSWORD=password,
                   DIGEST_TEST_VECTORS=json.dumps(vectors), DIGEST_TEST_EXPECTED=json.dumps(expected,separators=(",",":")))
        result = subprocess.run(["node","-"], input=script, text=True, capture_output=True, env=env, timeout=20, check=True)
        token = result.stdout

        def request(path, authorization=None, data=None):
            headers = {"Authorization": "Bearer "+authorization} if authorization else {}
            if data is not None:
                headers["Content-Type"]="application/json"
            try:
                response = urlopen(Request(gateway.url+path, headers=headers, data=data), timeout=3)
            except HTTPError as exc:
                response=exc
            with response:
                return response.status

        assert request("api/v1/status") == 401
        assert request("api/v1/status", token) == 503  # no station connected, but authenticated
        assert request("api/v1/auth/logout", token, b"{}") == 200
        assert request("api/v1/status", token) == 401
        print("Shipped HTTP form SHA-256 proof: eight reference vectors, wrong password rejected, correct password accepted, bearer revoked.")
    finally:
        gateway.close()


if __name__ == "__main__":
    main()
