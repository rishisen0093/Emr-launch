import secrets
import hashlib
import base64

import requests
from flask import Flask, request, redirect, jsonify

app = Flask(__name__)

CLIENT_ID = "j3kCzmXH0u0mzsdaAnuBuF5AjrviDjjsW2W2fcG5D8s"
CLIENT_SECRET = "ZiHu5h5je2btobVqPTDPTZ85dGkOTySId8kqswtSydMJZu-ISKYXXlhe0dAl8LIv"

AUTH_URL = "https://staging-oauthserver.ecwcloud.com/oauth/oauth2/authorize"
TOKEN_URL = "https://staging-oauthserver.ecwcloud.com/oauth/oauth2/token"

REDIRECT_URI = "http://localhost:5000/callback"

SCOPES = (
    "launch "
    "user/Patient.read "
    "user/Encounter.read "
    "online_access"
)

# Simple memory store
state_store = {}


def generate_pkce():
    code_verifier = secrets.token_urlsafe(64)

    digest = hashlib.sha256(
        code_verifier.encode("utf-8")
    ).digest()

    code_challenge = (
        base64.urlsafe_b64encode(digest)
        .decode("utf-8")
        .replace("=", "")
    )

    return code_verifier, code_challenge


@app.route("/")
def launch():

    iss = request.args.get("iss")
    launch = request.args.get("launch")

    if not iss or not launch:
        return jsonify({
            "error": "Missing iss or launch parameter"
        }), 400

    state = secrets.token_hex(16)

    code_verifier, code_challenge = generate_pkce()

    state_store[state] = {
        "iss": iss,
        "code_verifier": code_verifier
    }

    authorization_url = (
        f"{AUTH_URL}"
        f"?response_type=code"
        f"&client_id={CLIENT_ID}"
        f"&redirect_uri={REDIRECT_URI}"
        f"&scope={SCOPES}"
        f"&state={state}"
        f"&aud={iss}"
        f"&launch={launch}"
        f"&code_challenge={code_challenge}"
        f"&code_challenge_method=S256"
    )

    return redirect(authorization_url)


@app.route("/callback")
def callback():

    error = request.args.get("error")

    if error:
        return jsonify({
            "error": error,
            "description": request.args.get(
                "error_description"
            )
        }), 400

    code = request.args.get("code")
    state = request.args.get("state")

    if not code:
        return jsonify({
            "error": "Missing authorization code"
        }), 400

    if state not in state_store:
        return jsonify({
            "error": "Invalid state"
        }), 400

    session = state_store[state]

    basic_auth = base64.b64encode(
        f"{CLIENT_ID}:{CLIENT_SECRET}".encode()
    ).decode()

    headers = {
        "Authorization": f"Basic {basic_auth}",
        "Content-Type":
            "application/x-www-form-urlencoded"
    }

    token_data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT_URI,
        "code_verifier": session["code_verifier"]
    }

    token_response = requests.post(
        TOKEN_URL,
        data=token_data,
        headers=headers,
        timeout=30
    )

    if token_response.status_code != 200:
        return jsonify({
            "error": "Token exchange failed",
            "details": token_response.text
        }), 400

    token_json = token_response.json()

    access_token = token_json.get("access_token")
    patient_id = token_json.get("patient")

    patient_resource = None

    if access_token and patient_id:

        patient_response = requests.get(
            f"{session['iss']}/Patient/{patient_id}",
            headers={
                "Authorization":
                    f"Bearer {access_token}"
            },
            timeout=30
        )

        if patient_response.status_code == 200:
            patient_resource = patient_response.json()

    return jsonify({
        "success": True,
        "patient": patient_id,
        "token_response": token_json,
        "patient_resource": patient_resource
    })


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=True
    )
