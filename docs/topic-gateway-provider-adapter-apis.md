# Gateway Provider Adapter APIs: Twilio, Exotel, Plivo, Telnyx, Vonage, WhatsApp Cloud

**Research checked:** 2026-12-17
**Target:** Python, FastAPI, Postgres; one owner in India (`Asia/Kolkata`); free-only, no card; every adapter sends a reminder to the owner's own verified number by call or message and reports the outcome.
**Scope:** Exact request/response, status, signature, idempotency, error and trial facts per provider. Companion to [topic-provider-agnostic-calling-and-messaging-layer.md](topic-provider-agnostic-calling-and-messaging-layer.md), which covers Pipecat media, consent and legal caveats; those are not repeated here.
**Second pass:** section 10 re-checks every open item on 2026-12-17. Where section 10 differs from sections 2-7, section 10 wins.
**Evidence rule:** Only first-party provider docs, API references and first-party SDK source (Twilio Python, Telnyx Python). Provider support-center articles are labeled "support center". Anything I could not read from such a source says "not documented in the sources I read". Every citation was checked 2026-12-17 and paraphrased. Numbers shown are placeholders (+910000000000, `<TOKEN>`).

## 1. Executive summary

1. Five of six providers can carry the text to be spoken or sent in the create request or an immediate follow-up: Twilio (`Twiml` param), Vonage (inline `ncco` with a `talk` action), Telnyx (create call, then a separate `speak` command), WhatsApp (text or template body). Plivo needs an `answer_url` that returns XML. Exotel's outbound connect API has no text parameter; it needs a pre-built flow/URL.
2. Only Telnyx has a documented idempotency key on call creation (`command_id`). Twilio, Plivo, Exotel, Vonage and Meta document none in the pages I read, so the gateway must keep its own attempt id and not blind-retry.
3. Signatures differ in all six: Twilio HMAC-SHA1 header; Plivo HMAC-SHA256 V3 with nonce; Telnyx Ed25519 with a 5-minute window (SDK source); Vonage HS256 JWT; Meta HMAC-SHA256 `X-Hub-Signature-256`; Exotel documents no signature at all, only HTTPS and source-IP checks.
4. A 2xx from create means "accepted" everywhere. Final outcome arrives by callback (or polling); Exotel and Vonage tell you to poll as fallback or to expect retries and duplicates.
5. No-card, own-number-only is documented for Twilio (no card, verified recipients only, signup country only), Plivo ($10, no card), Telnyx ($5, one verified number; card requirement unstated), Vonage (EUR 2, 5 destinations; card unstated), Meta (test number). Exotel needs business KYC before numbers or going live. India origination rules (Twilio non-Indian caller ID; Plivo India number KYC) remain the main blockers.
6. Recommendation for plug-and-play: one `DeliveryProvider` contract with explicit capabilities (`speaks_text`, `idempotent_create`, `signed_webhooks`, `terminal_statuses`), and per-provider adapters behind it (see section 9).

## 2. Twilio (Voice)

