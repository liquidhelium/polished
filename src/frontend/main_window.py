import sys
import json
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                               QPlainTextEdit, QPushButton, QLabel, QFileDialog, QSplitter, 
                               QMessageBox, QDialog, QLineEdit, QFormLayout, QProgressBar, 
                               QTextBrowser, QFrame, QMenuBar, QMenu, QStatusBar, QScrollArea, QSizePolicy,
                               QSpinBox)
from PySide6.QtCore import Qt, QThread, Signal, QSettings, QSize
from PySide6.QtGui import QFont, QAction, QIcon, QColor, QPalette

from src.backend.llm_client import LQAClient
from src.utils.subtitle_parser import load_file_content
from src.utils.alignment import align_subtitles

class AnalysisWorker(QThread):
    chunk_started = Signal(int)
    chunk_finished = Signal(int, dict, dict) # index, result, usage
    chunk_failed = Signal(int, str)
    finished = Signal()
    error = Signal(str)

    def __init__(self, api_key, base_url, model, chunks, start_index=0):
        super().__init__()
        self.api_key = api_key
        self.base_url = base_url
        self.model = model
        self.chunks = chunks # List of (block_list, chunk_real_index) tuples
        self.start_index = start_index

    def run(self):
        try:
            client = LQAClient(api_key=self.api_key, base_url=self.base_url, model=self.model)
            
            for blocks, real_index in self.chunks:
                self.chunk_started.emit(real_index)
                try:
                    # Serialize aligned blocks for LLM
                    source_text = ""
                    target_text = ""
                    
                    for i, block in enumerate(blocks):
                        # Use the original block ID if possible, or just relative
                        # Let's use the index from the block data if available, or calculate it
                        # But here we just need text.
                        source_text += f"Block {block.get('id', '?')}:\n"
                        for s in block['source']:
                            source_text += f"[{s['start']} --> {s['end']}] {s['text']}\n"
                        source_text += "\n"
                        
                        target_text += f"Block {block.get('id', '?')}:\n"
                        for t in block['target']:
                            target_text += f"[{t['start']} --> {t['end']}] {t['text']}\n"
                        target_text += "\n"

                    result_data = client.analyze_translation(source_text, target_text)
                    
                    content = result_data.get("content", {})
                    usage = result_data.get("usage", {})
                    
                    self.chunk_finished.emit(real_index, content, usage)
                    
                except Exception as e:
                    self.chunk_failed.emit(real_index, str(e))
            
        except Exception as e:
            self.error.emit(str(e))
        
        self.finished.emit()

class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.resize(400, 250)
        
        self.settings = QSettings("PolishedLQA", "Config")
        
        layout = QFormLayout()
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)
        
        self.api_key_edit = QLineEdit(self.settings.value("api_key", ""))
        self.api_key_edit.setEchoMode(QLineEdit.Password)
        self.api_key_edit.setPlaceholderText("sk-...")
        layout.addRow("API Key:", self.api_key_edit)
        
        self.base_url_edit = QLineEdit(self.settings.value("base_url", "https://api.openai.com/v1"))
        self.base_url_edit.setPlaceholderText("https://api.openai.com/v1")
        layout.addRow("Base URL:", self.base_url_edit)
        
        self.model_edit = QLineEdit(self.settings.value("model", "gpt-3.5-turbo"))
        self.model_edit.setPlaceholderText("gpt-3.5-turbo")
        layout.addRow("Model:", self.model_edit)
        
        self.batch_size_spin = QSpinBox()
        self.batch_size_spin.setRange(1, 100)
        self.batch_size_spin.setValue(int(self.settings.value("batch_size", 10)))
        layout.addRow("Batch Size (Blocks):", self.batch_size_spin)
        
        self.save_btn = QPushButton("Save Configuration")
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.setStyleSheet("""
            QPushButton {
                background-color: #007ACC;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #005999;
            }
        """)
        self.save_btn.clicked.connect(self.save_settings)
        layout.addRow(self.save_btn)
        
        self.setLayout(layout)
        
    def save_settings(self):
        self.settings.setValue("api_key", self.api_key_edit.text())
        self.settings.setValue("base_url", self.base_url_edit.text())
        self.settings.setValue("model", self.model_edit.text())
        self.settings.setValue("batch_size", self.batch_size_spin.value())
        self.accept()

