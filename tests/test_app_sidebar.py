"""AppTest verification that all 6 Streamlit pages load cleanly and render the sidebar."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def test_main_renders_sidebar_and_overview() -> None:
    """Verify app/main.py renders sidebar controls and Market Overview without exceptions."""
    at = AppTest.from_file(str(PROJECT_ROOT / "app" / "main.py"), default_timeout=30)
    at.run()
    assert not at.exception, f"Unexpected exception: {at.exception}"
    assert len(at.sidebar) > 0, "Sidebar must exist and be populated!"
    assert any(sb.label == "Cross-Filter by Sector" for sb in at.sidebar.selectbox)


def test_all_six_pages_render_without_exceptions() -> None:
    """Verify all 6 page modules render cleanly with sidebar context."""
    mods = [
        "market_overview",
        "stock_deep_dive",
        "compare_stocks",
        "risk_correlation",
        "signals_backtest",
        "data_health",
    ]
    for mod in mods:
        code = (
            f"import sys; sys.path.insert(0, {repr(str(PROJECT_ROOT))}); "
            f"from app.main import _render_sidebar_controls; "
            f"from app.pages import {mod}; "
            f"_render_sidebar_controls(db_ok=True); "
            f"{mod}.render()"
        )
        at = AppTest.from_string(code, default_timeout=30)
        at.run()
        assert not at.exception, f"{mod} raised exception: {at.exception}"
        assert len(at.sidebar) > 0, f"{mod} missing sidebar!"
