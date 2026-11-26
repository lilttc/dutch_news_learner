"""
Tests for translate_segments.translate_batch response parsing.

All tests mock the OpenAI client so no API calls are made.
The parsing logic (numbered vs unnumbered, blank lines, padding) is what
caused a real production bug - these tests are regression guards.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

from scripts.translate_segments import translate_batch, translate_segments_for_episode


def _make_client(response_text: str) -> MagicMock:
    """Return a mock OpenAI client that returns response_text as the LLM output."""
    message = SimpleNamespace(content=response_text)
    choice = SimpleNamespace(message=message)
    completion = SimpleNamespace(choices=[choice])
    client = MagicMock()
    client.chat.completions.create.return_value = completion
    return client


# ---------------------------------------------------------------------------
# Numbered response (model echoes "1. ...", "2. ..." format)
# ---------------------------------------------------------------------------


def test_numbered_response_correct_order() -> None:
    client = _make_client("1. Hello\n2. The world\n3. Good morning")
    result = translate_batch(client, ["Hallo", "De wereld", "Goedemorgen"])
    assert result == ["Hello", "The world", "Good morning"]


def test_numbered_response_with_blank_lines_no_shift() -> None:
    """Blank lines between numbered entries must not shift translations - this was the production bug."""
    client = _make_client("1. Hello\n\n2. The world\n\n3. Good morning")
    result = translate_batch(client, ["Hallo", "De wereld", "Goedemorgen"])
    assert result == ["Hello", "The world", "Good morning"]


def test_numbered_response_missing_entry_padded_with_empty() -> None:
    """If model skips a number, the missing position gets an empty string."""
    client = _make_client("1. Hello\n3. Good morning")
    result = translate_batch(client, ["Hallo", "De wereld", "Goedemorgen"])
    assert result == ["Hello", "", "Good morning"]


def test_numbered_response_extra_entries_truncated() -> None:
    """Model returns more items than input - truncate to input length."""
    client = _make_client("1. Hello\n2. The world\n3. Good morning\n4. Extra")
    result = translate_batch(client, ["Hallo", "De wereld", "Goedemorgen"])
    assert len(result) == 3
    assert result == ["Hello", "The world", "Good morning"]


# ---------------------------------------------------------------------------
# Unnumbered response (model ignores numbering instruction)
# ---------------------------------------------------------------------------


def test_unnumbered_response_correct_order() -> None:
    client = _make_client("Hello\nThe world\nGood morning")
    result = translate_batch(client, ["Hallo", "De wereld", "Goedemorgen"])
    assert result == ["Hello", "The world", "Good morning"]


def test_unnumbered_response_shorter_than_input_saves_nothing() -> None:
    """Line count mismatch can't be aligned safely - every position comes back empty."""
    client = _make_client("Hello\nThe world")
    result = translate_batch(client, ["Hallo", "De wereld", "Goedemorgen"])
    assert result == ["", "", ""]


def test_unnumbered_response_with_wrapped_lines_saves_nothing() -> None:
    """An echoed line break yields more lines than inputs - the prod misalignment bug."""
    client = _make_client("from Wednesday, November 18,\nand I'm Simone Weimans.\nIn this news")
    result = translate_batch(client, ["van woensdag 18 november\nen ik ben Simone.", "In dit"])
    assert result == ["", ""]


def test_unnumbered_response_blank_lines_skipped() -> None:
    client = _make_client("Hello\n\nThe world\n\nGood morning")
    result = translate_batch(client, ["Hallo", "De wereld", "Goedemorgen"])
    assert result == ["Hello", "The world", "Good morning"]


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


def test_single_item_batch() -> None:
    client = _make_client("1. Hello")
    result = translate_batch(client, ["Hallo"])
    assert result == ["Hello"]


def test_numbered_response_wrapped_continuation_joined() -> None:
    """A numbered translation spilling onto a second line stays with its own number."""
    client = _make_client(
        "1. from Wednesday, November 18,\nand I'm Simone Weimans.\n2. In this news"
    )
    result = translate_batch(client, ["van woensdag 18 november\nen ik ben Simone.", "In dit"])
    assert result == ["from Wednesday, November 18, and I'm Simone Weimans.", "In this news"]


def test_numbered_response_preamble_ignored() -> None:
    client = _make_client("Here are the translations:\n1. Hello\n2. The world")
    result = translate_batch(client, ["Hallo", "De wereld"])
    assert result == ["Hello", "The world"]


def test_number_with_empty_text_is_empty_not_continuation() -> None:
    client = _make_client("1. Hello\n2.\n3. Good morning")
    result = translate_batch(client, ["Hallo", "De wereld", "Goedemorgen"])
    assert result == ["Hello", "", "Good morning"]


def test_input_newlines_flattened_in_prompt() -> None:
    """Each segment must reach the model as a single numbered line."""
    client = _make_client("1. Hello world\n2. Bye")
    translate_batch(client, ["Hallo\nwereld", "Doei"])
    prompt = client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
    assert "1. Hallo wereld\n2. Doei" in prompt


def test_output_length_always_matches_input() -> None:
    """Result must always have the same length as the input list."""
    inputs = [f"zin {i}" for i in range(12)]
    client = _make_client("1. one\n2. two")  # deliberately short
    result = translate_batch(client, inputs)
    assert len(result) == len(inputs)


def test_out_of_range_number_is_continuation() -> None:
    """A wrapped line that starts like a number ("2026. ...") must not start a new entry."""
    client = _make_client("1. The plan starts in\n2026. Then it ends.\n2. Bye")
    result = translate_batch(client, ["Het plan begint in 2026.", "Doei"])
    assert result == ["The plan starts in 2026. Then it ends.", "Bye"]


def test_repeated_number_is_continuation_not_overwrite() -> None:
    client = _make_client("1. Hello\n2. The world\n2. again\n3. Good morning")
    result = translate_batch(client, ["Hallo", "De wereld", "Goedemorgen"])
    assert result == ["Hello", "The world 2. again", "Good morning"]


def test_bare_number_then_continuation_is_stripped() -> None:
    client = _make_client("1.\nHello\n2. The world")
    result = translate_batch(client, ["Hallo", "De wereld"])
    assert result == ["Hello", "The world"]


# ---------------------------------------------------------------------------
# translate_segments_for_episode
# ---------------------------------------------------------------------------


def test_blank_text_segments_never_sent() -> None:
    """Blank segments can't be translated; sending them would re-bill them every run."""
    segments = [
        SimpleNamespace(text="Hallo", translation_en=None),
        SimpleNamespace(text="  \n ", translation_en=None),
        SimpleNamespace(text="De wereld", translation_en=None),
    ]
    session = MagicMock()
    session.query.return_value.filter.return_value.order_by.return_value.all.return_value = segments
    client = _make_client("1. Hello\n2. The world")
    translated, _ = translate_segments_for_episode(session, SimpleNamespace(id=1), client)
    prompt = client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
    assert "1. Hallo\n2. De wereld" in prompt
    assert translated == 2
    assert [s.translation_en for s in segments] == ["Hello", None, "The world"]