class AnalysisChunkWidget(QWidget):
    retry_requested = Signal(int) # chunk_index

    def __init__(self, chunk_index, blocks, parent=None):
        super().__init__(parent)
        self.chunk_index = chunk_index
        self.blocks = blocks
        
        # Calculate start and end block IDs for display
        start_id = blocks[0].get('id', '?')
        end_id = blocks[-1].get('id', '?')
        
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 10)
        self.layout.setSpacing(0)
        
        # Header
        self.header = QFrame()
        self.header.setStyleSheet("background-color: #e0e0e0; border: 1px solid #ccc; border-radius: 4px 4px 0 0;")
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(10, 5, 10, 5)
        
        self.title_label = QLabel(f"Blocks {start_id} - {end_id}")
        self.title_label.setStyleSheet("font-weight: bold; color: #333;")
        header_layout.addWidget(self.title_label)
        
        self.status_label = QLabel("Pending")
        self.status_label.setStyleSheet("color: #666; font-style: italic;")
        header_layout.addWidget(self.status_label)
        
        self.usage_label = QLabel("")
        self.usage_label.setStyleSheet("color: #0056b3; font-size: 11px;")
        header_layout.addWidget(self.usage_label)
        
        header_layout.addStretch()
        
        self.retry_btn = QPushButton("Retry")
        self.retry_btn.setVisible(False)
        self.retry_btn.setCursor(Qt.PointingHandCursor)
        self.retry_btn.setStyleSheet("background-color: #dc3545; color: white; border: none; padding: 2px 8px; border-radius: 3px;")
        self.retry_btn.clicked.connect(lambda: self.retry_requested.emit(self.chunk_index))
        header_layout.addWidget(self.retry_btn)
        
        self.layout.addWidget(self.header)
        
        # Content
        self.content_view = QTextBrowser()
        self.content_view.setFrameShape(QFrame.Box)
        self.content_view.setFrameShadow(QFrame.Plain)
        self.content_view.setStyleSheet("border: 1px solid #ccc; border-top: none; border-radius: 0 0 4px 4px; background-color: #fafafa;")
        self.content_view.setOpenExternalLinks(True)
        self.content_view.setMinimumHeight(100)
        self.layout.addWidget(self.content_view)
        
    def set_status(self, status, color="#666"):
        self.status_label.setText(status)
        self.status_label.setStyleSheet(f"color: {color}; font-weight: bold;")
        
    def set_usage(self, usage):
        total = usage.get("total_tokens", 0)
        self.usage_label.setText(f"Tokens: {total}")
        
    def set_result(self, result, usage):
        self.set_usage(usage)
        self.set_status("Completed", "green")
        self.retry_btn.setVisible(False)
        
        html = """
        <style>
            body { font-family: 'Segoe UI', sans-serif; color: #333; margin: 0; padding: 5px; }
            .card { background-color: white; border: 1px solid #eee; border-radius: 4px; margin-bottom: 10px; padding: 10px; }
            .header { display: flex; justify-content: space-between; margin-bottom: 5px; border-bottom: 1px solid #f0f0f0; padding-bottom: 5px; }
            .score-high { color: #28a745; font-weight: bold; }
            .score-med { color: #ffc107; font-weight: bold; }
            .score-low { color: #dc3545; font-weight: bold; }
            .badge { display: inline-block; padding: 2px 6px; font-size: 10px; font-weight: 600; border-radius: 3px; margin-right: 4px; }
            .badge-issue { background-color: #ffebee; color: #c62828; border: 1px solid #ffcdd2; }
            .label { font-weight: 600; font-size: 11px; color: #888; margin-bottom: 2px; display: block; }
            .text-block { background-color: #f9f9f9; padding: 6px; border-radius: 3px; margin-bottom: 8px; font-size: 12px; line-height: 1.4; }
            .critique { color: #555; font-style: italic; margin-bottom: 8px; font-size: 12px; }
            .suggestion { background-color: #e8f5e9; padding: 6px; border-left: 3px solid #28a745; color: #1b5e20; font-size: 12px; }
            .reason { font-size: 11px; color: #666; margin-top: 4px; }
        </style>
        """
        
        # Overall Evaluation
        if "overall_evaluation" in result:
            overall = result.get("overall_evaluation", "")
            html += f"<div class='card' style='background-color: #e3f2fd; border-color: #90caf9;'>"
            html += f"<b style='color: #1565c0;'>Chunk Evaluation:</b> {overall}"
            html += "</div>"
        
        # Sentence Analysis
        sentences = result.get("sentence_analysis", [])
        if not sentences:
            html += "<p style='padding:10px; color:#666;'>No specific issues found in this chunk.</p>"
        else:
            for item in sentences:
                score = item.get("score", 0)
                if score >= 8: score_class = "score-high"
                elif score >= 6: score_class = "score-med"
                else: score_class = "score-low"
                
                issues = item.get("issues", [])
                issues_html = ""
                for issue in issues:
                    issues_html += f"<span class='badge badge-issue'>{issue}</span>"
                
                html += f"<div class='card'>"
                html += f"<div class='header'>"
                html += f"<span><b>ID: {item.get('id', '?')}</b></span>"
                html += f"<span class='{score_class}'>Score: {score}/10</span>"
                html += f"</div>"
                
                html += f"<span class='label'>SOURCE</span>"
                html += f"<div class='text-block'>{item.get('source', '')}</div>"
                
                html += f"<span class='label'>TARGET</span>"
                html += f"<div class='text-block'>{item.get('target', '')}</div>"
                
                if issues:
                    html += f"<div style='margin-bottom: 8px;'>{issues_html}</div>"
                
                html += f"<div class='critique'>{item.get('critique', '')}</div>"
                
                if item.get('suggestion'):
                    html += f"<div class='suggestion'>"
                    html += f"<b>Suggestion:</b> {item.get('suggestion', '')}"
                    if item.get('reason'):
                        html += f"<div class='reason'><b>Why:</b> {item.get('reason', '')}</div>"
                    html += f"</div>"
                
                html += "</div>"
                
        self.content_view.setHtml(html)
        # Attempt to resize to fit content
        doc_height = self.content_view.document().size().height()
        self.content_view.setMinimumHeight(int(doc_height + 40))
        
    def set_error(self, error_msg):
        self.content_view.setHtml(f"<div style='color:red; padding:10px;'><b>Error:</b> {error_msg}</div>")
        self.retry_btn.setVisible(True)
        self.set_status("Failed", "red")

