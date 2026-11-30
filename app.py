from flask import Flask, request, redirect, jsonify
import requests
import secrets
import hashlib
import base64
import urllib.parse
import time

app = Flask(__name__)

app.secret_key = "ecw-smart-launch-test"

# ==========================================================
# CONFIG
# ==========================================================

CLIENT_ID = "q72Q56_0k_CBRqfUthJJ4GNZz_g9qsIzAMLtlCMvSbY"

AUTHORIZE_URL = (
    "https://staging-oauthserver.eclinicalworks.com/oauth/oauth2/authorize"
)

TOKEN_URL = (
    "https://staging-oauthserver.eclinicalworks.com/oauth/oauth2/token"
)

REDIRECT_URI = (
    "https://emr-launch.vercel.app/callback"
)

SCOPES = "patient/Patient.read"

# ==========================================================
# GLOBAL STORAGE
# ==========================================================

launch_context = {}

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

    patient_id = launch_context.get("patient")

    if patient_id:

        return f"""
        <html>
            <head>
                <title>eCW SMART Launch Demo</title>
            </head>

            <body style="
                font-family:Arial;
                padding:40px;
                max-width:900px;
                margin:auto;
            ">

                <h2>eCW SMART Launch Successful</h2>

                <p>
                <b>Patient Context:</b><br>
                {patient_id}
                </p>

                <br>

                <a href="/patient">
                    <button style="
                        padding:12px 20px;
                        font-size:16px;
                        margin-right:10px;
                        cursor:pointer;
                    ">
                        View Patient Information
                    </button>
                </a>

                <a href="/patient/raw">
                    <button style="
                        padding:12px 20px;
                        font-size:16px;
                        cursor:pointer;
                    ">
                        View Raw Patient JSON
                    </button>
                </a>

            </body>
        </html>
        """

    return """
    <html>
        <body style="
            font-family:Arial;
            padding:40px;
        ">
            <h2>eCW SMART App Ready</h2>
            <p>Launch the application from eClinicalWorks.</p>
        </body>
    </html>
    """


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

    verifier, challenge = generate_pkce()

    state = secrets.token_urlsafe(32)

    launch_context["iss"] = iss
    launch_context["state"] = state
    launch_context["code_verifier"] = verifier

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
        AUTHORIZE_URL
        + "?"
        + urllib.parse.urlencode(auth_params)
    )

    return redirect(auth_url)


# ==========================================================
# CALLBACK
# ==========================================================

@app.route("/callback")
def callback():

    error = request.args.get("error")

    if error:

        return jsonify(
            {
                "error": error,
                "url": request.url
            }
        )

    code = request.args.get("code")

    if not code:
        return "Authorization Code Missing", 400

    payload = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT_URI,
        "client_id": CLIENT_ID,
        "code_verifier": launch_context.get(
            "code_verifier"
        )
    }

    response = requests.post(
        TOKEN_URL,
        data=payload,
        headers={
            "Content-Type":
            "application/x-www-form-urlencoded"
        }
    )

    if response.status_code != 200:

        return (
            f"<h2>Token Request Failed</h2>"
            f"<pre>{response.text}</pre>"
        )

    token_json = response.json()

    launch_context["access_token"] = (
        token_json.get("access_token")
    )

    launch_context["refresh_token"] = (
        token_json.get("refresh_token")
    )

    launch_context["patient"] = (
        token_json.get("patient")
    )

    launch_context["expires_at"] = (
        time.time()
        + token_json.get("expires_in", 3600)
    )

    return redirect("/")


# ==========================================================
# PATIENT VIEW
# ==========================================================

@app.route("/patient")
def patient():

    access_token = launch_context.get(
        "access_token"
    )

    patient_id = launch_context.get(
        "patient"
    )

    if not access_token:
        return "Access Token Missing"

    if not patient_id:
        return "Patient Context Missing"

    patient_url = (
        f"{launch_context['iss']}/Patient/{patient_id}"
    )

    headers = {
        "Authorization":
            f"Bearer {access_token}",
        "Accept":
            "application/fhir+json"
    }

    response = requests.get(
        patient_url,
        headers=headers
    )

    if response.status_code != 200:

        return (
            f"<h2>FHIR Request Failed</h2>"
            f"<pre>{response.text}</pre>"
        )

    patient = response.json()

    first_name = ""
    last_name = ""

    if patient.get("name"):

        first_name = (
            patient["name"][0]
            .get("given", [""])[0]
        )

        last_name = (
            patient["name"][0]
            .get("family", "")
        )

    patient_name = (
        f"{first_name} {last_name}"
    ).strip()

    return f"""
    <html>
        <body style="
            font-family:Arial;
            padding:40px;
            max-width:900px;
            margin:auto;
        ">

            <h2>Patient Information</h2>

            <p>
                <b>Name:</b>
                {patient_name}
            </p>

            <p>
                <b>FHIR ID:</b>
                {patient.get('id')}
            </p>

            <p>
                <b>Gender:</b>
                {patient.get('gender')}
            </p>

            <p>
                <b>Date of Birth:</b>
                {patient.get('birthDate')}
            </p>

            <br>

            <a href="/">
                <button>
                    Back
                </button>
            </a>

        </body>
    </html>
    """


# ==========================================================
# RAW PATIENT JSON
# ==========================================================

@app.route("/patient/raw")
def patient_raw():

    access_token = launch_context.get(
        "access_token"
    )

    patient_id = launch_context.get(
        "patient"
    )

    patient_url = (
        f"{launch_context['iss']}/Patient/{patient_id}"
    )

    headers = {
        "Authorization":
            f"Bearer {access_token}",
        "Accept":
            "application/fhir+json"
    }

    response = requests.get(
        patient_url,
        headers=headers
    )

    return (
        response.text,
        response.status_code,
        {
            "Content-Type":
            "application/json"
        }
    )


# ==========================================================
# DEBUG TOKEN
# ==========================================================

@app.route("/token")
def token():

    return jsonify(
        {
            "patient":
                launch_context.get("patient"),
            "iss":
                launch_context.get("iss"),
            "expires_at":
                launch_context.get("expires_at")
        }
    )


# ==========================================================
# DEBUG
# ==========================================================

@app.route("/debug")
def debug():

    return jsonify(launch_context)


# ==========================================================
# LOGOUT
# ==========================================================

@app.route("/logout")
def logout():

    launch_context.clear()

    return "Launch Context Cleared"


# ==========================================================
# START APP
# ==========================================================

if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False
    )
