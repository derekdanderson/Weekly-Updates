"""DM a text file to Derek as the Knight Bot Slack app. Reads KNIGHT_BOT_TOKEN from the environment."""

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

DEREK = "U03FHQD6MBN"


class SendError(Exception):
    pass


def slack_api(method, token, payload):
    request = urllib.request.Request(
        f"https://slack.com/api/{method}", data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def send(text, token, api=slack_api):
    """Send text to Derek's DM with Knight Bot and return the message timestamp."""
    if not token:
        raise SendError("KNIGHT_BOT_TOKEN is not set")
    if not text.strip():
        raise SendError("The message is empty")

    def call(method, payload):
        reply = api(method, token, payload)
        if not reply.get("ok"):
            raise SendError(f"Slack {method} failed: {reply.get('error')}")
        return reply

    channel = call("conversations.open", {"users": DEREK})["channel"]["id"]
    return call("chat.postMessage", {"channel": channel, "text": text,
                                     "unfurl_links": False, "unfurl_media": False})["ts"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="file holding the message in Slack mrkdwn")
    args = parser.parse_args(argv)
    try:
        timestamp = send(args.file.read_text(), os.environ.get("KNIGHT_BOT_TOKEN", ""))
    except (SendError, OSError, ValueError) as error:
        sys.exit(f"Not sent: {error}")
    print(f"Sent {timestamp}")


if __name__ == "__main__":
    main()
