def send_with_retry(send, message, max_retry=3):
    for attempt in range(max_retry + 1):
        if send(message):
            return attempt
    raise RuntimeError("send failed")
