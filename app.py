import os
import base64
import hashlib
import secrets

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, JSONResponse
import httpx

app = FastAPI()

PORT = int(os.getenv("PORT", 8000))

SCOPES = (
    "offline_access "
    "patient/AllergyIntolerance.read "
    "patient/CareTeam.read "
    "patient/Device.read "
    "patient/Encounter.read "
    "patient/Immunization.read "
    "patient/Medication.read "
    "patient/MedicationRequest.read "
    "patient/Patient.read "
    "patient/Procedure.read "
    "patient/RelatedPerson.read "
    "patient/Binary.read "
    "patient/Condition.read "
    "patient/DiagnosticReport.read "
    "patient/FamilyMemberHistory.read "
    "patient/Location.read "
    "patient/MedicationAdministration.read "
    "patient/Observation.read "
    "patient/Practitioner.read "
    "patient/Provenance.read "
    "patient/ServiceRequest.read "
    "patient/CarePlan.read "
    "patient/Coverage.read "
    "patient/DocumentReference.read "
    "patient/Goal.read "
    "patient/Media.read "
    "patient/MedicationDispense.read "
    "patient/Organization.read "
    "patient/PractitionerRole.read "
    "patient/QuestionnaireResponse.read "
    "patient/Specimen.read "
    "user/AllergyIntolerance.read "
    "user/CarePlan.read "
    "user/Coverage.read "
    "user/DocumentReference.read "
    "user/Goal.read "
    "user/Media.read "
    "user/MedicationDispense.read "
    "user/Organization.read "
    "user/PractitionerRole.read "
    "user/Questionnaire.read "
    "user/ServiceRequest.read "
    "user/Basic.read "
    "user/CareTeam.read "
    "user/Device.read "
    "user/Encounter.read "
    "user/Immunization.read "
    "user/Medication.read "
    "user/MedicationRequest.read "
    "user/Patient.read "
    "user/Procedure.read "
    "user/QuestionnaireResponse.read "
    "user/Specimen.read "
    "user/Binary.read "
    "user/Condition.read "
    "user/DiagnosticReport.read "
    "user/FamilyMemberHistory.read "
    "user/Location.read "
    "user/MedicationAdministration.read "
    "user/Observation.read "
    "user/Practitioner.read "
    "user/Provenance.read "
    "user/RelatedPerson.read"
)

CLIENT_ID = "j3kCzmXH0u0mzsdaAnuBuF5AjrviDjjsW2W2fcG5D8s"
CLIENT_SECRET = "ZiHu5h5je2btobVqPTDPTZ85dGkOTySId8kqswtSydMJZu-ISKYXXlhe0dAl8LIv"

REDIRECT_URI = "https://gwlxms2q-5000.use.devtunnels.ms//callback"

AUTH_URL = "https://oauthserver.eclinicalworks.com/oauth/oauth2/authorize"
TOKEN_URL = "https://oauthserver.eclinicalworks.com/oauth/oauth2/token"

# Demo only. Use Redis/DB in production.
session_store = {}


def generate_pkce():
    code_verifier = secrets.token_urlsafe(64)

    challenge = hashlib.sha256(
        code_verifier.encode()
    ).digest()

    code_challenge = (
        base64.urlsafe_b64encode(challenge)
        .decode()
        .rstrip("=")
    )

    return code_verifier, code_challenge


@app.get("/")
async def launch(request: Request):
    iss = request.query_params.get("iss")
    launch = request.query_params.get("launch")

    if not iss or not launch:
        return JSONResponse(
            {"error": "Missing iss or launch parameter"},
            status_code=400
        )

    state = secrets.token_hex(16)

    code_verifier, code_challenge = generate_pkce()

    session_store[state] = {
        "iss": iss,
        "code_verifier": code_verifier
    }

    auth_url = (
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

    return RedirectResponse(auth_url)


@app.get("/callback")
async def callback(
    code: str = None,
    state: str = None,
    error: str = None
):
    if error:
        return JSONResponse(
            {"error": error},
            status_code=400
        )

    if not code or not state:
        return JSONResponse(
            {"error": "Missing code or state"},
            status_code=400
        )

    session = session_store.get(state)

    if not session:
        return JSONResponse(
            {"error": "Invalid or expired state"},
            status_code=400
        )

    basic_auth = base64.b64encode(
        f"{CLIENT_ID}:{CLIENT_SECRET}".encode()
    ).decode()

    token_headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Authorization": f"Basic {basic_auth}",
    }

    token_data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT_URI,
        "code_verifier": session["code_verifier"],
    }

    try:
        async with httpx.AsyncClient(timeout=60) as client:

            token_response = await client.post(
                TOKEN_URL,
                data=token_data,
                headers=token_headers
            )

            token_response.raise_for_status()

            token_json = token_response.json()

            access_token = token_json.get("access_token")
            patient = token_json.get("patient")

            patient_data = None

            if access_token and patient:

                patient_response = await client.get(
                    f"{session['iss']}/Patient/{patient}",
                    headers={
                        "Authorization": f"Bearer {access_token}"
                    }
                )

                if patient_response.status_code == 200:
                    patient_data = patient_response.json()

            return {
                "message": "Success",
                "token": token_json,
                "patientData": patient_data
            }

    except Exception as ex:
        return JSONResponse(
            {
                "error": "Token exchange failed",
                "details": str(ex)
            },
            status_code=500
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=PORT,
        reload=True
    )
