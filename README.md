# CareBridge frontend

Provider-facing referral coordination UI built with React, TypeScript and Vite. The app consumes the existing FastAPI service; it does not connect to the FHIR server directly and contains no FHIR credentials.

## Run locally

```powershell
npm install
npm run dev
```

By default, Vite proxies `/api` requests to `http://127.0.0.1:8000`. Set `VITE_PROXY_TARGET` in the frontend environment to use a different backend host. The API client also supports `VITE_API_BASE_URL` when the browser should call a same-origin API path or a separately CORS-enabled API origin.

For production, route `/api` through the same-origin reverse proxy or configure the backend to allow the deployed frontend origin. No backend CORS settings were changed.

## API coverage

The UI integrates the available patient, referral, acknowledgement, triage (including rejection), information-received, appointment retrieval and creation, consultation completion, Task history and audit APIs.

`GET /api/referrals/{service_request_id}/appointments` retrieves FHIR Appointments linked through their `basedOn` reference and the matching Encounter status for each appointment. The global appointment overview still shows appointments created during the current browser session because there is no cross-referral appointment-list endpoint. The backend does not expose a global Encounter listing endpoint, so the dashboard marks consultation totals unavailable. Rejection is provided through the existing triage endpoint; no separate rejection route exists.

Patient management uses `GET/POST /api/patients`, `GET/PUT /api/patients/{patient_id}`, and the patient `vitals`, `conditions`, and `medications` read routes. The backend performs FHIR Patient search/create/update and Observation, Condition, MedicationRequest, and MedicationStatement searches. Update retrieves the current Patient first and preserves fields outside the edited demographics.
