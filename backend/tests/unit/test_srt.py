import pytest

from clipship.core.srt import SrtError, parse_srt, write_srt

SAMPLE = """﻿1
00:00:01,000 --> 00:00:03,500
Hello <i>there</i>

2
00:00:04,200 --> 00:00:06,000
Two lines
of text

3
00:00:07.000 --> 00:00:06.000
bad timing is skipped
"""


def test_parse():
    items = parse_srt(SAMPLE)
    assert items == [
        {"start": 1.0, "duration": 2.5, "text": "Hello there"},
        {"start": 4.2, "duration": 1.8, "text": "Two lines\nof text"},
    ]


def test_roundtrip():
    items = parse_srt(SAMPLE)
    assert parse_srt(write_srt(items)) == items


def test_empty_rejected():
    with pytest.raises(SrtError):
        parse_srt("nothing here")
