"""
Regression guard for scripts/extract_vocabulary.run_extraction transaction handling.

Neon kills connections that sit idle in a transaction for 5 minutes. A cold spaCy
load can exceed that, so no transaction may be open when the extractor is built.
"""

import scripts.extract_vocabulary as ev
from src.models import Base, Episode, SubtitleSegment, get_engine, get_session


def test_no_open_transaction_while_extractor_loads(tmp_path, monkeypatch) -> None:
    """A transaction held open during the slow spaCy load makes the daily pipeline fail on Neon."""
    # Never touch a real DB: pin the env and pass an explicit temp SQLite URL.
    monkeypatch.delenv("DATABASE_URL", raising=False)
    url = f"sqlite:///{tmp_path / 'test.db'}"
    engine = get_engine(url)
    Base.metadata.create_all(engine)
    seed = get_session(engine)
    ep = Episode(video_id="vid1", title="Test episode", transcript_fetched=True)
    seed.add(ep)
    seed.flush()
    seed.add(
        SubtitleSegment(
            episode_id=ep.id, video_id="vid1", text="Hallo", start_time=0.0, duration=1.0
        )
    )
    seed.commit()
    seed.close()

    sessions = []
    states = []

    def spy_get_session(*args, **kwargs):
        """Wrap get_session to capture the session run_extraction uses."""
        s = get_session(*args, **kwargs)
        sessions.append(s)
        return s

    class FakeExtractor:
        """Records transaction state at construction (the point of the slow model load)."""

        def __init__(self, dictionary_lookup=None):
            states.append(sessions[0].in_transaction())

        def extract_from_segments(self, segments):
            return {}

    class FakeLookup:
        is_loaded = False

    monkeypatch.setattr(ev, "get_session", spy_get_session)
    monkeypatch.setattr(ev, "VocabularyExtractor", FakeExtractor)
    monkeypatch.setattr(ev, "get_lookup", lambda: FakeLookup())

    ev.run_extraction(db_path=url)

    assert states == [False]
