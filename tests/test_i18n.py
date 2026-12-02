import pytest

from avyramusic.utils.i18n import translate


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("hi", "Queue khaali hai."),
        ("bn", "কিউ খালি আছে।"),
        ("ur", "قطار خالی ہے۔"),
        ("es", "La cola está vacía."),
        ("fr", "La file d’attente est vide."),
    ],
)
def test_common_queue_message_has_language_pack(language, expected):
    assert translate(-1001, "The queue is empty.", language) == expected


def test_unsupported_phrase_stays_english():
    phrase = "A phrase without a translation."
    for language in ("hi", "bn", "ur", "es", "fr"):
        assert translate(-1001, phrase, language) == phrase


def test_english_is_unchanged():
    phrase = "The queue is empty."
    assert translate(-1001, phrase, "en") == phrase