**1. Create call.** `POST https://api.twilio.com/2010-04-01/Accounts/{AccountSid}/Calls.json`, form-urlencoded. Required: `To`, `From` (a Twilio number or verified caller ID), and one of `Url`, `Twiml`, `ApplicationSid`. Optional: `StatusCallback`, `StatusCallbackMethod`, `StatusCallbackEvent`, `Timeout` (default 60, max 600), `MachineDetection`. Response: `sid` (CA + 32 hex) and `status`. Auth is HTTP Basic (Account SID or API key SID plus secret); the call page shows these only in its samples. [Twilio Call resource](https://www.twilio.com/docs/voice/api/call-resource) (checked 2026-12-17)

```
POST /2010-04-01/Accounts/ACxxxx/Calls.json
To=+910000000000&From=+10000000000&Twiml=<Response><Say>Reminder</Say></Response>&StatusCallback=https://example.test/cb&StatusCallbackEvent=completed
```

**2. Arbitrary text.** Yes: `Twiml` carries inline TwiML (max 4000 chars) and wins over `Url` if both are sent. `<Say>` takes `voice` and `language`; the text limit depends on the TTS engine and is on a separate TTS page I did not read. [Call resource](https://www.twilio.com/docs/voice/api/call-resource) · [TwiML Say](https://www.twilio.com/docs/voice/twiml/say) (checked 2026-12-17)

**3. Statuses and callbacks.** Values: `queued`, `ringing`, `in-progress`, `completed`, `busy`, `failed`, `no-answer`, `canceled`. The TwiML overview names `completed`, `busy`, `failed`, `no-answer`, `canceled` as end states. Without `StatusCallbackEvent`, only `completed` is sent; selectable events are `initiated`, `ringing`, `answered`, `completed`. [Call resource](https://www.twilio.com/docs/voice/api/call-resource) · [TwiML overview](https://www.twilio.com/docs/voice/twiml) (checked 2026-12-17)

**4. Signature.** Header `X-Twilio-Signature`; HMAC-SHA1, base64, keyed with the Auth Token, over the full URL plus POST params sorted by name and appended as name+value. JSON bodies get a `bodySHA256` query param. No timestamp or nonce is documented, and the Python SDK validator checks none. [Twilio security](https://www.twilio.com/docs/usage/security) · [twilio-python request_validator.py](https://github.com/twilio/twilio-python/blob/main/twilio/request_validator.py) (checked 2026-12-17)

**5. Idempotency.** Not documented in the pages I read.

**6. Errors.** Documented statuses: 429 (concurrency limit hit), 500, 503 ("try again later", no backoff schedule); error body has `status`, `message`, optional `code` and `more_info`. No numeric rate limit and no permanent-vs-retryable table on that page. [Twilio response codes](https://www.twilio.com/docs/usage/twilios-response) (checked 2026-12-17)

**7. Trial / KYC.** No card at signup; calls and messages go only to verified recipients (up to 5, the signup number is auto-verified); allowance includes 75 voice minutes; 30-day expiry; voice limited to the signup country; own message content in messaging needs an upgrade. [Twilio free trial](https://www.twilio.com/docs/usage/tutorials/how-to-use-your-free-trial-account) (checked 2026-12-17)

**8. Blockers.** Twilio says calls to India can only originate from non-Indian numbers, and calls need consent or can be treated as unsolicited commercial. Whether a trial number's origin plus the signup-country rule permits an India-to-India reminder is not documented in the sources I read. [Twilio India voice guidelines](https://www.twilio.com/en-us/guidelines/in/voice) (checked 2026-12-17). The existing note flags the same conflict (agree).

## 3. Exotel (India voice)

**1. Create call.** `POST https://api.in.exotel.com/v1/Accounts/{account_sid}/Calls/connect` for India (Mumbai) accounts; the default (Singapore) host is `api.exotel.com`. HTTP Basic: API key as user, API token as password. Form-encoded body. Required: `From` (E.164 or SIP URI, dialed first), `To`, `CallerId` (your ExoPhone). Optional: `TimeLimit`, `TimeOut`, `StatusCallback`, `StatusCallbackEvents`, `StatusCallbackContentType`, `CustomField`, `MachineDetection`, `StreamUrl`. Response JSON `Call` object with `Sid` and `Status`. A 200 means accepted, not delivered. [Exotel authentication](https://developer.exotel.com/docs/references/authentication.md) · [Connect two numbers](https://developer.exotel.com/docs/voice-v1/api-reference/connect-two-numbers.md) (checked 2026-12-17)

```
POST https://api.in.exotel.com/v1/Accounts/<SID>/Calls/connect   (Basic <KEY>:<TOKEN>)
From=+910000000000&To=+910000000001&CallerId=<EXOPHONE>&StatusCallback=https://example.test/cb
```

**2. Arbitrary text.** Not documented for this API: the connect page lists no TTS parameter. Spoken audio comes from a pre-built flow (the "outgoing call to a flow" variant uses `Url=http://my.exotel.com/{sid}/exoml/start_voice/{app_id}`) or audio URLs. The ExoML `<Say>` page shows it only inside `<Gather>` and in the Legs API, which accepts inline ExoML as a JSON `exoml` field; whether that works for a reminder call was not verified. [Outgoing call to flow](https://developer.exotel.com/docs/voice-v1/api-reference/outgoing-call-to-flow.md) · [ExoML Say](https://developer.exotel.com/docs/exoml/verbs/say.md) (checked 2026-12-17)

**3. Statuses and callbacks.** Create/poll statuses: `queued`, `in-progress`, `completed`, `failed`, `busy`, `no-answer`. Callback `Status` terminal values: `completed`, `failed`, `busy`, `no-answer`; with `StatusCallbackEvents` the `EventType` is `terminal` or `answered`; leg `AnsweredBy` is `Human`, `Machine`, `NotSure` or `NA`. Machine detection needs `AsyncAmd=true` plus a callback URL or the request gets 400. [Status callback](https://developer.exotel.com/docs/voice-v1/api-reference/status-callback.md) · [Webhooks reference](https://developer.exotel.com/docs/references/webhooks) (checked 2026-12-17)

**4. Signature.** No signature or token header is documented. Guidance is HTTPS, source-IP allow-listing (list from support, not published), payload validation, and dedupe by `CallSid`. Agrees with the existing note. [Exotel authentication](https://developer.exotel.com/docs/references/authentication.md) (checked 2026-12-17)

**5. Idempotency.** Not documented in the sources I read (the docs index has no idempotency page). [Exotel llms.txt index](https://developer.exotel.com/llms.txt) (checked 2026-12-17)

**6. Errors and limits.** 400 bad parameter, 401 auth, 403 permissions or IP allowlist, 404, 429 rate limited, 500. Limit is 200 requests per minute per account for Voice v1/v2 and for SMS. Documented retry: on 429 use exponential backoff from 1 s, doubling, up to 5 retries; on 500 retry after a short delay. Callback endpoint must return 200 within 15 s; Exotel retries up to 2 times on timeout or non-2xx. [Exotel API FAQs](https://developer.exotel.com/docs/faqs/api-faqs.md) · [Webhooks reference](https://developer.exotel.com/docs/references/webhooks) (checked 2026-12-17)

**7. Trial / KYC.** The KYC page says you can test with trial credits (amount not stated) but KYC is needed before going live with voice or messaging, and ExoPhones cannot be bought before approval. Its document tables cover businesses only; whether an individual may complete KYC is not stated. [Exotel KYC](https://developer.exotel.com/docs/getting-started/kyc-verification) (checked 2026-12-17)

**8. Blockers.** Business KYC for numbers is the main blocker for a personal user. Plus the missing signature scheme (existing note keeps Exotel disabled under a strict signed-webhook policy; agree).

### Exotel WhatsApp (adjacent)
`POST https://api.exotel.com/v2/accounts/<sid>/messages`, Basic auth, JSON `from`, `to`, `content`, optional `status_callback`; HTTP 202 with `response.whatsapp.messages[].data.sid`; 402 means plan limit exceeded. Callback statuses `sent`, `delivered`, `seen`, error. Not a separate free path (needs an Exotel WhatsApp-enabled number). [Exotel send message](https://developer.exotel.com/docs/whatsapp-api/api-reference/send-message.md) (checked 2026-12-17)

## 4. Plivo (Voice)

**1. Create call.** `POST https://api.plivo.com/v1/Account/{auth_id}/Call/`, HTTP Basic (Auth ID, Auth Token), JSON body. Required: `from`, `to` (number or SIP URI; multiple separated by `<`, max 1000), `answer_url`. Optional: `answer_method`, `ring_url`, `hangup_url`, `fallback_url`, `time_limit`, `ring_timeout`, `machine_detection`, `machine_detection_url`. Response: `message` ("call fired"), `request_uuid`, `api_id`. A pending request can be cancelled via `DELETE .../Request/{request_uuid}/`. [Plivo Voice API overview](https://www.plivo.com/docs/voice/api/overview) · [Make a call](https://www.plivo.com/docs/voice/api/call/make-a-call) · [Calls](https://www.plivo.com/docs/voice/api/calls) (checked 2026-12-17)

```
POST https://api.plivo.com/v1/Account/<AUTH_ID>/Call/  (Basic)
{"from":"+910000000000","to":"+910000000001","answer_url":"https://example.test/answer","hangup_url":"https://example.test/hangup"}
```

**2. Arbitrary text.** Only through XML. Inline XML is not allowed; `answer_url` must return Plivo XML. `<Speak>` has `voice` (`WOMAN`/`MAN`), `language`, `loop`; its table has no `en-IN` or `hi-IN`, and no text length limit is stated. [Make a call](https://www.plivo.com/docs/voice/api/call/make-a-call) · [Plivo Speak](https://www.plivo.com/docs/voice/xml/speak) (checked 2026-12-17)

**3. Statuses and callbacks.** Per the Calls page: ring callback `CallStatus` is `ringing`, answer is `in-progress`, hangup is `completed`; SIP auth failures give `failed` or `timeout`; use `hangup_cause_name` for the outcome. A full status list and the list of terminal statuses are not documented in the pages I read (the callbacks page defers them). URLs: `answer_url`, `ring_url`, `hangup_url`, `fallback_url`, each with a `_method`. [Calls](https://www.plivo.com/docs/voice/api/calls) · [Voice callbacks](https://www.plivo.com/docs/voice/concepts/callbacks) (checked 2026-12-17)

**4. Signature.** Headers `X-Plivo-Signature-V3`, `X-Plivo-Signature-Ma-V3`, `X-Plivo-Signature-V3-Nonce`. HMAC-SHA256, base64, keyed with the Auth Token; signs the full URL plus sorted POST params, with the nonce appended after a dot. The nonce is described as replay protection, but no expiry or reject rule is given. V2 is deprecated. [Plivo signature validation](https://www.plivo.com/docs/voice/concepts/signature-validation) (checked 2026-12-17)

**5. Idempotency.** Not documented for call creation.

**6. Errors and limits.** 400 bad params, 401, 403 (causes include unverified account or India calling not enabled), 404, 405, 429, 500. For 429 use exponential backoff; for 500 retry after a few seconds. Limit cited: 300 requests per 5 seconds plus a CPS cap; the pricing page lists 2 RPS and 50 concurrent calls for pay-as-you-go. Callback retries: default one retry, configurable via URL fragments (`rc` 0-5, `rt`, `ct`, `tt`), Plivo retries when it does not get HTTP 200; no backoff schedule is given. [Voice API overview](https://www.plivo.com/docs/voice/api/overview) · [Callback configurations](https://www.plivo.com/docs/voice/concepts/callback-configurations) · [Plivo pricing](https://www.plivo.com/pricing/) (checked 2026-12-17)

**7. Trial / KYC.** Pricing page advertises $10 free credits with no card; trial restrictions (verified destinations) were not on the pages I read. For calls from an India number, the `from` number must be rented on the account with an accepted compliance application, otherwise HTTP 400. [Plivo pricing](https://www.plivo.com/pricing/) · [Calls](https://www.plivo.com/docs/voice/api/calls) (checked 2026-12-17). KYC and India data-region detail: see the existing note (no change).

**8. Blockers.** India number needs business KYC (existing note); without it only non-India caller IDs are possible and whether the trial reaches +91 was not documented in the pages I read.

Plivo SMS (adjacent): `POST https://api.plivo.com/v1/Account/{auth_id}/Message/` with `src`, `dst`, `text`, `url`; HTTP 202 with `message_uuid`; India DLT fields (`dlt_entity_id`, `dlt_template_id`, `dlt_template_category`) are required for India-configured accounts. [Plivo send message](https://www.plivo.com/docs/sms/api/message/send-a-message) (checked 2026-12-17)

## 5. Telnyx (Voice)

**1. Create call.** `POST https://api.telnyx.com/v2/calls`, `Authorization: Bearer <API_KEY>`, `application/json`. Required: `connection_id` (Call Control App id), `to`, `from`. Optional: `webhook_url`, `answering_machine_detection`, `timeout_secs` (default 30, range 5-600), `client_state` (base64 echoed in webhooks), `command_id`, `audio_url`. Response `data`: `call_control_id`, `call_leg_id`, `call_session_id`, `is_alive` (false, since dialing is asynchronous). A regional host `api.telnyx.eu` exists and limits are counted per region. [Telnyx Dial](https://developers.telnyx.com/api-reference/call-commands/dial) · [Telnyx rate limiting](https://developers.telnyx.com/docs/development/api-fundamentals/reliability/rate-limiting.md) (checked 2026-12-17)

```
POST https://api.telnyx.com/v2/calls
{"connection_id":"<APP_ID>","to":"+910000000000","from":"+10000000000","command_id":"attempt-123","webhook_url":"https://example.test/tx"}
```

**2. Arbitrary text.** Not in the dial request. After the call is answered, `POST /v2/calls/{call_control_id}/actions/speak` with required `payload` (text or SSML, max 3000 characters) and `voice`. `audio_url` on dial plays a prerecorded file instead. This makes the Telnyx adapter two-step and driven by the `call.answered` webhook. [Telnyx Speak](https://developers.telnyx.com/api-reference/call-commands/speak-text) (checked 2026-12-17)

**3. Statuses and callbacks.** Webhook events: `call.initiated`, `call.answered`, `call.hangup`, `call.bridged`, `call.speak.started/ended`, AMD events `call.machine.detection.ended` and `call.machine.greeting.ended`, among others. `call.ringing`, hangup cause values and the terminal event are not documented on the pages I read (`call.hangup` is the evident end event, but the pages say nothing explicit). Callback URL is the app's webhook URL or `webhook_url` per call, plus a failover URL. [Telnyx voice webhooks](https://developers.telnyx.com/docs/voice/programmable-voice/voice-api-webhooks) (checked 2026-12-17)

**4. Signature.** Headers `Telnyx-Signature-Ed25519` and `Telnyx-Timestamp`; Ed25519 over the raw body; public key from the portal. The Python SDK verifies the string timestamp, a pipe, then raw body, and rejects timestamps more than 300 seconds off. The docs page itself gives no tolerance value. [Telnyx receiving webhooks](https://developers.telnyx.com/docs/development/api-fundamentals/webhooks/receiving-webhooks) · [telnyx-python webhook_verification.py](https://raw.githubusercontent.com/team-telnyx/telnyx-python/master/src/telnyx/lib/webhook_verification.py) (checked 2026-12-17)

**5. Idempotency.** Yes: `command_id` on Dial; later Dial commands with the same id are ignored, so retries do not duplicate calls. The same field exists on `speak` (scoped to one `call_control_id`). Webhooks: dedupe by event `id`. [Telnyx Dial](https://developers.telnyx.com/api-reference/call-commands/dial) · [Telnyx Speak](https://developers.telnyx.com/api-reference/call-commands/speak-text) (checked 2026-12-17)

**6. Errors and limits.** Webhook delivery retries on 408, 429 and 5xx, not on other 4xx; 3xx followed up to 3 times. API 429 carries `retry-after` and `x-ratelimit-*` headers; honor them, otherwise bounded backoff with jitter. Dial-specific codes: 10002 invalid phone number, 10016 not E.164, 40001 destination non-routable, 90103 dials-per-second exceeded, 10011 too many requests. The page does not label codes as retryable or permanent; reasonable inference: 10002, 10016, 40001 are permanent, 10011, 90103 transient. No fixed numeric rate limits are published on the pages I read. [Telnyx voice webhooks](https://developers.telnyx.com/docs/voice/programmable-voice/voice-api-webhooks) · [Telnyx API errors](https://developers.telnyx.com/docs/development/api-fundamentals/api-errors.md) · [rate limiting](https://developers.telnyx.com/docs/development/api-fundamentals/reliability/rate-limiting.md) (checked 2026-12-17)

**7. Trial / KYC.** $5 testing credit; 1 verified number at a time; 2 concurrent outbound calls; 10 minutes per call; 10 outbound calls per hour and 100 per day; payment methods limited to credit cards; whether a card is needed to start is not stated. KYC not mentioned on that page. [Telnyx trial](https://developers.telnyx.com/docs/account-setup/levels-and-capabilities/trial) (checked 2026-12-17)

**8. Blockers.** The trial page says nothing about India destination calls or India numbers; unverified. No-card signup unconfirmed.

## 6. Vonage (Voice API)

**1. Create call.** `POST https://api.nexmo.com/v1/calls/`, `Authorization: Bearer <JWT>` (application JWT), JSON. Body: `to` (array of `{type:"phone", number}`), `from`, `ncco` (array), `event_url` (array; required unless set on the application), `event_method`, `machine_detection`, `length_timer` (1-86400), `ringing_timer` (1-120, default 60). Response 201: `uuid`, `status`, `direction`, `conversation_uuid`. Regional hosts exist but the page only points to a Regions guide that I did not read. [Vonage Voice API reference](https://developer.vonage.com/en/api/voice) (checked 2026-12-17)

```
POST https://api.nexmo.com/v1/calls/
{"to":[{"type":"phone","number":"910000000000"}],"from":{"type":"phone","number":"10000000000"},"ncco":[{"action":"talk","text":"Reminder"}],"event_url":["https://example.test/ev"]}
```

**2. Arbitrary text.** Yes: inline NCCO `talk` action; `text` required, up to 1500 characters excluding SSML; `language` BCP-47 (default `en-US`), `style`, `bargeIn`, `loop`. Hindi / en-IN support is not on the NCCO page. [Vonage NCCO reference](https://developer.vonage.com/en/voice/voice-api/ncco-reference) (checked 2026-12-17)

**3. Statuses and callbacks.** Event statuses: `started`, `ringing`, `answered`, `busy`, `cancelled`, `unanswered`, `rejected`, `failed`, `timeout`, `completed`, plus `reconnecting`, `disconnected`, `human`/`machine` (separate AMD event, which uses `call_uuid`), `record`, `input`, `transfer`. The page does not label terminal statuses; the call-flow page lists the normal sequence as `started`, `ringing`, `answered`, `completed`. Inferred terminal set: `completed`, `busy`, `cancelled`, `unanswered`, `rejected`, `failed`, `timeout`. `failed` and `rejected` carry `detail`; throttled NCCO connects yield `rejected` with `detail` throttled. [Vonage webhook reference](https://developer.vonage.com/en/voice/voice-api/webhook-reference) · [call flow](https://developer.vonage.com/en/voice/voice-api/concepts/call-flow) · [CPS limit](https://developer.vonage.com/en/voice/voice-api/concepts/cps-limit) (checked 2026-12-17)

**4. Signature.** JWT in the `Authorization` header, signed HS256 with the account's signature secret (the `api_key` claim picks the secret). Claims: `iat` (Unix seconds), `jti` (unique id), `iss` = Vonage, optional `application_id`, and `payload_hash` (SHA-256 of body, optional check). The page says signing defends against replay but gives no window; checking `iat` and storing `jti` is my inference, not documented. Enabled by default for new Voice apps; older apps must turn on "Use signed webhooks". [Vonage webhooks guide](https://developer.vonage.com/en/getting-started/concepts/webhooks) (checked 2026-12-17)

**5. Idempotency.** Not documented in the pages I read.

**6. Errors and limits.** Default 3 outbound calls per second per primary account; over it, `POST /calls` returns 429 (and the troubleshooting page also cites 15 REST requests per second). Vonage says not to rely on retrying rejected calls; if you retry, add 50-500 ms jitter. Event delivery retries when no ack or on 429, 502, 503, 504; webhooks guide says any non-2xx is retried. The two Vonage pages disagree on webhook timeouts and retry count (webhooks guide: connect 1 s, socket 10 s for events, retry once; troubleshooting: answer URL 3 s connect, 5 s NCCO, retry twice); treat as unresolved. No documented list of permanent create-call errors in the pages I read. [CPS limit](https://developer.vonage.com/en/voice/voice-api/concepts/cps-limit) · [Troubleshooting](https://developer.vonage.com/en/voice/voice-api/guides/troubleshooting) · [webhook reference](https://developer.vonage.com/en/voice/voice-api/webhook-reference) · [webhooks guide](https://developer.vonage.com/en/getting-started/concepts/webhooks) (checked 2026-12-17)

**7. Trial / KYC.** Trial gives EUR 2 credit; voice and SMS reach only the registered number plus up to 4 verified test numbers; trial credit cannot buy virtual numbers (Vonage support center). Dashboard docs describe DEMO mode with up to 10 destinations for messaging; the two statements differ, and card requirement is not stated in either. [Vonage trial limits (support center)](https://api.support.vonage.com/hc/en-us/articles/212554438-What-are-the-limitations-of-a-trial-account) · [Vonage dashboard management](https://developer.vonage.com/en/account/guides/dashboard-management) (checked 2026-12-17)

**8. Blockers.** A caller ID is mandatory; local-origin caller IDs for a destination country can be rejected; Vonage's support center recommends an international or non-destination-country CLI, and India is not on its list of countries with local exchange access. A virtual number cannot be bought with trial credit, so a trial reminder to India has no documented caller ID source. [In-country / no-CLI calls rejected (support center)](https://api.support.vonage.com/hc/en-us/articles/360049658392-In-Country-Local-or-No-CLI-Calls-Rejected) (checked 2026-12-17)

## 7. WhatsApp Cloud API (Meta)

Message path only; calling is WebRTC/SDP and not PSTN, covered in the existing note (section 3). For reference the call request is `POST /<PHONE_NUMBER_ID>/calls` with `action: "connect"` and an SDP `session`; it needs user call permission (error 138006 when missing), so it is not a text-to-speech reminder channel. [Meta business-initiated calls](https://developers.facebook.com/documentation/business-messaging/whatsapp/calling/business-initiated-calls) (checked 2026-12-17)

**1. Create message.** `POST https://graph.facebook.com/{Version}/{PHONE_NUMBER_ID}/messages` (the docs example shows v26.0), `Authorization: Bearer <TOKEN>`, `application/json`. Required: `messaging_product: "whatsapp"`, `to` (with plus and country code), `type`, and a matching object. Response: `messaging_product`, `contacts[].wa_id`, `messages[].id`; success means accepted, not delivered. [Meta send messages](https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/send-messages) (checked 2026-12-17)

```
POST https://graph.facebook.com/v26.0/<PHONE_NUMBER_ID>/messages
{"messaging_product":"whatsapp","to":"+910000000000","type":"text","text":{"body":"Reminder"}}
```

**2. Arbitrary text.** Yes inside the 24-hour customer-service window: `type: "text"` with `text.body`. Outside it only approved templates (`type: "template"`; the template object shape was not shown on that page). The window opens when the user messages or calls you and resets on each new one. [Meta send messages](https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/send-messages) (checked 2026-12-17)

**3. Statuses and callbacks.** Webhook `statuses[].status`: `sent`, `delivered`, `read`, `failed`, `played` (voice). `id` is the message id; failures carry an `errors` array (`code`, `title`, `error_data.details`). Terminal statuses are not documented; `read` implies prior delivery and `delivered` may be skipped. Callback URL is configured at the app level (not per request). [Meta status webhook](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages/status) (checked 2026-12-17)

**4. Signature.** Header `X-Hub-Signature-256` (`sha256=` prefix); HMAC-SHA256 with the app secret over the payload. The page does not say raw bytes explicitly, but the existing note advises raw body. GET handshake uses `hub.verify_token` and echoing `hub.challenge`. No timestamp or nonce rules. Optional mTLS. [Meta create webhook endpoint](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/create-webhook-endpoint) (checked 2026-12-17)

**5. Idempotency.** Not documented on the send page; dedupe incoming webhooks yourself.

**6. Errors and limits.** Retry later: 130429 (throughput), 131056 (too many to same recipient), 80007 (account rate limit), 4, 133004, 1, 2, 131016. Permanent or fix first: 130403 (business blocked user, do not retry), 131050 (opted out), 131026 (undeliverable), 131047 (outside 24 h, send a template), template errors 132000-132016, 133010 (number not registered), 100/131008/131009/131021/131051 (bad parameters). Failed webhook deliveries are retried immediately then with decreasing frequency for up to 7 days. Numeric throughput limits: the rate-limits page returned no content; not documented in the sources I read. [Meta error codes](https://developers.facebook.com/documentation/business-messaging/whatsapp/support/error-codes) · [create webhook endpoint](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/create-webhook-endpoint) (checked 2026-12-17)

**7. Trial / KYC.** Get Started provides a test From number and a To number for a hello_world template message. Recipient-list size, free-ness of test messages and whether a payment method is needed were not on that page. For production: pricing is per delivered message by category and recipient country; the first 1,000 service messages per number per month are free (from 1 Oct 2026); utility messages inside the window were free until 30 Sep 2026 and are charged from 1 Oct 2026; Meta warns businesses without a payment method may lose delivery beyond the free tier; INR billing migration due by 31 Dec 2026. A production number needs ownership, a display name and a two-step PIN; business verification only changes the number cap. [Meta get started](https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started) · [Meta pricing](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing) · [Meta business phone numbers](https://developers.facebook.com/documentation/business-messaging/whatsapp/business-phone-numbers/phone-numbers) (checked 2026-12-17)

**8. Blockers.** A reminder outside the 24-hour window needs an approved template (maybe paid). Reminder utility messages become paid from 1 Oct 2026; a no-card owner must stay inside the free service tier or the test sandbox. A reply from the owner reopens the window (an ack button is a workable pattern, my inference). Two-way: inbound user messages arrive through the same webhook (the owner wants WhatsApp to work both ways; the send/receive fields were not read in detail here).

## 8. Comparison table

| Provider | Can speak arbitrary text | Idempotency | Signature scheme | Free for individual in India |
|---|---|---|---|---|
| Twilio | Yes (`Twiml`, 4000 chars) | Not documented | `X-Twilio-Signature`, HMAC-SHA1, no replay rule | No card, verified recipients, signup country; India origin rule unresolved |
| Exotel | Not for connect API; pre-built flow | Not documented | None documented | Needs business KYC for numbers; trial credit amount unstated |
| Plivo | Via `answer_url` XML only | Not documented | V3 HMAC-SHA256 plus nonce | $10, no card; India number needs KYC |
| Telnyx | Two-step: dial, then `speak` (3000 chars) | Yes, `command_id` | Ed25519, 300 s tolerance in SDK | $5, one verified number; card and India unverified |
| Vonage | Yes (`ncco` `talk`, 1500 chars) | Not documented | HS256 JWT, `payload_hash`, `iat`/`jti` | EUR 2, registered plus 4 test numbers; no number purchasable; card unstated |
| WhatsApp Cloud | Text in window, template outside | Not documented | `X-Hub-Signature-256` HMAC-SHA256 | Test number free; production messaging charged by category |

## 9. What the adapter contract must allow

- **Capabilities, not assumptions.** Expose `speaks_text` (Twilio, Vonage, WhatsApp: true; Telnyx: two-step; Plivo: needs a served XML endpoint; Exotel: needs a pre-built flow). The scheduler must be able to ask the adapter to host a short-lived answer URL (Plivo, Exotel flows) or to react to an `answered` event (Telnyx `speak`).
- **Result is a state, not a boolean.** `create()` returns `accepted(provider_id)`; every provider treats 2xx as accepted only. Fields to persist: Twilio `sid`, Exotel `Sid`, Plivo `request_uuid`, Telnyx `call_control_id`/`call_leg_id`/`call_session_id`, Vonage `uuid`/`conversation_uuid`, Meta `messages[].id`.
- **Provider-defined terminal sets.** Terminal call statuses: Twilio `completed`/`busy`/`failed`/`no-answer`/`canceled`; Exotel `completed`/`failed`/`busy`/`no-answer`; Vonage inferred set in section 6; Telnyx and Plivo documented only as hangup events; Meta has none documented (`failed` plus `read`/`delivered` are the usable ones). Map each to `completed | no_answer | busy | failed | canceled` and keep the raw string.
- **Idempotency is a capability.** Only Telnyx supports a dedupe key on create; for the others use your own `attempt_id`, record before sending, and on timeout reconcile (poll by id or wait for the callback) before a retry, so a reminder is not double-called.
- **Verification per provider, deny by default.** Each adapter owns its `verify(raw_body, headers, url)`; Exotel's returns "unsupported", so policy must decide (IP allow-list plus HTTPS only if explicitly allowed). Use timestamp checks where one exists (Telnyx; Vonage `iat`), nonce or id dedupe elsewhere.
- **Retry classification table per adapter.** Retryable: 429 and 5xx everywhere (Exotel: backoff 1 s doubling, 5 tries; Telnyx: honor `retry-after`; Vonage: jitter 50-500 ms and cap at 3 CPS); permanent: invalid number, not E.164, blocked or opted-out user, missing template approval, no call permission.

## 10. Second pass: open items re-checked (2026-12-17)

Method: each open item from the first pass was re-read against first-party docs by separate readers. The page-reading tool returned page summaries, not raw text, so quotes are paraphrased and some pages came from stored copies dated Oct-Dec 2026. "Not documented" means absent from the pages listed, not proven absent from the provider. Items marked **needs real test** cannot be settled from documentation.

### 10.1 Resolved from documentation

| Provider | Item | Finding | Source |
|---|---|---|---|
| Twilio | `<Say>` text limit | Depends on the voice: basic 4,000 characters, Polly 3,000 (SSML tags excluded), Google 5,000, ElevenLabs 5,000 | [Twilio text-to-speech](https://www.twilio.com/docs/voice/twiml/say/text-speech) |
| Plivo | CallStatus values | Seven: ringing, in-progress, completed, busy, failed, timeout, no-answer. The page labels none terminal; treating the last four plus completed as final is an inference | [Plivo call status callback](https://plivo.com/docs/voice/xml/request/call-status) |
| Plivo | Hangup causes | A numeric table of about 55 codes (0 to 9110), e.g. 3000 No Answer, 3010 Busy Line, 4000 Normal Hangup; unlisted codes arrive in `hangup_cause_name` | [Plivo hangup causes](https://www.plivo.com/docs/voice/troubleshooting/hangup-causes) |
| Plivo | Trial destinations | Only numbers verified as sandbox numbers in the console | [Plivo click to call](https://www.plivo.com/docs/voice/use-cases/click-to-call) |
| Plivo | Hindi / English-India speech | The SSML page lists `hi-IN` and `en-IN` (Polly.Aditi, Polly.Raveena). The Speak page's language table has neither. Two official pages disagree | [Plivo SSML](https://www.plivo.com/docs/voice/concepts/ssml) · [Plivo Speak](https://www.plivo.com/docs/voice/xml/speak/) |
| Telnyx | Card needed? | No card for signup or trial; a card is first needed for the paid level. The trial page also says payment methods are "limited to credit cards", which is ambiguous | [Telnyx account upgrade](https://developers.telnyx.com/docs/account-setup/account-upgrade) · [Telnyx pretrial](https://developers.telnyx.com/docs/account-setup/levels-and-capabilities/pretrial) |
| Telnyx | Dial rate limit | 30 dials per second per account, counted in 5-second windows per region; over the limit gives HTTP 429, code 90103. Trial also allows 2 concurrent outbound calls, 10 minutes per call, 100 calls per day and 10 per hour | [Telnyx dials per second](https://developers.telnyx.com/docs/voice/programmable-voice/dials-per-second-limit) |
| Vonage | Regional hosts | `api-us`, `api-eu`, `api-ap` `.vonage.com`, each with a `-3` primary and `-4` fallback host; `api.nexmo.com` defaults to Virginia | [Vonage Voice regions](https://developer.vonage.com/en/voice/voice-api/concepts/regions) |
| Vonage | Hindi / English-India TTS | `hi-IN` and `en-IN` are both in the supported-languages table | [Vonage text-to-speech](https://developer.vonage.com/en/voice/voice-api/concepts/text-to-speech) |
| Vonage | Webhook timeouts and retries | Conflict confirmed, partly resolvable: the webhooks guide plus a support-center timeout-range article fit a 1 s connect timeout, 5 s answer socket timeout, 10 s event socket timeout, and one retry. The troubleshooting page says 3 s connect and two retries. Treat the guide's numbers as defaults and the retry count as uncertain | [Vonage webhooks guide](https://developer.vonage.com/en/concepts/guides/webhooks) · [Vonage troubleshooting](https://developer.vonage.com/en/voice/voice-api/guides/troubleshooting) |
| Meta | Throughput | Default 80 messages per second per business number, upgradable to 1,000 at no cost; number registered through the WhatsApp Business app is fixed at 20. One message per 6 seconds to the same user (error 131056), with a burst allowance | [Meta throughput](https://developers.facebook.com/documentation/business-messaging/whatsapp/throughput) |
| Meta | Test number | Up to 5 recipient numbers, free to send; the overview says no payment method is needed to send template messages from it | [Meta get started](https://developers.facebook.com/docs/whatsapp/cloud-api/get-started) · [Meta Cloud API overview](https://developers.facebook.com/docs/whatsapp/cloud-api/overview) |
| Meta | Template request shape | `messaging_product`, `recipient_type`, `to`, `type: "template"`, then `template` with `name`, `language.code`, optional `components`. The field table lists `language.policy` as required while the example omits it | [Meta messages reference](https://developers.facebook.com/docs/whatsapp/cloud-api/reference/messages) |
| Exotel | Individual KYC | A "Sole Proprietorship / Individual" type exists (PAN plus a business or trade certificate, GST if registered). The developer docs list only sole proprietorship. A person with no business certificate is not covered either way | [Exotel KYC for Indian accounts](https://docs.exotel.com/business-phone-system/kyc-verification-indian-accounts) · [Exotel developer KYC](https://developer.exotel.com/docs/getting-started/kyc-verification) |

### 10.2 Still not documented (absent from the pages read)

- **Twilio:** status-callback retries. A connection-overrides page gives a default of 1 retry (range 0-5) on TCP or TLS failure, with no backoff, and does not say it covers status callbacks. [Twilio connection overrides](https://www.twilio.com/docs/usage/webhooks/webhooks-connection-overrides)
- **Exotel:** spoken text in an outbound call request (no create-call or leg request carries text; the Leg Actions page was not read); trial credit amount (a support-center page says Rs 500, developer pages give no number and mention a 7-day trial); published webhook source IPs; any idempotency key; a regional host for the v2 WhatsApp API (the voice Legs API uses `cpaas-api.in.exotel.com`). Also, Exotel's own pages disagree on whether a leg endpoint must be `grpc://` or may be HTTPS.
- **Plivo:** callback retry delay or backoff (only the count and timeout settings are given); any expiry or rejection rule for the V3 nonce; trial call-count and duration limits (the support article could not be fetched).
- **Telnyx:** hangup cause values and an explicit terminal event in the developer docs (a support-center article lists causes); a `call.ringing` event (not among the 27 listed webhook events; the Dial reference's event list was not read in full).
- **Vonage:** permanent versus retryable create-call errors (the reference lists only the 201 response; outcomes appear as event statuses such as `rejected`, `failed`, `unanswered`, none labelled permanent or retryable); any idempotency key.
- **Meta:** which message statuses are terminal (none labelled; a `read` webhook can arrive with no earlier `delivered`); whether a production number can be registered without business verification (the registration requirements do not list it, and verification changes the caps, but there is no explicit statement).

### 10.3 Needs a real test (documentation cannot settle it)

| # | Test | What it settles |
|---|---|---|
| 1 | Twilio: sign up with the +91 number, enable India under Voice Geographic Permissions, run Console "Try out Voice" to that number | Whether a trial call to an Indian number connects. Docs: verified numbers only, signup country only, India calls must originate from non-Indian numbers |
| 2 | Telnyx: verify an Indian mobile on a trial account, place one outbound call; try ordering an India number | India reachability on the trial (neither trial page mentions India) |
| 3 | Vonage: sign up without a card using an Indian mobile as the registered number; one API call to it | Whether signup needs a card, and whether the EUR 2 credit can call India |
| 4 | Plivo: one call with `language="hi-IN"` | Which of the two conflicting Plivo pages is right |
| 5 | Plivo: a fresh trial account, a few calls | Call-count and duration limits |
| 6 | Meta: send a test webhook containing a non-ASCII character; compute HMAC-SHA256 over the raw bytes and over re-serialised JSON | Whether `X-Hub-Signature-256` is over raw bytes. A Meta Messenger page says the payload is escaped-unicode with lowercase hex, which differs from decoded bytes |
| 7 | Exotel: read the Leg Actions page; if a say action exists, create a leg and send it | Whether Exotel can speak a reminder text at all |
| 8 | Vonage: a real call that fails to answer | Actual retry count and timeouts for answer webhooks |

### 10.4 Effect on the adapter contract (section 9)

- Section 9's "Capabilities, not assumptions" stands. The Exotel `speaks_text` answer is now "no documented request carries text" and remains false until test 7 passes.
- Telnyx's no-card trial and 30-dials-per-second figure move it from "unverified" to a usable candidate, but India reachability (test 2) is still open.
- Plivo's two conflicting language lists mean an adapter must not assume Hindi speech works; test 4 decides.
- Meta's webhook signature check must be built and tested against real payloads (test 6) before it is trusted.
- Cross-cutting, unchanged: Indian regulatory classification of owner-only reminders stays with the existing note (section 5).
