from avyramusic.queue import ChatQueue, Track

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


def test_remove_move_and_clear_pending():
    queues = ChatQueue()
    queues.add(-1004, track("one"))
    queues.add(-1004, track("two"))
    queues.add(-1004, track("three"))
    assert queues.remove_at(-1004, 2).title == "two"
    queues.move(-1004, 2, 1)
    assert [item.title for item in queues.snapshot(-1004)[1]] == ["three", "one"]
    assert queues.clear_pending(-1004) == 2
    assert queues.snapshot(-1004) == (None, [])


def test_track_keeps_temporary_media_cleanup_path():
    item = Track(
        title="telegram audio",
        url="/tmp/avyramusic/track.mp3",
        cleanup_path="/tmp/avyramusic/track.mp3",
    )
    assert item.cleanup_path == item.url


def test_track_video_flag_defaults_to_audio():
    assert track("audio").is_video is False


def test_video_track_flag_is_preserved():
    item = Track(title="video", url="https://example.test/video.mp4", is_video=True)
    assert item.is_video is True


from avyramusic.i18n import translate


def test_hindi_translation_uses_group_language():
    assert translate(-1001, "The queue is empty.", "hi") == "Queue khaali hai."
    assert "Aapka track" in translate(-1001, "🔎 Finding your track…", "hi")


def test_english_translation_is_unchanged():
    assert translate(-1001, "The queue is empty.", "en") == "The queue is empty."


from avyramusic.timeutils import parse_timestamp, format_timestamp


def test_parse_timestamp_formats():
    assert parse_timestamp("95") == 95
    assert parse_timestamp("1:35") == 95
    assert parse_timestamp("1:02:03") == 3723


def test_parse_timestamp_rejects_invalid_components():
    import pytest
    with pytest.raises(ValueError):
        parse_timestamp("1:75")
    with pytest.raises(ValueError):
        parse_timestamp("1:2:90")


def test_format_timestamp():
    assert format_timestamp(95) == "1:35"
    assert format_timestamp(3723) == "1:02:03"


def test_track_keeps_http_headers_for_stream_sources():
    headers = {"User-Agent": "AvyraMusic"}
    item = Track(title="stream", url="https://example.test/audio", headers=headers)
    assert item.headers == headers

def test_play_now_promotes_selected_queue_position():
    queues = ChatQueue()
    queues.add(-1005, track("one"))
    queues.add(-1005, track("two"))
    queues.add(-1005, track("three"))
    queues.add(-1005, track("four"))

    selected = queues.promote_at(-1005, 3)

    assert selected.title == "three"
    current, pending = queues.snapshot(-1005)
    assert current.title == "three"
    assert [item.title for item in pending] == ["one", "two", "four"]


def test_play_now_discards_queue_items_before_selected_track():
    queues = ChatQueue()
    queues.add(-1006, track("one"))
    queues.add(-1006, track("two"))
    queues.add(-1006, track("three"))
    queues.add(-1006, track("four"))
    queues.add(-1006, track("five"))

    selected, discarded = queues.promote_at_discarding_previous(-1006, 3)

    assert selected.title == "three"
    assert [item.title for item in discarded] == ["one", "two"]
    current, pending = queues.snapshot(-1006)
    assert current.title == "three"
    assert [item.title for item in pending] == ["four", "five"]


def test_shuffle_only_changes_pending_tracks_and_keeps_current():
    queues = ChatQueue()
    queues.add(-1010, track("current"))
    queues.add(-1010, track("one"))
    queues.add(-1010, track("two"))
    queues.add(-1010, track("three"))
    current = queues.start_next(-1010)
    before = {item.title for item in queues.snapshot(-1010)[1]}

    assert queues.shuffle_pending(-1010) == 3
    after_current, pending = queues.snapshot(-1010)
    assert after_current.title == current.title
    assert {item.title for item in pending} == before
    assert len(pending) == 3
