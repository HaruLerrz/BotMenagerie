"""Real Tk URL controls with a synthetic pre-reader configuration."""
from unittest.mock import Mock

import pytest

from botmenagerie import setup_wizard as wizard
from botmenagerie.setup_i18n import text


def test_legacy_gui_link_defaults_preview_and_save(tmp_path, monkeypatch, capsys):
    tk = pytest.importorskip("tkinter")
    from tkinter import ttk

    from tk_support import open_window

    original = (
        b"# legacy deployment\r\nCUSTOM_NOTE=preserve-me\r\n"
        b"DISCORD_TOKEN=synthetic-discord\r\nOWNER_USER_ID=101\r\n"
        b"DISCORD_GUILD_ID=202\r\nDISCORD_CHANNEL_ID=303\r\n"
        b"PROVIDER=openai\r\nMODEL=test-only\r\nAPI_KEY=synthetic-api\r\n"
        b"UI_LOCALE=zh-TW\r\nSEARCH_ENABLED=false\r\n"
    )
    env = tmp_path / ".env"
    env.write_bytes(original)
    (tmp_path / "persona.txt").write_text("Synthetic role", encoding="utf-8")
    profile = wizard.mena_profile()
    session = wizard.Session(tmp_path, profile)
    confirm = Mock(side_effect=[False, True])
    monkeypatch.setattr(wizard, "_gui_confirm", confirm)
    keys = ("URL_READ_ENABLED", "URL_READ_MAX_LINKS")

    def walk(parent):
        for child in parent.winfo_children():
            yield child
            yield from walk(child)

    def exercise(window):
        widgets = list(walk(window))

        def control(key):
            label = next(w for w in widgets if isinstance(w, ttk.Label) and w.cget("text") == key)
            siblings = label.master.winfo_children()
            return siblings[siblings.index(label) + 1]

        def button(key):
            return next(w for w in widgets if isinstance(w, ttk.Button) and w.cget("text") == text(key))

        enabled, limit = map(control, keys)
        assert isinstance(enabled, ttk.Combobox) and enabled.instate(["readonly"])
        assert isinstance(limit, ttk.Entry)
        book = next(w for w in widgets if isinstance(w, ttk.Notebook))
        page = enabled
        while page.master is not book:
            page = page.master
        book.select(page)
        window.update_idletasks()
        assert enabled.winfo_ismapped() and limit.winfo_ismapped()
        assert (enabled.get(), limit.get()) == ("false", "8")
        assert not session.preview()

        enabled.current(tuple(enabled["values"]).index("true"))
        limit.delete(0, "end")
        limit.insert(0, "2")
        button("validate").invoke()
        assert any(window.getvar(str(w.cget("textvariable"))) == text("valid")
                   for w in widgets if isinstance(w, ttk.Label) and w.cget("textvariable"))
        assert session.preview() == keys
        assert env.read_bytes() == original

        button("save").invoke()
        assert confirm.call_count == 1
        assert confirm.call_args.args[2] == text("save_env_confirm", keys=", ".join(keys))
        assert env.read_bytes() == original
        button("save").invoke()
        assert confirm.call_count == 2
        assert env.read_bytes().startswith(original)
        saved = wizard.Session(tmp_path, profile)
        assert tuple(saved.value(key) for key in keys) == ("true", "2")
        assert saved.value("SEARCH_ENABLED") == "false"
        assert not session.preview()

    results = []

    class ControlledTk(tk.Tk):
        def __init__(self):
            super().__init__()
            self.after(150, self.check_fields)
            self.timeout = self.after(5000, self.destroy)

        def check_fields(self):
            try:
                exercise(self)
                results.append(None)
            except BaseException as exc:
                results.append(exc)
            finally:
                self.after_cancel(self.timeout)
                self.destroy()

    window = open_window(tk, ControlledTk, capture=capsys)
    monkeypatch.setattr(tk, "Tk", lambda: window)
    wizard.desktop(session)
    assert len(results) == 1, "GUI exercise did not run"
    if results[0] is not None:
        raise results[0]
