import requests
from django.conf import settings
import json

def send_sms(recipient, message):
    """
    Send SMS through BulkSMSBD Non-Masking API.
    """

    api_key = settings.BULKSMSBD_API_KEY
    sender_id = settings.BULKSMSBD_SENDER_ID
    api_url = settings.BULKSMSBD_API_URL

    if not api_key:
        return {
            "success": False,
            "message_id": "",
            "response": "",
            "error": "BulkSMSBD API key is not configured.",
        }

    if not recipient or not message:
        return {
            "success": False,
            "message_id": "",
            "response": "",
            "error": "Recipient and message are required.",
        }

    payload = {
        "api_key": api_key,
        "senderid": sender_id,
        "number": recipient,
        "message": message,
    }

    try:
        response = requests.post(
            api_url,
            data=payload,
            timeout=20,
        )

        response_text = response.text.strip()

        if not response.ok:
            return {
                "success": False,
                "message_id": "",
                "response": response_text,
                "error": f"Provider HTTP error: {response.status_code}",
            }

        try:
            data = json.loads(response_text)

            response_code = data.get("response_code")
            message_id = data.get("message_id", "")

        except (ValueError, AttributeError):
            data = {}
            response_code = None
            message_id = ""

            try:
                response_code = int(response_text)
            except ValueError:
                pass
            
        if str(response_code) == "202":
            return {
                "success": True,
                "message_id": str(message_id),
                "response": response_text,
                "error": "",
            }

        return {
            "success": False,
            "message_id": str(message_id),
            "response": response_text,
            "error": (
                data.get("error_message")
                or f"BulkSMSBD rejected the request: {response_text}"
            ),
        }

    except requests.RequestException:
        return {
            "success": False,
            "message_id": "",
            "response": "",
            "error": "Unable to connect to BulkSMSBD. Please try again later.",
        }
def get_sms_balance():
    """
    Get current SMS balance from BulkSMSBD.
    """

    api_key = settings.BULKSMSBD_API_KEY
    balance_url = settings.BULKSMSBD_BALANCE_URL

    if not api_key:
        return {
            "success": False,
            "balance": None,
            "response": "",
            "error": "BulkSMSBD API key is not configured.",
        }

    try:
        response = requests.post(
            balance_url,
            data={"api_key": api_key},
            timeout=20,
        )

        response_text = response.text.strip()

        if not response.ok:
            return {
                "success": False,
                "balance": None,
                "response": response_text,
                "error": f"Provider HTTP error: {response.status_code}",
            }

        data = json.loads(response_text)

        response_code = data.get("response_code")
        balance = data.get("balance")

        if str(response_code) == "202" and balance is not None:
            return {
                "success": True,
                "balance": float(balance),
                "response": response_text,
                "error": "",
            }
        return {
            "success": False,
            "balance": None,
            "response": response_text,
            "error": "Unable to read SMS balance.",
        }

    except requests.RequestException as exc:
        return {
            "success": False,
            "balance": None,
            "response": "",
            "error": f"{type(exc).__name__}: {exc}",
        }