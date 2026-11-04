BOTMAKER_API_BASE_URL = "https://api.botmaker.com/v2.0"
BOTMAKER_TRIGGER_INTENT_PATH = "/chats-actions/trigger-intent"


def build_botmaker_snapshot(message, channel_id, intent_id, access_token):
    return {
        "method": "POST",
        "url": f"{BOTMAKER_API_BASE_URL}{BOTMAKER_TRIGGER_INTENT_PATH}",
        "headers": {
            "Content-Type": "application/json",
            "access-token": "[REDACTED]" if access_token else "[NOT_CONFIGURED]",
        },
        "body": {
            "chat": {
                "channelId": channel_id or "{{BOTMAKER_CHANNEL_ID}}",
                "contactId": "{{BOTMAKER_CONTACT_ID}}",
            },
            "intentIdOrName": intent_id or "{{BOTMAKER_INTENT_ID}}",
            "variables": {"campaign_message": message},
        },
    }
