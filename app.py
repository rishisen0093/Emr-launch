from flask import (
    Flask,
    request,
    redirect,
    jsonify,
    session
)

import requests
import secrets
import hashlib
import base64
import urllib.parse
import os
import logging

# ==========================================================
# APP this is sandbox
# ==========================================================

app = Flask(__name__)

app.secret_key = os.environ.get(
    "FLASK_SECRET",
    "replace-this-in-production"
)

app.config["SESSION_COOKIE_SECURE"] = True
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "None"

# ==========================================================
# LOGGING
# ==========================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)

logger = logging.getLogger(__name__)

# ==========================================================
# CONFIG
# ==========================================================

CLIENT_ID = os.environ.get(
    "CLIENT_ID",
    "nPkoWivWAGEBAPuSEjMk2CGPDy2UNKGm_TnSgBHb71c"
)

AUTHORIZE_URL = os.environ.get(
    "AUTHORIZE_URL",
    "https://oauthserver.eclinicalworks.com/oauth/oauth2/authorize"
)

TOKEN_URL = os.environ.get(
    "TOKEN_URL",
    "https://oauthserver.eclinicalworks.com/oauth/oauth2/token"
)

REDIRECT_URI = os.environ.get(
    "REDIRECT_URI",
    "https://gwlxms2q-5000.use.devtunnels.ms/callback"
)

SCOPES = "patient/Patient.read"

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

    patient_id = session.get("patient")

    if patient_id:

        return f"""
        <html>
            <body style="
                font-family:Arial;
                padding:40px;
                max-width:900px;
                margin:auto;
            ">

                <h2>SMART Launch Successful</h2>

                <p>
                <b>Patient Context:</b><br>
                {patient_id}
                </p>

                <br>

                <a href="/patient">
                    <button
                        style="
                        padding:12px;
                        font-size:16px;
                        ">
                        View Patient Information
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

            <h2>eClinicalWorks SMART App</h2>

            <p>
            Launch this application
            from eClinicalWorks.
            </p>

        </body>
    </html>
    """

# ==========================================================
# LAUNCH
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

    session["iss"] = iss
    session["state"] = state
    session["code_verifier"] = verifier

    logger.info(
        "EMR Launch received"
    )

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
        + urllib.parse.urlencode(
            auth_params
        )
    )

    return redirect(auth_url)

# ==========================================================
# CALLBACK
# ==========================================================

@app.route("/callback")
def callback():

    error = request.args.get(
        "error"
    )

    if error:

        return f"""
        <html>
        <body style="
            font-family:Arial;
            padding:40px;
            color:#b00020;
        ">

            <h2>
            OAuth Authorization Failed
            </h2>

            <p>
            <b>Error:</b>
            {error}
            </p>

            <p>
            <b>Description:</b>
            {request.args.get(
                'error_description',
                'Not Provided'
            )}
            </p>

            <pre>
{request.url}
            </pre>

        </body>
        </html>
        """, 400

    code = request.args.get("code")

    if not code:

        return (
            "Authorization Code Missing",
            400
        )

    returned_state = request.args.get(
        "state"
    )

    stored_state = session.get(
        "state"
    )

    if returned_state != stored_state:

        return f"""
        <html>
        <body style="
            font-family:Arial;
            padding:40px;
        ">

            <h2>
            State Validation Failed
            </h2>

            <pre>
Expected:
{stored_state}

Received:
{returned_state}
            </pre>

        </body>
        </html>
        """, 400

    payload = {
        "grant_type":
            "authorization_code",

        "code":
            code,

        "redirect_uri":
            REDIRECT_URI,

        "client_id":
            CLIENT_ID,

        "code_verifier":
            session.get(
                "code_verifier"
            )
    }

    try:

        response = requests.post(
            TOKEN_URL,
            data=payload,
            headers={
                "Content-Type":
                "application/x-www-form-urlencoded"
            },
            timeout=30
        )

    except requests.exceptions.Timeout:

        return (
            "Token Request Timed Out",
            504
        )

    except Exception as ex:

        return f"""
        <h2>
        Token Request Failed
        </h2>

        <pre>
{str(ex)}
        </pre>
        """, 500

    if response.status_code != 200:

        try:
            body = response.json()
        except Exception:
            body = response.text

        return f"""
        <html>
        <body style="
            font-family:Arial;
            padding:40px;
            color:#b00020;
        ">

            <h2>
            Token Exchange Failed
            </h2>

            <p>
            Status:
            {response.status_code}
            </p>

            <pre>
{body}
            </pre>

        </body>
        </html>
        """, response.status_code

    token_json = response.json()

    access_token = token_json.get(
        "access_token"
    )

    if not access_token:

        return f"""
        <h2>
        Access Token Missing
        </h2>

        <pre>
{token_json}
        </pre>
        """, 500

    session["access_token"] = access_token

    session["patient"] = (
        token_json.get(
            "patient"
        )
    )

    session["expires_in"] = (
        token_json.get(
            "expires_in"
        )
    )

    return redirect("/")

# ==========================================================
# PATIENT
# ==========================================================

@app.route("/patient")
def patient():

    access_token = session.get(
        "access_token"
    )

    patient_id = session.get(
        "patient"
    )

    iss = session.get("iss")

    if not access_token:
        return "Access Token Missing", 400

    if not patient_id:
        return "Patient Context Missing", 400

    patient_url = (
        f"{iss}/Patient/{patient_id}"
    )

    try:

        response = requests.get(
            patient_url,
            headers={
                "Authorization":
                    f"Bearer {access_token}",
                "Accept":
                    "application/fhir+json"
            },
            timeout=30
        )

    except requests.exceptions.Timeout:

        return (
            "FHIR Request Timed Out",
            504
        )

    except Exception as ex:

        return f"""
        <h2>
        FHIR Request Failed
        </h2>

        <pre>
{str(ex)}
        </pre>
        """, 500

    if response.status_code != 200:

        return f"""
        <h2>
        FHIR Request Failed
        </h2>

        <pre>
{response.text}
        </pre>
        """, response.status_code

    patient = response.json()

    name = ""

    if patient.get("name"):

        first = (
            patient["name"][0]
            .get("given", [""])[0]
        )

        last = (
            patient["name"][0]
            .get("family", "")
        )

        name = (
            f"{first} {last}"
        ).strip()

    return f"""
    <html>
    <body style="
        font-family:Arial;
        padding:40px;
    ">

        <h2>
        Patient Information
        </h2>

        <p>
        <b>Name:</b>
        {name}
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
        <b>Birth Date:</b>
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
# HEALTH
# ==========================================================

@app.route("/health")
def health():

    return jsonify(
        {
            "status":
                "healthy"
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
# VERCEL ENTRY
# ==========================================================

if __name__ == "__main__":
    app.run()
