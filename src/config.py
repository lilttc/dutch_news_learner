"""
Configuration for Dutch News Learner.

Channel: NOS Journaal in Makkelijke Taal (@NOSJournaalinMakkelijkeTaal)
Uses the channel's uploads playlist (auto-includes every upload, no delay).
Old curated playlist: PLO72qiQ-gJuFzpCgQcsdd4lkulqeeBMC3
"""

import os

# Channel uploads playlist (derived from channel ID UCch2JvY2ZSwcjf5gb93HGQw)
DEFAULT_PLAYLIST_ID = "UUch2JvY2ZSwcjf5gb93HGQw"
PLAYLIST_SOURCE = "drie_onderwerpen"

# OpenAI chat models, overridable in .env so a forced model retirement (OpenAI
# shuts down gpt-4o / gpt-4o-mini on 2027-01-14) is a config change, not a code
# change. gpt-6-luna is OpenAI's named replacement for both; it only accepts the
# default temperature, so no call passes one.
# Read at import time: callers must run load_dotenv() before importing.
# LLM_MODEL: bulk steps (segment translation, topic extraction, vocab gap-fill).
# LLM_JUDGE_MODEL: quality-critical steps (vocab QA judge, "Ask the news" answers).
LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-6-luna")
LLM_JUDGE_MODEL = os.environ.get("LLM_JUDGE_MODEL", "gpt-6-luna")
