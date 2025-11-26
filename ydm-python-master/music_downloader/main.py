# Music Downloader (PyQt6)
# Windows desktop app entrypoint.

from __future__ import annotations

import sys
import os
import json
from pathlib import Path

# Add parent directory to path for imports when running as module
_parent_dir = Path(__file__).resolve().parent.parent
if str(_parent_dir) not in sys.path:
    sys.path.insert(0, str(_parent_dir))

from PyQt6.QtWidgets import QApplication, QDialog, QVBoxLayout, QLabel, QProgressBar, QMessageBox
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QObject

from music_downloader.ui.app_ui import AppWindow

# Optional runtime bootstrap to ensure ffmpeg/aria2 are available on end-user machines
try:
    from music_downloader.bootstrap_tools import ensure_tools
except Exception:
    ensure_tools = None


class ToolsWorker(QObject):
    finished = pyqtSignal(bool, str)
    progress = pyqtSignal(int, str)  # percent, message

    def run(self):
        try:
            if ensure_tools:
                def _cb(msg: str, pct: int):
                    try:
                        self.progress.emit(pct if pct is not None else -1, msg)
                    except Exception:
                        pass
                ensure_tools("YDM", cb=_cb)
            self.finished.emit(True, "")
        except Exception as e:
            self.finished.emit(False, str(e))


class SetupDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("First-time setup")
        self.setModal(True)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)

        layout = QVBoxLayout(self)
        self._lbl = QLabel(
            "Preparing downloads…\nThis may take a few minutes on first run."
        )
        self._lbl.setWordWrap(True)
        self._bar = QProgressBar()
        self._bar.setRange(0, 0)  # indeterminate until we know size
        layout.addWidget(self._lbl)
        layout.addWidget(self._bar)

        self._thread = QThread(self)
        self._worker = ToolsWorker()
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.finished.connect(self._thread.quit)
        self._thread.start()

    def _on_progress(self, pct: int, msg: str):
        self._lbl.setText(msg)
        if pct is None or pct < 0:
            self._bar.setRange(0, 0)
        else:
            if self._bar.minimum() == 0 and self._bar.maximum() == 0:
                self._bar.setRange(0, 100)
            self._bar.setValue(max(0, min(100, int(pct))))

    def _on_finished(self, ok: bool, err: str):
        if ok:
            self.accept()
        else:
            QMessageBox.critical(self, "Setup failed", f"Couldn't download tools:\n{err}")
            self.reject()


DEFAULT_CONFIG = {
    "download_dir": str(Path.home() / "Downloads" / "MusicDownloader"),
    "default_format": "mp3",  # mp3 | mp4
    "audio_bitrate_kbps": 320,  # 128 | 192 | 320
    "concurrent_downloads": 6,  # Increased default for faster playlists
    "theme": "dark",  # dark | light (light not implemented yet)
}


def load_config(config_path: Path) -> dict:
    if not config_path.exists():
        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_path.write_text(json.dumps(DEFAULT_CONFIG, indent=2), encoding="utf-8")
        return DEFAULT_CONFIG.copy()
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
        # fill missing keys with defaults
        for k, v in DEFAULT_CONFIG.items():
            data.setdefault(k, v)
        return data
    except Exception:
        return DEFAULT_CONFIG.copy()


def save_config(config_path: Path, data: dict) -> None:
    config_path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def resource_path(*parts: str) -> str:
    base = Path(__file__).resolve().parent
    return str((base / "assets" / Path(*parts)).resolve())


