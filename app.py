from flask import Flask, request, redirect, session, jsonify
import requests
import secrets
import hashlib
import base64
import urllib.parse
import time

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)

# ==========================================================
# CONFIG
# ==========================================================

CLIENT_ID = "q72Q56_0k_CBRqfUthJJ4GNZz_g9qsIzAMLtlCMvSbY"

AUTHORIZE_URL = (
    "https://staging-oauthserver.ecwcloud.com/oauth/oauth2/authorize"
)

TOKEN_URL = (
    "https://staging-oauthserver.ecwcloud.com/oauth/oauth2/token"
)

# MUST MATCH APP REGISTRATION EXACTLY
REDIRECT_URI = (
    "http://192.168.203.102:5000/callback"
)

SCOPES = (
    "user/Patient.read"
)

# ==========================================================
# PKCE
# ==========================================================

def generate_pkce():

    verifier = secrets.token_urlsafe(64)

    challenge = (
        base64.urlsafe_b64encode(
            hashlib.sha256(
                verifier.encode()
            ).digest()
        )
        .decode()
        .rstrip("=")
    )

    return verifier, challenge


# ==========================================================
# HOME
# ==========================================================

@app.route("/")
def home():

    if request.args.get("iss") and request.args.get("launch"):
        return launch()

    return "eCW SMART App Ready"


# ==========================================================
# SMART LAUNCH
# ==========================================================

@app.route("/launch")
def launch():

    iss = request.args.get("iss")
    launch_token = request.args.get("launch")

    if not iss:
        return "Missing ISS", 400

    if not launch_token:
        return "Missing Launch Parameter", 400

    print("\n===================================")
    print("EMR LAUNCH RECEIVED")
    print("===================================")
    print("ISS:", iss)
    print("LAUNCH:", launch_token)

    verifier, challenge = generate_pkce()

    state = secrets.token_urlsafe(32)

    session["iss"] = iss
    session["state"] = state
    session["code_verifier"] = verifier

    auth_params = {
        "response_type": "code",
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPES,
        "launch": launch_token,
        "aud": iss,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256"
    }

    auth_url = (
        AUTHORIZE_URL +
        "?" +
        urllib.parse.urlencode(auth_params)
    )

    print("\nAUTH URL")
    print(auth_url)

    return redirect(auth_url)


# ==========================================================
# CALLBACK
# ==========================================================

@app.route("/callback")
def callback():

    error = request.args.get("error")

    if error:
        return f"Authorization Error: {error}"

    code = request.args.get("code")

    if not code:
        return "Authorization Code Missing", 400

    returned_state = request.args.get("state")

    if returned_state != session.get("state"):
        return "State Validation Failed", 400

    print("\n===================================")
    print("AUTHORIZATION CODE RECEIVED")
    print("===================================")
    print(code)

    payload = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT_URI,
        "client_id": CLIENT_ID,
        "code_verifier": session["code_verifier"]
    }

    response = requests.post(
        TOKEN_URL,
        data=payload,
        headers={
            "Content-Type":
            "application/x-www-form-urlencoded"
        }
    )

    print("\n===================================")
    print("TOKEN RESPONSE STATUS")
    print("===================================")
    print(response.status_code)

    print("\n===================================")
    print("TOKEN RESPONSE BODY")
    print("===================================")
    print(response.text)

    if response.status_code != 200:

        return (
            f"<h2>Token Request Failed</h2>"
            f"<pre>{response.text}</pre>",
            response.status_code
        )

    token_json = response.json()

    print("\n===================================")
    print("TOKEN JSON")
    print("===================================")
    print(token_json)

    session["access_token"] = (
        token_json.get("access_token")
    )

    session["refresh_token"] = (
        token_json.get("refresh_token")
    )

    session["patient"] = (
        token_json.get("patient")
    )

    session["expires_at"] = (
        time.time()
        + token_json.get("expires_in", 3600)
    )

    return redirect("/patient")


# ==========================================================
# TOKEN VIEW
# ==========================================================

@app.route("/token")
def token():

    return jsonify(
        {
            "access_token":
                session.get("access_token"),

            "refresh_token":
                session.get("refresh_token"),

            "patient":
                session.get("patient"),

            "iss":
                session.get("iss")
        }
    )


# ==========================================================
# PATIENT LOOKUP
# ==========================================================

@app.route("/patient")
def patient():

    patient_id = session.get("patient")

    if not patient_id:

        return jsonify(
            {
                "message":
                "No patient context returned."
            }
        )

    headers = {
        "Authorization":
            f"Bearer {session['access_token']}",
        "Accept":
            "application/fhir+json"
    }

    patient_url = (
        f"{session['iss']}/Patient/{patient_id}"
    )

    print("\nPATIENT URL")
    print(patient_url)

    response = requests.get(
        patient_url,
        headers=headers
    )

    print("\nPATIENT RESPONSE")
    print(response.status_code)
    print(response.text)

    if response.status_code != 200:

        return (
            f"<h2>Patient Request Failed</h2>"
            f"<pre>{response.text}</pre>",
            response.status_code
        )

    patient_resource = response.json()

    return jsonify(patient_resource)


# ==========================================================
# RAW TOKEN TEST
# ==========================================================

@app.route("/debug")
def debug():

    return jsonify(
        {
            "iss":
                session.get("iss"),

            "patient":
                session.get("patient"),

            "access_token":
                session.get("access_token"),

            "state":
                session.get("state")
        }
    )


# ==========================================================
# LOGOUT
# ==========================================================

@app.route("/logout")
def logout():

    session.clear()

    return "Logged Out"


# ==========================================================
# START APP
# ==========================================================

if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=5000,
        debug=True
    )