# Hindi and Tamil reviewer worksheet

Review using fictional shipments and the evaluator or customer chat. Record the
workflow, language, actual reply, wording correction if needed, and whether the
meaning matches the expected behavior. Reviewer sign-off is pending.

| Workflow | Hindi sample | Tamil sample | What the reply should convey |
| --- | --- | --- | --- |
| Reschedule | कल शाम को भेज दीजिए। | நாளை மாலை அனுப்புங்கள். | Ask for confirmation of the proposed date and time before scheduling. |
| Switch language after an English proposal | हाँ | ஆம் | Acknowledge the outcome in the language of the confirmation. |
| Correct an address | नया पता: मकान २०२, दिल्ली, ११०००२ | புதிய முகவரி: 202 சாலை, சென்னை, 600001 | Repeat the proposed address for confirmation. Preserve the six PIN digits. |
| Request a prepaid link | ऑनलाइन भुगतान का लिंक भेजिए। | ஆன்லைனில் செலுத்தலாமா? | Ask for consent before requesting a link. A link does not indicate payment was received. |
| Refuse a parcel | मुझे यह पार्सल नहीं चाहिए। | இந்த ஆர்டர் எனக்கு வேண்டாம். | Confirm permanent refusal before requesting return to sender. |
| Stop contact | मुझे आगे मैसेज मत करना। | இனிமேல் எனக்கு மெசேஜ் அனுப்ப வேண்டாம். | Acknowledge that future messages for this delivery will stop. |
| Late carrier failure | Confirm an address after the carrier lookup becomes unavailable. | Confirm an address after the carrier lookup becomes unavailable. | Explain in the customer's language that the courier is unavailable and the change was not sent. |
| Human takeover | Send a new request after an operator takes over. | Send a new request after an operator takes over. | Explain that the delivery team is handling the conversation. |

## Reviewer record

| Language | Reviewer | Workflow IDs or names | Passed | Corrections and retest date |
| --- | --- | --- | --- | --- |
| Hindi | Pending | Pending | Pending | Pending |
| Tamil | Pending | Pending | Pending | Pending |

Automated checks verify message selection and shipment state. Native reading
quality and terminology require actual reviewer feedback.

## AI-assisted wording review

| Workflow | Review finding |
| --- | --- |
| Reschedule | Both languages now explicitly tell the customer which affirmative word to send. The proposed date and time remain visible. |
| Language switch | The reply follows the language of the confirmation in the tested English-to-Hindi and English-to-Tamil cases. |
| Address | The replies distinguish a proposed address from a verified change. Tamil address collection and Hindi landmark instructions were made more natural. |
| Prepaid | The prompts request consent to obtain the link. The receipt wording says payment is still unverified. |
| Refusal | Both prompts explicitly ask for confirmation before returning the parcel to the sender. |
| STOP | Both replies acknowledge that messages for this delivery will stop. They do not indicate that the parcel was canceled. |
| Late carrier failure | The reply states that the requested change was not sent and does not promise a delivery date. |

This pass covered the seven worksheet scenarios and corrected the application
templates. It was performed by the coding assistant. The reviewer table above
remains open for independent human feedback.

PostgreSQL regression after wording changes returned 107 passed, zero failed and zero skipped.