def main() -> int:
    # Persistent config path: use %LOCALAPPDATA% when frozen, repo file when running from source
    if getattr(sys, "frozen", False):
        config_dir = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "YDM"
        config_dir.mkdir(parents=True, exist_ok=True)
        config_path = config_dir / "config.json"
    else:
        base_dir = Path(__file__).resolve().parent
        config_path = base_dir / "config.json"

    # Start Qt app early so we can show first-run setup UI
    app = QApplication(sys.argv)
    try:
        app.setApplicationName("YDM YouTube Download Manager")
    except Exception:
        pass

    # First-run setup: download tools without blocking invisibly
    try:
        tools_dir = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "YDM" / "tools"
        need_tools = not (tools_dir / "ffmpeg.exe").exists() or not (tools_dir / "ffprobe.exe").exists()
    except Exception:
        need_tools = False

    if ensure_tools and need_tools:
        dlg = SetupDialog()
        res = dlg.exec()
        if res != QDialog.DialogCode.Accepted:
            return 0

    config = load_config(config_path)

    # Ensure download directory exists
    Path(config["download_dir"]).mkdir(parents=True, exist_ok=True)

    # App icon (optional placeholder)
    icon_path = Path(resource_path("icons", "app.ico"))
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    # Refined minimalistic theme
    app.setStyleSheet("""
        /* Global Styles - Refined Minimal */
        QMainWindow, QWidget {
            background: #121212;
            color: #e0e0e0;
            font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif;
            font-size: 13px;
        }
        
        /* Tabs - Minimal Design */
        QTabWidget::pane {
            border: none;
            background: transparent;
        }
        
        QTabBar {
            background: transparent;
            border-bottom: 1px solid rgba(255, 255, 255, 0.08);
        }
        
        QTabBar::tab {
            background: transparent;
            color: #888;
            padding: 16px 32px;
            margin-right: 4px;
            border: none;
            font-size: 13px;
            font-weight: 500;
            border-bottom: 2px solid transparent;
        }
        
        QTabBar::tab:selected {
            color: #ffffff;
            border-bottom: 2px solid #ffffff;
            font-weight: 600;
        }
        
        QTabBar::tab:hover:!selected {
            color: #b0b0b0;
        }
        
        /* ComboBox - Underline style (like screenshot) */
        QComboBox {
            background: transparent;
            border: none;
            border-bottom: 2px solid rgba(255, 255, 255, 0.18);
            border-radius: 0;
            padding: 6px 28px 6px 6px;
            color: #e0e0e0;
            font-size: 13px;
            min-height: 30px;
        }
        
        QComboBox:hover {
            border-bottom: 2px solid rgba(255, 255, 255, 0.30);
        }
        
        QComboBox:focus {
            border-bottom: 2px solid #ffffff;
        }
        
        QComboBox::drop-down {
            border: none;
            width: 24px;
            padding-right: 6px;
        }
        
        QComboBox::down-arrow {
            image: none;
            width: 0px; height: 0px;
            border-left: 5px solid transparent;
            border-right: 5px solid transparent;
            border-bottom: 6px solid #ffffff; /* white chevron */
        }
        
        QComboBox QAbstractItemView {
            background: #1a1a1a;
            color: #e0e0e0;
            selection-background-color: rgba(255, 255, 255, 0.15);
            selection-color: #ffffff;
            border: 1px solid rgba(255, 255, 255, 0.08);
            border-radius: 6px;
            padding: 4px;
            outline: none;
        }
        
        QComboBox QAbstractItemView::item {
            padding: 8px 12px;
            border-radius: 4px;
            min-height: 28px;
        }
        
        QComboBox QAbstractItemView::item:hover {
            background: rgba(255, 255, 255, 0.08);
        }
        
        /* ScrollBars - Subtle */
        QScrollBar:vertical {
            background: transparent;
            width: 8px;
            margin: 0;
        }
        
        QScrollBar::handle:vertical {
            background: rgba(255, 255, 255, 0.15);
            border-radius: 4px;
            min-height: 20px;
            margin: 2px;
        }
        
        QScrollBar::handle:vertical:hover {
            background: rgba(255, 255, 255, 0.25);
        }
        
        QScrollBar:horizontal {
            background: transparent;
            height: 8px;
        }
        
        QScrollBar::handle:horizontal {
            background: rgba(255, 255, 255, 0.15);
            border-radius: 4px;
            min-width: 20px;
            margin: 2px;
        }
        
        QScrollBar::add-line, QScrollBar::sub-line {
            border: none;
            background: none;
        }
        
        QScrollBar::add-page, QScrollBar::sub-page {
            background: none;
        }

        /* High-contrast focus */
        QPushButton:focus {
            border: 1px solid rgba(255,255,255,0.35);
        }
        *:focus { outline: none; }
    """)

    win = AppWindow(config=config, config_path=config_path)
    win.show()

    rc = app.exec()

    # Save config on exit
    try:
        save_config(config_path, win.get_config())
    except Exception:
        pass

    return rc


if __name__ == "__main__":
    raise SystemExit(main())
