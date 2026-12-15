from __future__ import annotations

import pytest

from kenp_estimator.estimator import EstimateConfig, estimate_book
from kenp_estimator.layout import Formatting


@pytest.fixture
def sample_config() -> EstimateConfig:
    """68,000 words in a 5x8 layout with all default rates and scenarios."""

    return EstimateConfig(words=68000, formatting=Formatting(trim="5x8"))


@pytest.fixture
def sample_result(sample_config: EstimateConfig):
    return estimate_book(sample_config)
