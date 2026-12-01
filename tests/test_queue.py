from noxmusic.queue import ChatQueue, Track

def track(title: str) -> Track:
    return Track(title=title, url=f"https://example.test/{title}")

def test_queues_are_isolated_by_chat():
    queues = ChatQueue()
    queues.add(-1001, track("one"))
    queues.add(-1002, track("two"))
    assert queues.start_next(-1001).title == "one"
    assert queues.start_next(-1002).title == "two"

def test_skip_advances_queue():
    queues = ChatQueue()
    queues.add(-1001, track("one"))
    queues.add(-1001, track("two"))
    assert queues.skip_pending(-1001).title == "one"
    assert queues.skip_pending(-1001).title == "two"


def test_peek_does_not_mutate_queue():
    queues = ChatQueue()
    queues.add(-1003, track("first"))
    queues.add(-1003, track("second"))
    assert queues.peek_next(-1003).title == "first"
    assert queues.peek_next(-1003).title == "first"
    assert queues.promote_next(-1003).title == "first"
    assert queues.peek_next(-1003).title == "second"
