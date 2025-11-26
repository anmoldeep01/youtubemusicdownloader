from __future__ import annotations

import threading
from pathlib import Path
from typing import List, Dict, Optional

import requests
from requests import exceptions
from PyQt6.QtCore import Qt, pyqtSignal, QObject, QSize
from PyQt6.QtGui import QPixmap, QIcon, QCursor
from PyQt6.QtWidgets import QGraphicsOpacityEffect
from PyQt6.QtCore import QPropertyAnimation, QEasingCurve
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QComboBox,
    QProgressBar,
    QFileDialog,
    QMessageBox,
    QScrollArea,
    QGridLayout,
    QFrame,
    QSizePolicy,
    QSpacerItem,
    QToolButton,
    QMenu,
)

from ..core.search import search_youtube
from ..core.downloader import DownloadManager, DownloadJob
from .thumbnail_cache import get_thumbnail_cache
from .circular_progress import CircularProgress
from .components_enhanced import DragDropLineEdit
from .animations import AnimationHelper
import webbrowser


# ---------------- Search Tab ----------------
class SearchTab(QWidget):
    request_download = pyqtSignal(dict, str, int, str, str)  # item, fmt, bitrate, video_quality, audio_quality
    search_results = pyqtSignal(list)

    def __init__(self):
        super().__init__()
        self._results: List[dict] = []
        self._is_searching = False

        root = QVBoxLayout(self)
        root.setContentsMargins(40, 40, 40, 40)
        root.setSpacing(24)

        # Search bar - Minimal design
        search_layout = QHBoxLayout()
        search_layout.setSpacing(12)
        
        self.query = DragDropLineEdit()
        self.query.setPlaceholderText("Search for music or paste YouTube URL...")
        self.query.setMinimumHeight(48)
        self.query.returnPressed.connect(self._do_search)
        self.query.setStyleSheet("""
            QLineEdit {
                border: 1px solid rgba(255, 255, 255, 0.1);
                border-radius: 8px;
                padding: 0 20px;
                font-size: 14px;
                background: rgba(255, 255, 255, 0.03);
                color: #e0e0e0;
            }
            QLineEdit:hover {
                border: 1px solid rgba(255, 255, 255, 0.15);
                background: rgba(255, 255, 255, 0.05);
            }
            QLineEdit:focus {
                border: 1px solid rgba(255, 255, 255, 0.25);
                background: rgba(255, 255, 255, 0.08);
            }
        """)

        self.search_btn = QPushButton("Search")
        self.search_btn.setMinimumHeight(48)
        self.search_btn.setMinimumWidth(100)
        self.search_btn.clicked.connect(self._do_search)
        self.search_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                            stop:0 #1ed760, stop:1 #1db954);
                border: 1px solid rgba(29, 185, 84, 0.4);
                border-radius: 8px;
                color: #0f0f0f;
                font-weight: 700;
                font-size: 14px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                            stop:0 #22e268, stop:1 #20c05c);
                border: 1px solid rgba(29, 185, 84, 0.55);
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                            stop:0 #19a84a, stop:1 #179a44);
                border: 1px solid rgba(29, 185, 84, 0.7);
            }
            QPushButton:disabled {
                background: rgba(29, 185, 84, 0.15);
                color: rgba(255, 255, 255, 0.4);
                border: 1px solid rgba(29, 185, 84, 0.2);
            }
        """)

        search_layout.addWidget(self.query, 1)
        search_layout.addWidget(self.search_btn)
        root.addLayout(search_layout)

        # Quality Controls - Minimal inline design
        quality_layout = QHBoxLayout()
        quality_layout.setSpacing(12)
        
        # Format
        format_label = QLabel("Format")
        format_label.setStyleSheet("color: #888; font-size: 12px; font-weight: 500;")
        self.format_box = QComboBox()
        self.format_box.addItems(["MP3", "MP4"])
        self.format_box.setMinimumWidth(90)
        
        # Video Quality
        video_label = QLabel("Video")
        video_label.setStyleSheet("color: #888; font-size: 12px; font-weight: 500;")
        self.video_quality_box = QComboBox()
        self.video_quality_box.addItems(["Best", "2160p", "1440p", "1080p", "720p", "480p", "360p"])
        self.video_quality_box.setCurrentIndex(0)
        self.video_quality_box.setMinimumWidth(100)
        
        # Audio Quality
        audio_label = QLabel("Audio")
        audio_label.setStyleSheet("color: #888; font-size: 12px; font-weight: 500;")
        self.bitrate_box = QComboBox()
        self.bitrate_box.addItems(["Best", "320", "256", "192", "128"])
        self.bitrate_box.setCurrentIndex(1)
        self.bitrate_box.setMinimumWidth(80)
        
        # Keep reference for compatibility
        self.audio_quality_box = self.bitrate_box

        quality_layout.addWidget(format_label)
        quality_layout.addWidget(self.format_box)
        quality_layout.addSpacing(8)
        quality_layout.addWidget(video_label)
        quality_layout.addWidget(self.video_quality_box)
        quality_layout.addSpacing(8)
        quality_layout.addWidget(audio_label)
        quality_layout.addWidget(self.bitrate_box)
        quality_layout.addStretch()
        root.addLayout(quality_layout)

        # Results/status bar
        status_layout = QHBoxLayout()
        status_layout.setSpacing(12)
        self.results_label = QLabel("")
        self.results_label.setStyleSheet("color:#888;font-size:12px;")
        self.clear_btn = QPushButton("Clear")
        self.clear_btn.setStyleSheet("QPushButton{background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.1);border-radius:6px;padding:6px 12px;color:#ddd;} QPushButton:hover{background:rgba(255,255,255,0.1);} ")
        self.clear_btn.clicked.connect(self._clear_results)
        status_layout.addWidget(self.results_label)
        status_layout.addStretch(1)
        status_layout.addWidget(self.clear_btn)
        root.addLayout(status_layout)

        # Grid container with scroll area - Refined
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("""
            QScrollArea {
                background: transparent;
                border: none;
            }
        """)
        
        self.grid_widget = QWidget()
        self.grid_layout = QGridLayout(self.grid_widget)
        self.grid_layout.setSpacing(16)
        self.grid_layout.setContentsMargins(0, 0, 0, 0)
        
        scroll.setWidget(self.grid_widget)
        root.addWidget(scroll)

        # Signals
        self.search_results.connect(self._on_results)

    def _do_search(self):
        q = self.query.text().strip()
        if not q:
            return
        
        # Set loading state
        self._is_searching = True
        self.search_btn.setEnabled(False)
        self.search_btn.setText("Searching...")
        self.query.setEnabled(False)
        
        # Smart URL detection - check if it's a direct URL
        if self._is_url(q):
            if self._is_playlist_url(q):
                self._handle_playlist_url(q)
            else:
                self._handle_video_url(q)
            return
        
        # Regular search
        # Clear grid layout
        for i in reversed(range(self.grid_layout.count())): 
            widget = self.grid_layout.itemAt(i).widget()
            if widget:
                widget.deleteLater()
        self._results.clear()
        # Show skeleton placeholders
        self._show_skeletons(8)

        def worker():
            try:
                results = search_youtube(q, limit=25)
            except Exception as e:
                results = []
            self.search_results.emit(results)

        threading.Thread(target=worker, daemon=True).start()
    
    def _show_skeletons(self, count: int = 8):
        """Show placeholder skeleton cards while loading."""
        for idx in range(count):
            row = idx // 4
            col = idx % 4
            skel = QFrame()
            skel.setFixedSize(240, 320)
            skel.setStyleSheet("background: rgba(255,255,255,0.03); border-radius:12px; border:1px solid rgba(255,255,255,0.06);")
            lay = QVBoxLayout(skel); lay.setContentsMargins(0,0,0,0); lay.setSpacing(0)
            top = QLabel(); top.setFixedSize(240,180); top.setStyleSheet("background: rgba(255,255,255,0.06); border-top-left-radius:12px; border-top-right-radius:12px;")
            lay.addWidget(top)
            body = QWidget(); bl = QVBoxLayout(body); bl.setContentsMargins(16,16,16,16); bl.setSpacing(8)
            t1 = QLabel(); t1.setFixedHeight(16); t1.setStyleSheet("background: rgba(255,255,255,0.06); border-radius:4px;")
            t2 = QLabel(); t2.setFixedHeight(12); t2.setStyleSheet("background: rgba(255,255,255,0.05); border-radius:4px;")
            bl.addWidget(t1); bl.addWidget(t2); bl.addStretch(1)
            lay.addWidget(body)
            self.grid_layout.addWidget(skel, row, col)
    
    def _is_url(self, text: str) -> bool:
        """Check if text is a URL."""
        return text.startswith(('http://', 'https://', 'www.', 'youtu.be/', 'youtube.com/'))
    
    def _is_playlist_url(self, url: str) -> bool:
        """Check if URL is a playlist."""
        return 'list=' in url or '/playlist' in url
    
    def _handle_video_url(self, url: str):
        """Handle direct video URL - add to results and auto-download."""
        from yt_dlp import YoutubeDL
        
        self.search_btn.setEnabled(False)
        
        def worker():
            try:
                ydl_opts = {'quiet': True, 'skip_download': True, 'no_warnings': True}
                with YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(url, download=False)
                    item = {
                        "id": info.get("id"),
                        "title": info.get("title"),
                        "duration": info.get("duration"),
                        "duration_str": self._format_duration(info.get("duration")),
                        "channel": info.get("uploader") or info.get("channel"),
                        "thumbnail": info.get("thumbnail"),
                        "webpage_url": url,
                    }
                    # Auto-download
                    fmt = self.format_box.currentText().lower()
                    bitrate = int(self.bitrate_box.currentText().split()[0])
                    video_quality = self._parse_video_quality(self.video_quality_box.currentText())
                    audio_quality = self._parse_audio_quality(self.audio_quality_box.currentText())
                    self.request_download.emit(item, fmt, bitrate, video_quality, audio_quality)
                    self.search_results.emit([item])
            except Exception as e:
                print(f"Error fetching video: {e}")
                self.search_results.emit([])
        
        threading.Thread(target=worker, daemon=True).start()
    
    def _handle_playlist_url(self, url: str):
        """Handle playlist URL - extract all videos and queue downloads."""
        from yt_dlp import YoutubeDL
        import concurrent.futures
        
        self.search_btn.setEnabled(False)
        # Clear grid layout for search tab
        for i in reversed(range(self.grid_layout.count())): 
            widget = self.grid_layout.itemAt(i).widget()
            if widget:
                widget.deleteLater()
        
        def worker():
            try:
                # Ultra-fast playlist extraction
                ydl_opts = {
                    'quiet': True,
                    'skip_download': True,
                    'extract_flat': 'in_playlist',  # Fastest extraction mode
                    'no_warnings': True,
                    'playlist_items': None,  # Get all items
                    'lazy_playlist': False,  # Process immediately
                    'ignoreerrors': True,  # Don't stop on individual errors
                    'no_color': True,
                    'socket_timeout': 10,
                }
                with YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(url, download=False)
                    entries = info.get('entries', [])
                    
                    results = []
                    fmt = self.format_box.currentText().lower()
                    bitrate = int(self.bitrate_box.currentText().split()[0])
                    video_quality = self._parse_video_quality(self.video_quality_box.currentText())
                    audio_quality = self._parse_audio_quality(self.audio_quality_box.currentText())
                    
                    # Batch emit downloads for faster processing
                    batch_items = []
                    for entry in entries:
                        if not entry:
                            continue
                        item = {
                            "id": entry.get("id"),
                            "title": entry.get("title") or f"Video {entry.get('id')}",
                            "duration": entry.get("duration"),
                            "duration_str": self._format_duration(entry.get("duration")),
                            "channel": entry.get("uploader") or entry.get("channel"),
                            "thumbnail": entry.get("thumbnail"),
                            "webpage_url": f"https://www.youtube.com/watch?v={entry.get('id')}",
                        }
                        results.append(item)
                        batch_items.append(item)
                        
                        # Emit in batches of 10 for faster UI updates
                        if len(batch_items) >= 10:
                            for batch_item in batch_items:
                                self.request_download.emit(batch_item, fmt, bitrate, video_quality, audio_quality)
                            batch_items = []
                    
                    # Emit remaining items
                    for batch_item in batch_items:
                        self.request_download.emit(batch_item, fmt, bitrate, video_quality, audio_quality)
                    
                    self.search_results.emit(results)
            except Exception as e:
                print(f"Error fetching playlist: {e}")
                self.search_results.emit([])
        
        threading.Thread(target=worker, daemon=True).start()
    
    def _format_duration(self, seconds):
        """Format duration in seconds to HH:MM:SS or MM:SS."""
        if not seconds:
            return ""
        s = int(seconds)
        h, rem = divmod(s, 3600)
        m, s = divmod(rem, 60)
        if h:
            return f"{h:d}:{m:02d}:{s:02d}"
        return f"{m:d}:{s:02d}"

    def _on_results(self, results: List[dict]):
        self._results = results
        
        # Reset loading state
        self._is_searching = False
        self.search_btn.setEnabled(True)
        self.search_btn.setText("Search")
        self.query.setEnabled(True)
        
        # Clear existing grid items
        for i in reversed(range(self.grid_layout.count())): 
            widget = self.grid_layout.itemAt(i).widget()
            if widget:
                widget.deleteLater()
        
        # Update results label
        try:
            self.results_label.setText(f"{len(results)} results")
        except Exception:
            pass
        
        if not results:
            # Show empty state for no results
            empty_widget = QWidget()
            empty_layout = QVBoxLayout(empty_widget)
            empty_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_layout.setSpacing(15)
            
            icon = QLabel("❌")
            icon.setStyleSheet("font-size: 64px;")
            icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_layout.addWidget(icon)
            
            title = QLabel("No results found")
            title.setStyleSheet("""
                color: #e8e8e8;
                font-size: 20px;
                font-weight: 600;
            """)
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_layout.addWidget(title)
            
            subtitle = QLabel("Try a different search term or check the URL")
            subtitle.setStyleSheet("""
                color: #888;
                font-size: 13px;
            """)
            subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_layout.addWidget(subtitle)
            
            self.grid_layout.addWidget(empty_widget, 0, 0, 1, 4, Qt.AlignmentFlag.AlignCenter)
            return
        
        # Add cards to grid (4 columns) and collect them for animation
        cards = []
        for idx, item in enumerate(results):
            row = idx // 4
            col = idx % 4
            card = self._create_result_card(item)
            self.grid_layout.addWidget(card, row, col)
            cards.append(card)
        
        # Animate cards appearing with staggered fade-in
        if cards:
            AnimationHelper.stagger_fade_in(cards, delay=30, duration=250)
    
    def _create_result_card(self, item: dict) -> QWidget:
        """Create a refined minimal card for a search result with hover actions and badges."""
        card = QFrame()
        card.setObjectName("resultCard")
        card.setFixedSize(240, 320)
        card.setCursor(Qt.CursorShape.PointingHandCursor)
        card.setStyleSheet("""
            QFrame#resultCard {
                background: rgba(255, 255, 255, 0.03);
                border-radius: 12px;
                border: 1px solid rgba(255, 255, 255, 0.06);
            }
            QFrame#resultCard:hover {
                background: rgba(255, 255, 255, 0.06);
                border: 1px solid rgba(255, 255, 255, 0.12);
            }
        """)
        
        layout = QVBoxLayout(card)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Thumbnail
        thumb_label = QLabel()
        thumb_label.setFixedSize(240, 180)
        thumb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        thumb_label.setStyleSheet("""
            background: rgba(255, 255, 255, 0.02);
            border-top-left-radius: 12px;
            border-top-right-radius: 12px;
        """)
        
        # Badge for duration (top-right)
        duration_badge = QLabel(item.get("duration_str") or "")
        duration_badge.setParent(thumb_label)
        duration_badge.setStyleSheet("color:#eee;background:rgba(0,0,0,0.55);padding:2px 6px;border-radius:10px;font-size:11px;")
        duration_badge.adjustSize()
        duration_badge.move(240 - duration_badge.width() - 10, 8)

        # Load thumbnail asynchronously with caching
        thumb_url = item.get("thumbnail")
        if thumb_url:
            cache = get_thumbnail_cache()
            
            def on_loaded(pixmap):
                thumb_label.setPixmap(pixmap.scaled(240, 180, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            
            def on_failed():
                thumb_label.setText("")
                thumb_label.setStyleSheet(thumb_label.styleSheet() + "background: rgba(255, 255, 255, 0.02);")
            
            cache.load_async(thumb_url, 240, 180, on_loaded, on_failed)
        else:
            thumb_label.setText("")
            thumb_label.setStyleSheet(thumb_label.styleSheet() + "background: rgba(255, 255, 255, 0.02);")
        
        layout.addWidget(thumb_label)
        
        # Info section
        info_widget = QWidget()
        info_layout = QVBoxLayout(info_widget)
        info_layout.setContentsMargins(16, 16, 16, 16)
        info_layout.setSpacing(8)
        
        # Title
        title = item.get("title") or "Untitled"
        title_label = QLabel(title)
        title_label.setWordWrap(True)
        title_label.setMaximumHeight(40)
        title_label.setStyleSheet("""
            color: #ffffff;
            font-size: 13px;
            font-weight: 600;
        """)
        info_layout.addWidget(title_label)
        
        # Channel and duration
        channel = item.get("channel") or "Unknown"
        duration = item.get("duration_str") or "--:--"
        meta_label = QLabel(f"{channel} • {duration}")
        meta_label.setStyleSheet("""
            color: #888;
            font-size: 12px;
        """)
        info_layout.addWidget(meta_label)
        
        # Hover action row (hidden by default)
        actions = QWidget()
        actions.setVisible(False)
        h = QHBoxLayout(actions)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        btn_mp3 = QPushButton("MP3")
        btn_mp4 = QPushButton("MP4")
        btn_queue = QPushButton("Queue")
        for b in (btn_mp3, btn_mp4, btn_queue):
            b.setStyleSheet("QPushButton{background:rgba(255,255,255,0.08);border:1px solid rgba(255,255,255,0.12);border-radius:6px;color:#e6e6e6;padding:6px 10px;} QPushButton:hover{background:rgba(255,255,255,0.12);} ")
        h.addWidget(btn_mp3); h.addWidget(btn_mp4); h.addWidget(btn_queue); h.addStretch(1)
        info_layout.addWidget(actions)

        info_layout.addStretch()
        layout.addWidget(info_widget)
        
        # Click handler (default action)
        card.mousePressEvent = lambda e: self._on_card_click(item)

        # Hover events show/hide actions
        def enter_event(_):
            actions.setVisible(True)
        def leave_event(_):
            actions.setVisible(False)
        card.enterEvent = enter_event
        card.leaveEvent = leave_event

        # Action handlers
        def do_download(fmt: str):
            bitrate_text = self.bitrate_box.currentText()
            bitrate = 320 if bitrate_text == "Best" else int(bitrate_text)
            video_quality = self._parse_video_quality(self.video_quality_box.currentText())
            audio_quality = self._parse_audio_quality(self.audio_quality_box.currentText())
            self.request_download.emit(item, fmt, bitrate, video_quality, audio_quality)
        btn_mp3.clicked.connect(lambda: do_download("mp3"))
        btn_mp4.clicked.connect(lambda: do_download("mp4"))
        btn_queue.clicked.connect(lambda: self._on_card_click(item))

        # Context menu (right click)
        card.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        def on_ctx(pt):
            m = QMenu(card)
            act_copy = m.addAction("Copy URL")
            act_open = m.addAction("Open in YouTube")
            a = m.exec(card.mapToGlobal(pt))
            if a == act_copy:
                try:
                    from PyQt6.QtWidgets import QApplication
                    QApplication.clipboard().setText(item.get("webpage_url") or "")
                except Exception:
                    pass
            elif a == act_open:
                url = item.get("webpage_url") or ""
                if url:
                    webbrowser.open(url)
        card.customContextMenuRequested.connect(on_ctx)
        
        return card
    
    def _on_card_click(self, item: dict):
        """Handle card click to download (uses current selections)."""
        fmt = self.format_box.currentText().lower()
        bitrate_text = self.bitrate_box.currentText()
        bitrate = 320 if bitrate_text == "Best" else int(bitrate_text)
        video_quality = self._parse_video_quality(self.video_quality_box.currentText())
        audio_quality = self._parse_audio_quality(self.audio_quality_box.currentText())
        self.request_download.emit(item, fmt, bitrate, video_quality, audio_quality)
    
    def _parse_video_quality(self, text: str) -> str:
        """Parse video quality from dropdown text."""
        if "Best" in text:
            return "best"
        # Extract number from text like "2160p (4K)"
        return text.split("p")[0]

    def _parse_audio_quality(self, text: str) -> str:
        """Parse audio quality from dropdown text."""
        if "Best" in text:
            return "best"
        return text

    def _clear_results(self):
        for i in reversed(range(self.grid_layout.count())):
            w = self.grid_layout.itemAt(i).widget()
            if w:
                w.deleteLater()
        self._results.clear()
        self.results_label.setText("")



# ---------------- Downloads Tab ----------------
class DownloadsTab(QWidget):
    def __init__(self, manager: DownloadManager):
        super().__init__()
        self.manager = manager
        self._rows = []  # list of tuples (row, lwi)
        
        root = QVBoxLayout(self)
        root.setContentsMargins(40, 40, 40, 40)
        root.setSpacing(16)
        
        # Header - Minimal
        header_layout = QHBoxLayout()
        header = QLabel("Downloads")
        header.setStyleSheet("""
            color: #ffffff;
            font-size: 24px;
            font-weight: 600;
            padding: 0;
        """)
        header_layout.addWidget(header)
        header_layout.addStretch(1)
        # Filters
        self.filter_box = QComboBox(); self.filter_box.addItems(["All", "Active", "Done", "Failed"])
        self.filter_box.currentTextChanged.connect(self._apply_filter)
        self.summary = QLabel("")
        self.summary.setStyleSheet("color:#888;font-size:12px;")
        header_layout.addWidget(self.summary)
        header_layout.addSpacing(12)
        header_layout.addWidget(self.filter_box)
        root.addLayout(header_layout)
        
        # Downloads list
        self.list = QListWidget()
        self.list.setSpacing(12)
        self.list.setStyleSheet("""
            QListWidget {
                background: transparent;
                border: none;
                outline: none;
            }
            QListWidget::item {
                background: transparent;
                border: none;
                padding: 0;
            }
            QScrollBar:vertical {
                background: #1a1a1a;
                width: 12px;
                border-radius: 6px;
            }
            QScrollBar::handle:vertical {
                background: #3a3a3a;
                border-radius: 6px;
                min-height: 30px;
            }
            QScrollBar::handle:vertical:hover {
                background: #4a4a4a;
            }
        """)
        root.addWidget(self.list)

    def _apply_filter(self, *_):
        mode = self.filter_box.currentText()
        for row, lwi in self._rows:
            show = True
            if mode == "Active":
                show = row.status in {"Starting", "Active", "Paused", "Resumed"}
            elif mode == "Done":
                show = row.status == "Done"
            elif mode == "Failed":
                show = row.status == "Failed"
            lwi.setHidden(not show)
        self._update_summary()

    def _update_summary(self):
        active = sum(1 for r, _ in self._rows if r.status in {"Starting", "Active", "Paused", "Resumed"})
        done = sum(1 for r, _ in self._rows if r.status == "Done")
        failed = sum(1 for r, _ in self._rows if r.status == "Failed")
        # Aggregate speed
        total_mbps = sum((r.last_speed_mbps or 0.0) for r, _ in self._rows if r.status in {"Starting", "Active", "Paused", "Resumed"})
        self.summary.setText(f"Active: {active} • Done: {done} • Failed: {failed} • Speed: {total_mbps:.2f} MB/s")

    def enqueue_download(self, item: dict, fmt: str, bitrate_kbps: int, 
                        video_quality: str = "best", audio_quality: str = "best"):
        print(f"enqueue_download called")
        job = self.manager.create_job(item, fmt, bitrate_kbps, video_quality, audio_quality)
        print(f"Job created: {job.title}")
        row = DownloadRow(job, self.manager)
        print(f"DownloadRow created")
        lwi = QListWidgetItem()
        lwi.setSizeHint(row.sizeHint())
        self.list.addItem(lwi)
        print(f"Item added to list")
        self.list.setItemWidget(lwi, row)
        print(f"Widget set for item")
        # Track row for filters/summary
        self._rows.append((row, lwi))
        # Connect signals after widget is in UI
        row.connect_signals()
        row.status_changed.connect(lambda _s: self._update_summary())
        print(f"Signals connected")
        self.manager.submit(job)
        print(f"Job submitted to manager")
        self._update_summary()
        return job


class DownloadRow(QWidget):
    status_changed = pyqtSignal(str)
    def __init__(self, job: DownloadJob, manager: DownloadManager):
        super().__init__()
        self.job = job
        self.manager = manager
        self.status = "Starting"
        self.last_speed_mbps: float | None = 0.0
        self._last_path: str | None = None
        self._failed = False
        
        # Refined minimal card container
        self.setStyleSheet("""
            QWidget {
                background: rgba(255, 255, 255, 0.03);
                border-radius: 8px;
                border: 1px solid rgba(255, 255, 255, 0.06);
            }
            QWidget:hover {
                background: rgba(255, 255, 255, 0.05);
                border: 1px solid rgba(255, 255, 255, 0.1);
            }
        """)

        # Main horizontal layout with circular progress on left
        main_h = QHBoxLayout(self)
        main_h.setContentsMargins(20, 16, 20, 16)
        main_h.setSpacing(16)
        
        # Circular progress indicator
        self.circular_progress = CircularProgress(size=70)
        main_h.addWidget(self.circular_progress)
        
        # Info section (vertical layout)
        v = QVBoxLayout()
        v.setSpacing(8)
        main_h.addLayout(v)
        
        # Title
        self.title = QLabel(job.title)
        self.title.setStyleSheet("""
            color: #ffffff;
            font-size: 14px;
            font-weight: 600;
        """)
        v.addWidget(self.title)
        
        # Metadata
        self.meta = QLabel(job.subtitle)
        self.meta.setStyleSheet("""
            color: #888;
            font-size: 12px;
            font-weight: 400;
        """)
        v.addWidget(self.meta)
        
        # Minimal progress bar
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setFixedHeight(4)
        self.progress.setTextVisible(False)
        self.progress.setStyleSheet("""
            QProgressBar {
                background: rgba(255, 255, 255, 0.08);
                border-radius: 2px;
                border: none;
            }
            QProgressBar::chunk {
                background: #ffffff;
                border-radius: 2px;
            }
        """)
        v.addWidget(self.progress)
        
        # Info label
        self.info = QLabel("Initializing...")
        self.info.setStyleSheet("""
            color: #888;
            font-size: 12px;
            font-weight: 400;
        """)
        v.addWidget(self.info)

        # Modern action buttons
        hbtn = QHBoxLayout()
        hbtn.setSpacing(10)
        
        btn_style = """
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                            stop:0 #1ed760, stop:1 #1db954);
                border: 1px solid rgba(29, 185, 84, 0.45);
                border-radius: 6px;
                color: #0f0f0f;
                padding: 6px 14px;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                            stop:0 #22e268, stop:1 #20c05c);
                border: 1px solid rgba(29, 185, 84, 0.6);
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                            stop:0 #19a84a, stop:1 #179a44);
                border: 1px solid rgba(29, 185, 84, 0.75);
            }
            QPushButton:disabled {
                background: rgba(29, 185, 84, 0.12);
                color: rgba(255, 255, 255, 0.5);
                border: 1px solid rgba(29, 185, 84, 0.2);
            }
        """
        
        self.pause_btn = QPushButton("Pause")
        self.pause_btn.setStyleSheet(btn_style)
        
        self.resume_btn = QPushButton("Resume")
        self.resume_btn.setStyleSheet(btn_style)
        
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setStyleSheet("""
            QPushButton {
                background: rgba(255, 255, 255, 0.05);
                border: 1px solid rgba(255, 100, 100, 0.3);
                border-radius: 6px;
                color: #ff6b6b;
                padding: 6px 14px;
                font-size: 12px;
                font-weight: 500;
            }
            QPushButton:hover {
                background: rgba(255, 100, 100, 0.1);
                border: 1px solid rgba(255, 100, 100, 0.4);
            }
        """)
        
        self.open_btn = QPushButton("Open")
        self.open_btn.setStyleSheet(btn_style)

        hbtn.addWidget(self.pause_btn)
        hbtn.addWidget(self.resume_btn)
        hbtn.addWidget(self.cancel_btn)
        hbtn.addStretch()
        # Overflow menu
        self.more_btn = QToolButton()
        self.more_btn.setText("⋯")
        self.more_btn.setStyleSheet("QToolButton{background:rgba(255,255,255,0.05);border:1px solid rgba(255,255,255,0.12);border-radius:6px;padding:6px;} QToolButton:hover{background:rgba(255,255,255,0.1);} ")
        hbtn.addWidget(self.more_btn)
        v.addLayout(hbtn)

        # Build menu
        menu = QMenu(self)
        act_reveal = menu.addAction("Reveal file")
        act_retry = menu.addAction("Retry")
        act_copy = menu.addAction("Copy path")
        self.more_btn.clicked.connect(lambda: menu.exec(QCursor.pos()))

        def on_menu(action):
            if action == act_reveal and self._last_path:
                try:
                    import os
                    os.startfile(Path(self._last_path).parent)
                except Exception:
                    pass
            elif action == act_retry:
                self._failed = False
                self.manager.submit(self.job)
            elif action == act_copy and self._last_path:
                from PyQt6.QtWidgets import QApplication
                QApplication.clipboard().setText(self._last_path)
        menu.triggered.connect(on_menu)

        print("Connecting button signals...")
        self.pause_btn.clicked.connect(lambda: self.manager.pause(job.id))
        self.resume_btn.clicked.connect(lambda: self.manager.resume(job.id))
        self.cancel_btn.clicked.connect(lambda: self.manager.cancel(job.id))
        self.open_btn.clicked.connect(self._open_folder)
        print("Button signals connected")
    
    def connect_signals(self):
        """Connect job signals after widget is added to UI."""
        print("Connecting job signals...")
        # Signals - use queued connections for thread safety
        self.job.sig_progress.connect(self._on_progress, Qt.ConnectionType.QueuedConnection)
        self.job.sig_done.connect(self._on_done, Qt.ConnectionType.QueuedConnection)
        self.job.sig_error.connect(self._on_error, Qt.ConnectionType.QueuedConnection)
        self.job.sig_status.connect(self._on_status, Qt.ConnectionType.QueuedConnection)
        print("Job signals connected")

    def _on_progress(self, pct: int, speed: str, eta: str, size: str):
        self.progress.setValue(max(0, min(100, pct)))
        self.circular_progress.set_progress(pct)  # Update circular progress
        self.info.setText(f"{pct}% • {speed} • {size} • ETA {eta}")
        # Parse speed like "1.23 MB/s"
        try:
            if speed and "MB/s" in speed:
                self.last_speed_mbps = float(speed.split(" ")[0])
        except Exception:
            pass
        self.status = "Active"
        self.status_changed.emit(self.status)
        self.info.setStyleSheet("""
            color: #b0b0b0;
            font-size: 12px;
            font-weight: 400;
        """)

    def _on_done(self, path: str):
        self._last_path = path
        self.status = "Done"
        self.status_changed.emit(self.status)
        self.info.setText("Completed")
        self.progress.setValue(100)
        self.circular_progress.set_progress(100)  # Complete
        self.info.setStyleSheet("""
            color: #888;
            font-size: 12px;
            font-weight: 400;
        """)

    def _on_error(self, msg: str):
        self._failed = True
        self.status = "Failed"
        self.status_changed.emit(self.status)
        self.info.setText(f"Error: {msg}")
        self.info.setStyleSheet("""
            color: #ff6b6b;
            font-size: 12px;
            font-weight: 400;
        """)

    def _on_status(self, msg: str):
        if "Paused" in msg:
            self.status = "Paused"
            self.info.setText("Paused")
        elif "Starting" in msg or "Converting" in msg:
            self.status = "Starting"
            self.info.setText(msg)
        elif "Resumed" in msg:
            self.status = "Resumed"
            self.info.setText("Resumed")
        elif "Canceled" in msg:
            self.status = "Canceled"
            self.info.setText("Canceled")
        else:
            self.info.setText(msg)
        self.status_changed.emit(self.status)

    def _open_folder(self):
        outdir = Path(self.job.outdir)
        try:
            if outdir.exists():
                # Windows Explorer
                import os
                os.startfile(outdir)  # type: ignore[attr-defined]
        except Exception:
            pass


# ---------------- Settings Tab ----------------
class SettingsTab(QWidget):
    config_changed = pyqtSignal(dict)

    def __init__(self, config: Dict):
        super().__init__()
        self._config = dict(config)

        root = QVBoxLayout(self)
        root.setContentsMargins(40, 40, 40, 40)
        root.setSpacing(24)

        # Header
        header = QLabel("Settings")
        header.setStyleSheet("""
            color: #ffffff;
            font-size: 24px;
            font-weight: 600;
            padding: 0;
        """)
        root.addWidget(header)

        # Preferences card with responsive grid
        pref_group = self._create_group("Preferences")
        grid = QGridLayout(pref_group)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(14)

        # Column layout: [Label][Control] | spacer | [Label][Control]
        # Make control columns expand
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(4, 1)

        # Download folder row (spans full width)
        dl_label = QLabel("Download Folder")
        dl_label.setStyleSheet("color: #b0b0b0; font-size: 13px; font-weight: 500;")
        dl_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        dl_label.setMinimumWidth(160)

        self.download_dir_label = QLabel(self._config.get("download_dir", ""))
        self.download_dir_label.setStyleSheet(
            "color: #e0e0e0; font-size: 12px; padding: 10px;"
            "background: rgba(255, 255, 255, 0.03);"
            "border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 6px;"
        )
        self.download_dir_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        browse = QPushButton("Browse")
        browse.setStyleSheet(self._button_style())
        browse.setMinimumHeight(36)
        browse.clicked.connect(self._pick_dir)

        grid.addWidget(dl_label, 0, 0)
        grid.addWidget(self.download_dir_label, 0, 1, 1, 3)
        grid.addWidget(browse, 0, 4)

        # Row 1: Default Format | Audio Bitrate
        fmt_label = QLabel("Default Format")
        fmt_label.setStyleSheet("color: #b0b0b0; font-size: 13px; font-weight: 500;")
        fmt_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        fmt_label.setMinimumWidth(160)

        self.default_format = QComboBox()
        self.default_format.setMinimumHeight(36)
        self.default_format.setMinimumWidth(160)
        self.default_format.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.default_format.addItems(["mp3", "mp4"])
        self.default_format.setCurrentText(self._config.get("default_format", "mp3"))

        bitrate_label = QLabel("Audio Bitrate")
        bitrate_label.setStyleSheet("color: #b0b0b0; font-size: 13px; font-weight: 500;")
        bitrate_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        bitrate_label.setMinimumWidth(160)

        self.bitrate = QComboBox()
        self.bitrate.setMinimumHeight(36)
        self.bitrate.setMinimumWidth(160)
        self.bitrate.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.bitrate.addItems(["128 kbps", "192 kbps", "320 kbps"])
        self.bitrate.setCurrentText(f"{self._config.get('audio_bitrate_kbps', 320)} kbps")

        grid.addWidget(fmt_label, 1, 0)
        grid.addWidget(self.default_format, 1, 1)
        grid.addItem(QSpacerItem(16, 0, QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Minimum), 1, 2)
        grid.addWidget(bitrate_label, 1, 3)
        grid.addWidget(self.bitrate, 1, 4)

        # Row 2: Concurrent Downloads | Theme
        conc_label = QLabel("Concurrent Downloads")
        conc_label.setStyleSheet("color: #b0b0b0; font-size: 13px; font-weight: 500;")
        conc_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        conc_label.setMinimumWidth(160)

        self.concurrent = QComboBox()
        self.concurrent.setMinimumHeight(36)
        self.concurrent.setMinimumWidth(160)
        self.concurrent.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.concurrent.addItems(["1", "2", "3", "4", "6", "8", "10", "12", "16", "20", "24", "32"])
        self.concurrent.setCurrentText(str(self._config.get("concurrent_downloads", 16)))

        theme_label = QLabel("Theme")
        theme_label.setStyleSheet("color: #b0b0b0; font-size: 13px; font-weight: 500;")
        theme_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        theme_label.setMinimumWidth(160)

        self.theme_box = QComboBox()
        self.theme_box.setMinimumHeight(36)
        self.theme_box.setMinimumWidth(160)
        self.theme_box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.theme_box.addItems(["Dark", "AMOLED"])
        current_theme = self._config.get("theme", "dark").lower()
        theme_map = {"dark": "Dark", "amoled": "AMOLED"}
        self.theme_box.setCurrentText(theme_map.get(current_theme, "Dark"))

        grid.addWidget(conc_label, 2, 0)
        grid.addWidget(self.concurrent, 2, 1)
        grid.addItem(QSpacerItem(16, 0, QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Minimum), 2, 2)
        grid.addWidget(theme_label, 2, 3)
        grid.addWidget(self.theme_box, 2, 4)

        root.addWidget(pref_group)

        # Apply Button
        self.apply_btn = QPushButton("Apply Changes")
        self.apply_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                            stop:0 #1ed760, stop:1 #1db954);
                border: 1px solid rgba(29, 185, 84, 0.5);
                border-radius: 8px;
                color: #0f0f0f;
                padding: 12px 24px;
                font-size: 14px;
                font-weight: 700;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                            stop:0 #22e268, stop:1 #20c05c);
                border: 1px solid rgba(29, 185, 84, 0.65);
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                            stop:0 #19a84a, stop:1 #179a44);
                border: 1px solid rgba(29, 185, 84, 0.8);
            }
        """)
        self.apply_btn.setMinimumHeight(44)
        self.apply_btn.clicked.connect(self._apply)
        root.addWidget(self.apply_btn)

        # Status message for saves
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color: #888; font-size: 12px;")
        root.addWidget(self.status_label)

        root.addStretch(1)
    
    def _create_group(self, title: str) -> QFrame:
        group = QFrame()
        group.setStyleSheet("""
            QFrame { background: transparent; border: none; padding: 0; }
        """)
        return group

    def _button_style(self) -> str:
        return """
            QPushButton {
                background: rgba(29, 185, 84, 0.12);
                border: 1px solid rgba(29, 185, 84, 0.35);
                border-radius: 6px;
                color: #1ed760;
                padding: 8px 16px;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton:hover {
                background: rgba(29, 185, 84, 0.18);
                border: 1px solid rgba(29, 185, 84, 0.5);
            }
        """

    def _pick_dir(self):
        cur = self.download_dir_label.text() or str(Path.home())
        sel = QFileDialog.getExistingDirectory(self, "Select Download Folder", cur)
        if sel:
            self.download_dir_label.setText(sel)

    def set_status(self, text: str, ok: bool = True):
        color = "#5ad786" if ok else "#ff6b6b"
        self.status_label.setStyleSheet(f"color: {color}; font-size: 12px;")
        self.status_label.setText(text)

    def _apply(self):
        # Temporary UI feedback
        self.apply_btn.setEnabled(False)
        self.set_status("Applying…", ok=True)
        self.config_changed.emit(self.current_settings())
        self.apply_btn.setEnabled(True)

    def current_settings(self) -> Dict:
        theme_map = {"Dark": "dark", "AMOLED": "amoled"}
        return {
            "download_dir": self.download_dir_label.text(),
            "default_format": self.default_format.currentText(),
            "audio_bitrate_kbps": int(self.bitrate.currentText().split()[0]),
            "concurrent_downloads": int(self.concurrent.currentText()),
            "theme": theme_map.get(self.theme_box.currentText(), "dark"),
        }


# -------------- Helpers --------------
def _load_pixmap(url: str, w: int, h: int) -> Optional[QPixmap]:
    """Load pixmap from URL with better timeout and error handling."""
    if not url:
        return None
    try:
        # Use shorter timeout and verify SSL
        r = requests.get(url, timeout=3, verify=True)
        r.raise_for_status()
        pix = QPixmap()
        pix.loadFromData(r.content)
        if not pix.isNull():
            return pix.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    except (exceptions.RequestException, exceptions.Timeout, exceptions.ConnectionError) as e:
        # Silently fail for network issues to avoid cluttering console
        pass
    except Exception as e:
        # Log unexpected errors
        print(f"Thumbnail load error: {e}")
    return None
