from bot.handlers import MessageHandler


def test_request_id_format():
    req_id = MessageHandler.new_request_id()
    assert req_id.startswith("req-")
    assert len(req_id) == 4 + 6
    assert req_id[4:].isalnum()