class SubtitleBlockWidget(QWidget):
    def __init__(self, block_data, parent=None):
        super().__init__(parent)
        self.block_data = block_data
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Source Side
        self.source_container = QWidget()
        self.source_container.setStyleSheet("background-color: #ffffff; border-right: 1px solid #e0e0e0;")
        source_layout = QVBoxLayout(self.source_container)
        source_layout.setContentsMargins(5, 5, 5, 5)
        source_layout.setSpacing(2)
        
        for sub in block_data['source']:
            lbl = QLabel(f"[{sub['start']}]\n{sub['text']}")
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color: #333; font-family: 'Segoe UI'; font-size: 13px; padding: 4px; background-color: #f9f9f9; border-radius: 3px;")
            source_layout.addWidget(lbl)
        source_layout.addStretch()
        
        # Target Side
        self.target_container = QWidget()
        self.target_container.setStyleSheet("background-color: #ffffff;")
        target_layout = QVBoxLayout(self.target_container)
        target_layout.setContentsMargins(5, 5, 5, 5)
        target_layout.setSpacing(2)
        
        for sub in block_data['target']:
            lbl = QLabel(f"[{sub['start']}]\n{sub['text']}")
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color: #333; font-family: 'Segoe UI'; font-size: 13px; padding: 4px; background-color: #f0f8ff; border-radius: 3px;")
            target_layout.addWidget(lbl)
        target_layout.addStretch()
        
        layout.addWidget(self.source_container, 1)
        layout.addWidget(self.target_container, 1)
        
        # Add a bottom border to separate blocks
        self.setStyleSheet("SubtitleBlockWidget { border-bottom: 1px solid #cccccc; }")

class SubtitleArea(QScrollArea):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.container = QWidget()
        self.layout = QVBoxLayout(self.container)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)
        self.layout.addStretch() # Push content up
        self.setWidget(self.container)
        
    def clear_blocks(self):
        # Remove all widgets except the stretch at the end
        while self.layout.count() > 1:
            item = self.layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
                
    def add_block(self, block_data):
        widget = SubtitleBlockWidget(block_data)
        self.layout.insertWidget(self.layout.count() - 1, widget)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Polished LQA")
        self.resize(1400, 900)
        
        self.source_subs = []
        self.target_subs = []
        self.aligned_blocks = []
        
        self.setup_ui()
        self.setup_menu()
        self.setup_styles()

    def setup_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Main Splitter
        self.main_splitter = QSplitter(Qt.Horizontal)
        self.main_splitter.setHandleWidth(1)
        self.main_splitter.setStyleSheet("QSplitter::handle { background-color: #e0e0e0; }")
        
        # Left Side: Subtitle Alignment View
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)
        
        # Header for Left Side
        header = QFrame()
        header.setStyleSheet("background-color: #f3f3f3; border-bottom: 1px solid #e0e0e0;")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(10, 5, 10, 5)
        
        self.load_src_btn = QPushButton("Load Source")
        self.load_src_btn.clicked.connect(self.load_source)
        header_layout.addWidget(self.load_src_btn)
        
        self.load_tgt_btn = QPushButton("Load Target")
        self.load_tgt_btn.clicked.connect(self.load_target)
        header_layout.addWidget(self.load_tgt_btn)
        
        header_layout.addStretch()
        left_layout.addWidget(header)
        
        # Subtitle Area (Aligned View)
        self.subtitle_area = SubtitleArea()
        left_layout.addWidget(self.subtitle_area)
        
        self.main_splitter.addWidget(left_widget)
        
        # Analysis Panel
        analysis_widget = QWidget()
        analysis_layout = QVBoxLayout(analysis_widget)
        analysis_layout.setContentsMargins(0, 0, 0, 0)
        analysis_layout.setSpacing(0)
        
        # Analysis Header
        analysis_header = QFrame()
        analysis_header.setObjectName("PanelHeader")
        analysis_header.setStyleSheet("""
            #PanelHeader {
                background-color: #f3f3f3;
                border-bottom: 1px solid #e0e0e0;
                border-left: 1px solid #e0e0e0;
            }
        """)
        ah_layout = QHBoxLayout(analysis_header)
        ah_layout.setContentsMargins(10, 5, 10, 5)
        ah_layout.addWidget(QLabel("LQA ANALYSIS"))
        ah_layout.addStretch()
        
        self.analyze_btn = QPushButton("Run Analysis")
        self.analyze_btn.setCursor(Qt.PointingHandCursor)
        self.analyze_btn.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                color: white;
                border: none;
                padding: 4px 12px;
                border-radius: 3px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #218838;
            }
            QPushButton:disabled {
                background-color: #94d3a2;
            }
        """)
        self.analyze_btn.clicked.connect(self.start_analysis)
        ah_layout.addWidget(self.analyze_btn)
        
        analysis_layout.addWidget(analysis_header)
        
        # Analysis View
        self.analysis_scroll = QScrollArea()
        self.analysis_scroll.setWidgetResizable(True)
        self.analysis_scroll.setFrameShape(QFrame.NoFrame)
        self.analysis_scroll.setStyleSheet("QScrollArea { background-color: #fafafa; border-left: 1px solid #e0e0e0; }")
        
        self.analysis_container = QWidget()
        self.analysis_container.setStyleSheet("background-color: #fafafa;")
        self.analysis_layout = QVBoxLayout(self.analysis_container)
        self.analysis_layout.setContentsMargins(10, 10, 10, 10)
        self.analysis_layout.setSpacing(10)
        self.analysis_layout.addStretch()
        
        self.analysis_scroll.setWidget(self.analysis_container)
        analysis_layout.addWidget(self.analysis_scroll)
        
        self.main_splitter.addWidget(analysis_widget)
        
        # Set initial sizes
        self.main_splitter.setStretchFactor(0, 2) # Editors take more space
        self.main_splitter.setStretchFactor(1, 1) # Analysis takes less
        
        main_layout.addWidget(self.main_splitter)
        
        # Status Bar
        self.status_bar = QStatusBar()
        self.status_bar.setStyleSheet("QStatusBar { background-color: #007ACC; color: white; }")
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Ready")
        
        # Progress Bar in Status Bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumWidth(200)
        self.progress_bar.setMaximumHeight(15)
        self.progress_bar.setVisible(False)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: 1px solid white;
                border-radius: 2px;
                text-align: center;
                background-color: #005999;
            }
            QProgressBar::chunk {
                background-color: white;
            }
        """)
        self.status_bar.addPermanentWidget(self.progress_bar)

    def setup_menu(self):
        menubar = self.menuBar()
        menubar.setStyleSheet("""
            QMenuBar {
                background-color: #f3f3f3;
                border-bottom: 1px solid #e0e0e0;
                color: #333;
            }
            QMenuBar::item {
                padding: 5px 10px;
                background: transparent;
            }
            QMenuBar::item:selected {
                background: #e0e0e0;
            }
        """)
        
        # File Menu
        file_menu = menubar.addMenu("File")
        
        load_src_action = QAction("Load Source...", self)
        load_src_action.triggered.connect(self.load_source)
        file_menu.addAction(load_src_action)
        
        load_tgt_action = QAction("Load Target...", self)
        load_tgt_action.triggered.connect(self.load_target)
        file_menu.addAction(load_tgt_action)
        
        file_menu.addSeparator()
        
        settings_action = QAction("Settings", self)
        settings_action.triggered.connect(self.open_settings)
        file_menu.addAction(settings_action)
        
        file_menu.addSeparator()
        
        exit_action = QAction("Exit", self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)
        
        # View Menu
        view_menu = menubar.addMenu("View")
        # Could add toggle for analysis panel etc.

    def setup_styles(self):
        # Global styles if needed
        pass

    def load_source(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Open Source File", "", "Subtitle/Text Files (*.srt *.txt);;All Files (*)")
        if file_path:
            self.source_subs = load_file_content(file_path)
            self.status_bar.showMessage(f"Loaded source: {file_path}")
            self.refresh_alignment()

    def load_target(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Open Target File", "", "Subtitle/Text Files (*.srt *.txt);;All Files (*)")
        if file_path:
            self.target_subs = load_file_content(file_path)
            self.status_bar.showMessage(f"Loaded target: {file_path}")
            self.refresh_alignment()
            
    def refresh_alignment(self):
        if not self.source_subs and not self.target_subs:
            return
            
        self.aligned_blocks = align_subtitles(self.source_subs, self.target_subs)
        
        self.subtitle_area.clear_blocks()
        for block in self.aligned_blocks:
            self.subtitle_area.add_block(block)

    def open_settings(self):
        dialog = SettingsDialog(self)
        dialog.exec()

    def start_analysis(self):
        settings = QSettings("PolishedLQA", "Config")
        api_key = settings.value("api_key")
        base_url = settings.value("base_url")
        model = settings.value("model")
        batch_size = int(settings.value("batch_size", 10))
        
        if not api_key:
            QMessageBox.warning(self, "Missing API Key", "Please configure your API Key in Settings.")
            self.open_settings()
            return
            
        if not self.aligned_blocks:
            QMessageBox.warning(self, "Missing Content", "Please load files to align first.")
            return
            
        self.analyze_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0) 
        self.status_bar.showMessage("Preparing analysis...")
        
        # Clear previous results
        # Remove all widgets except the last stretch item if possible, or just clear all and re-add stretch
        while self.analysis_layout.count():
            child = self.analysis_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        
        # Create chunks
        chunks_for_worker = []
        self.chunk_widgets = []
        
        total_blocks = len(self.aligned_blocks)
        for i in range(0, total_blocks, batch_size):
            chunk_blocks = self.aligned_blocks[i : i + batch_size]
            
            chunk_idx = len(self.chunk_widgets)
            chunks_for_worker.append((chunk_blocks, chunk_idx))
            
            widget = AnalysisChunkWidget(chunk_idx, chunk_blocks)
            widget.retry_requested.connect(self.retry_chunk)
            
            self.analysis_layout.addWidget(widget)
            self.chunk_widgets.append(widget)
            
        self.analysis_layout.addStretch()
            
        self.worker = AnalysisWorker(api_key, base_url, model, chunks_for_worker)
        self.worker.chunk_started.connect(self.on_chunk_started)
        self.worker.chunk_finished.connect(self.on_chunk_finished)
        self.worker.chunk_failed.connect(self.on_chunk_failed)
        self.worker.finished.connect(self.on_analysis_finished)
        self.worker.error.connect(self.on_analysis_error)
        self.worker.start()

    def on_chunk_started(self, index):
        if 0 <= index < len(self.chunk_widgets):
            self.chunk_widgets[index].set_status("Analyzing...", "blue")
            # Ensure the widget is visible
            self.analysis_scroll.ensureWidgetVisible(self.chunk_widgets[index])

    def on_chunk_finished(self, index, result, usage):
        if 0 <= index < len(self.chunk_widgets):
            self.chunk_widgets[index].set_result(result, usage)
            self.status_bar.showMessage(f"Analyzed chunk {index + 1}/{len(self.chunk_widgets)}")

    def on_chunk_failed(self, index, error_msg):
        if 0 <= index < len(self.chunk_widgets):
            self.chunk_widgets[index].set_error(error_msg)

    def on_analysis_finished(self):
        self.analyze_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.status_bar.showMessage("Analysis Complete", 5000)

    def on_analysis_error(self, error_msg):
        self.analyze_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.status_bar.showMessage("Analysis Failed", 5000)
        QMessageBox.critical(self, "Analysis Error", error_msg)

    def retry_chunk(self, index):
        if not (0 <= index < len(self.chunk_widgets)):
            return
            
        widget = self.chunk_widgets[index]
        widget.set_status("Retrying...", "blue")
        
        settings = QSettings("PolishedLQA", "Config")
        api_key = settings.value("api_key")
        base_url = settings.value("base_url")
        model = settings.value("model")
        
        # Create a temporary worker for this single chunk
        # We wrap the single chunk in a list because AnalysisWorker expects a list of chunks
        chunk_blocks = widget.blocks
        chunks = [(chunk_blocks, index)]
        
        # We need to keep a reference to this worker so it doesn't get garbage collected
        # Using a dynamic attribute or a list of active retry workers
        if not hasattr(self, 'retry_workers'):
            self.retry_workers = {}
            
        worker = AnalysisWorker(api_key, base_url, model, chunks)
        
        # We need to map the worker's index 0 back to the original index
        # Or just use a lambda/partial to capture the original index
        
        worker.chunk_finished.connect(lambda _, res, usage: self.on_chunk_finished(index, res, usage))
        worker.chunk_failed.connect(lambda _, err: self.on_chunk_failed(index, err))
        
        # Cleanup worker when done
        worker.finished.connect(lambda: self.cleanup_retry_worker(index))
        
        self.retry_workers[index] = worker
        worker.start()
        
    def cleanup_retry_worker(self, index):
        if hasattr(self, 'retry_workers') and index in self.retry_workers:
            del self.retry_workers[index]
