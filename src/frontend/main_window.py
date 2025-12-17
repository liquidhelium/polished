import sys
import json
import random
import time
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                               QPlainTextEdit, QPushButton, QLabel, QFileDialog, QSplitter, 
                               QMessageBox, QDialog, QLineEdit, QFormLayout, QProgressBar, 
                               QTextBrowser, QFrame, QMenuBar, QMenu, QStatusBar, QScrollArea, QSizePolicy,
                               QSpinBox, QGridLayout, QCheckBox, QStackedWidget, QTextEdit, QComboBox)
from PySide6.QtCore import Qt, QThread, Signal, QSettings, QSize, QTimer
from PySide6.QtGui import QFont, QAction, QIcon, QColor, QPalette

from src.backend.llm_client import LQAClient
from src.utils.subtitle_parser import load_file_content, save_subtitles_to_file
from src.utils.alignment import align_subtitles

class AnalysisWorker(QThread):
    chunk_started = Signal(int)
    chunk_finished = Signal(int, dict, dict) # index, result, usage
    chunk_failed = Signal(int, str)
    finished = Signal()
    error = Signal(str)

    def __init__(self, api_key, base_url, model, chunks, context="", start_index=0, mock_api=False):
        super().__init__()
        self.api_key = api_key
        self.base_url = base_url
        self.model = model
        self.chunks = chunks # List of (block_list, chunk_real_index) tuples
        self.context = context
        self.start_index = start_index
        self.mock_api = mock_api

    def run(self):
        try:
            client = None
            if not self.mock_api:
                client = LQAClient(api_key=self.api_key, base_url=self.base_url, model=self.model)
            
            for blocks, real_index in self.chunks:
                if self.isInterruptionRequested():
                    break
                self.chunk_started.emit(real_index)
                try:
                    if self.mock_api:
                        # Mock API Logic
                        time.sleep(1.0) # Simulate network delay
                        sentence_analysis = []
                        for block in blocks:
                            # Combine source text lines
                            source_text = " ".join([s['text'] for s in block['source']])
                            
                            sentence_analysis.append({
                                "id": block.get('id', '?'),
                                "score": random.randint(4, 10), # Random score
                                "critique": "测试内容：这是一个模拟的评价。",
                                "suggestion": source_text, # Suggestion is original text
                                "reason": "测试内容：这是一个模拟的原因说明。",
                                "issues": ["Mock Issue"]
                            })
                        
                        content = {"sentence_analysis": sentence_analysis}
                        usage = {"total_tokens": 0, "prompt_tokens": 0, "completion_tokens": 0}
                        
                        self.chunk_finished.emit(real_index, content, usage)
                        continue

                    # Real API Logic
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

                    result_data = client.analyze_translation(source_text, target_text, self.context)
                    
                    content = result_data.get("content", {})
                    usage = result_data.get("usage", {})
                    
                    self.chunk_finished.emit(real_index, content, usage)
                    
                except Exception as e:
                    self.chunk_failed.emit(real_index, str(e))
            
        except Exception as e:
            self.error.emit(str(e))
        
        self.finished.emit()

class SettingsWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        
        self.settings = QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, "PolishedLQA", "Config")
        
        # Main layout for the page
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        
        # Scroll area for settings
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        
        content_widget = QWidget()
        # Use VBoxLayout for better responsiveness in narrow sidebar
        layout = QVBoxLayout(content_widget)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)
        
        title = QLabel("Settings")
        title.setStyleSheet("font-size: 24px; font-weight: bold; margin-bottom: 10px;")
        layout.addWidget(title)
        
        # API Key
        layout.addWidget(QLabel("API Key:"))
        self.api_key_edit = QLineEdit(self.settings.value("api_key", ""))
        self.api_key_edit.setEchoMode(QLineEdit.Password)
        self.api_key_edit.setPlaceholderText("sk-...")
        self.api_key_edit.textChanged.connect(self.check_changes)
        layout.addWidget(self.api_key_edit)
        
        # Base URL
        layout.addWidget(QLabel("Base URL:"))
        self.base_url_edit = QLineEdit(self.settings.value("base_url", "https://api.openai.com/v1"))
        self.base_url_edit.setPlaceholderText("https://api.openai.com/v1")
        self.base_url_edit.textChanged.connect(self.check_changes)
        layout.addWidget(self.base_url_edit)
        
        # Model
        layout.addWidget(QLabel("Model:"))
        model_layout = QHBoxLayout()
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.setPlaceholderText("gpt-3.5-turbo")
        current_model = self.settings.value("model", "gpt-3.5-turbo")
        self.model_combo.addItem(current_model)
        self.model_combo.setCurrentText(current_model)
        self.model_combo.currentTextChanged.connect(self.check_changes)
        model_layout.addWidget(self.model_combo, 1)
        
        self.fetch_models_btn = QPushButton("Fetch Models")
        self.fetch_models_btn.setCursor(Qt.PointingHandCursor)
        self.fetch_models_btn.clicked.connect(self.fetch_models)
        model_layout.addWidget(self.fetch_models_btn)
        layout.addLayout(model_layout)
        
        # Batch Size
        layout.addWidget(QLabel("Batch Size (Blocks):"))
        self.batch_size_spin = QSpinBox()
        self.batch_size_spin.setRange(1, 100)
        self.batch_size_spin.setValue(int(self.settings.value("batch_size", 10)))
        self.batch_size_spin.valueChanged.connect(self.check_changes)
        layout.addWidget(self.batch_size_spin)
        
        # Mock API
        self.mock_api_check = QCheckBox("Enable Mock API (Testing)")
        self.mock_api_check.setChecked(self.settings.value("mock_api", False, type=bool))
        self.mock_api_check.stateChanged.connect(self.check_changes)
        layout.addWidget(self.mock_api_check)

        layout.addSpacing(10)

        # Test Connection Button
        self.test_conn_btn = QPushButton("Test Connection")
        self.test_conn_btn.setCursor(Qt.PointingHandCursor)
        self.test_conn_btn.clicked.connect(self.test_connection)
        layout.addWidget(self.test_conn_btn)

        self.save_btn = QPushButton("Save Configuration")
        self.save_btn.setEnabled(False)
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.setStyleSheet("""
            QPushButton {
                padding: 8px 16px;
                border-radius: 4px;
                font-weight: bold;
                background-color: #007ACC;
                color: white;
                border: none;
            }
            QPushButton:hover {
                background-color: #005999;
            }
            QPushButton:disabled {
                background-color: #cccccc;
                color: #666666;
            }
        """)
        self.save_btn.clicked.connect(self.save_settings)
        layout.addWidget(self.save_btn)
        
        layout.addStretch()
        
        scroll.setWidget(content_widget)
        main_layout.addWidget(scroll)
        
    def check_changes(self):
        saved_api_key = self.settings.value("api_key", "")
        saved_base_url = self.settings.value("base_url", "https://api.openai.com/v1")
        saved_model = self.settings.value("model", "gpt-3.5-turbo")
        saved_batch_size = int(self.settings.value("batch_size", 10))
        saved_mock_api = self.settings.value("mock_api", False, type=bool)
        
        current_api_key = self.api_key_edit.text()
        current_base_url = self.base_url_edit.text()
        current_model = self.model_combo.currentText()
        current_batch_size = self.batch_size_spin.value()
        current_mock_api = self.mock_api_check.isChecked()
        
        has_changes = (
            current_api_key != saved_api_key or
            current_base_url != saved_base_url or
            current_model != saved_model or
            current_batch_size != saved_batch_size or
            current_mock_api != saved_mock_api
        )
        self.save_btn.setEnabled(has_changes)

    def save_settings(self):
        self.settings.setValue("api_key", self.api_key_edit.text())
        self.settings.setValue("base_url", self.base_url_edit.text())
        self.settings.setValue("model", self.model_combo.currentText())
        self.settings.setValue("batch_size", self.batch_size_spin.value())
        self.settings.setValue("mock_api", self.mock_api_check.isChecked())
        self.save_btn.setEnabled(False)
        QMessageBox.information(self, "Settings Saved", "Configuration has been saved.")

    def fetch_models(self):
        api_key = self.api_key_edit.text()
        base_url = self.base_url_edit.text()
        
        if not api_key:
            QMessageBox.warning(self, "Missing API Key", "Please enter an API Key first.")
            return

        self.fetch_models_btn.setEnabled(False)
        self.fetch_models_btn.setText("Fetching...")
        QApplication.processEvents()
        
        try:
            client = LQAClient(api_key=api_key, base_url=base_url)
            models = client.list_models()
            
            current = self.model_combo.currentText()
            self.model_combo.clear()
            self.model_combo.addItems(models)
            self.model_combo.setCurrentText(current)
            
            QMessageBox.information(self, "Success", f"Fetched {len(models)} models.")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to fetch models:\n{str(e)}")
        finally:
            self.fetch_models_btn.setEnabled(True)
            self.fetch_models_btn.setText("Fetch Models")

    def test_connection(self):
        api_key = self.api_key_edit.text()
        base_url = self.base_url_edit.text()
        model = self.model_combo.currentText()
        
        if not api_key:
            QMessageBox.warning(self, "Missing API Key", "Please enter an API Key first.")
            return

        self.test_conn_btn.setEnabled(False)
        self.test_conn_btn.setText("Testing...")
        QApplication.processEvents()
        
        try:
            client = LQAClient(api_key=api_key, base_url=base_url, model=model)
            success, message = client.test_connection()
            
            if success:
                QMessageBox.information(self, "Success", message)
            else:
                QMessageBox.critical(self, "Connection Failed", f"Test failed:\n{message}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"An error occurred:\n{str(e)}")
        finally:
            self.test_conn_btn.setEnabled(True)
            self.test_conn_btn.setText("Test Connection")

class Sidebar(QFrame):
    action_triggered = Signal(str) # "settings", etc.

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(50)
        # Use system window color, add a border to separate
        self.setStyleSheet("background-color: palette(window); border-right: 1px solid palette(mid);")
        
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 10, 0, 10)
        self.layout.setSpacing(10)
        
        self.settings_btn = self.create_button("S", "Settings")
        
        self.layout.addWidget(self.settings_btn)
        self.layout.addStretch()
        
        self.settings_btn.clicked.connect(lambda: self.on_btn_clicked(self.settings_btn, "settings"))

    def create_button(self, text, tooltip):
        btn = QPushButton(text)
        btn.setFixedSize(50, 50)
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet("""
            QPushButton {
                color: palette(text);
                background-color: transparent;
                border: none;
                font-weight: bold;
                font-size: 18px;
                border-left: 2px solid transparent;
            }
            QPushButton:hover {
                background-color: palette(midlight);
            }
            QPushButton:checked {
                color: palette(highlight);
                border-left: 2px solid palette(highlight);
            }
        """)
        btn.setCheckable(True)
        return btn

    def on_btn_clicked(self, btn, action):
        is_checked = btn.isChecked()
        
        if is_checked:
            self.action_triggered.emit(action)
        else:
            self.action_triggered.emit("close")

    def set_active(self, action):
        if action == "settings":
            self.settings_btn.setChecked(True)
        else:
            self.settings_btn.setChecked(False)

class ProjectPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)
        
        title = QLabel("Project / Prompt")
        title.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout.addWidget(title)
        
        # File Controls
        file_group = QFrame()
        file_group.setStyleSheet("background-color: rgba(0,0,0,0.03); border-radius: 4px;")
        file_layout = QVBoxLayout(file_group)
        
        self.load_src_btn = QPushButton("Load Source File")
        self.load_src_btn.setCursor(Qt.PointingHandCursor)
        file_layout.addWidget(self.load_src_btn)
        
        self.load_tgt_btn = QPushButton("Load Target File")
        self.load_tgt_btn.setCursor(Qt.PointingHandCursor)
        file_layout.addWidget(self.load_tgt_btn)
        
        layout.addWidget(file_group)
        
        layout.addStretch()

class AnalysisCapsuleWidget(QWidget):
    def __init__(self, block_id, parent=None):
        super().__init__(parent)
        self.block_id = block_id
        self.is_expanded = False
        self.data = None
        
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)
        
        # Main Container
        self.container = QFrame()
        self.container.setFrameShape(QFrame.StyledPanel)
        self.container_layout = QVBoxLayout(self.container)
        self.container_layout.setContentsMargins(8, 8, 8, 8)
        self.container_layout.setSpacing(5)
        
        # Header (Always visible)
        self.header = QWidget()
        self.header_layout = QHBoxLayout(self.header)
        self.header_layout.setContentsMargins(0, 0, 0, 0)
        self.header_layout.setSpacing(8)
        
        self.score_badge = QLabel("-")
        # Keep badge colors as they are semantic (score based)
        self.score_badge.setStyleSheet("background-color: #f0f0f0; color: #666; padding: 2px 6px; border-radius: 2px; font-weight: bold; font-size: 11px;")
        self.header_layout.addWidget(self.score_badge)
        
        self.summary_label = QLabel("Waiting for analysis...")
        # Remove hardcoded color
        self.summary_label.setStyleSheet("font-size: 12px;")
        self.summary_label.setWordWrap(False)
        self.header_layout.addWidget(self.summary_label, 1)
        
        self.expand_btn = QPushButton("▼")
        self.expand_btn.setFixedSize(24, 24)
        self.expand_btn.setCursor(Qt.PointingHandCursor)
        # Remove hardcoded colors
        self.expand_btn.setStyleSheet("""
            QPushButton {
                border: none; 
                background: transparent;
            }
            QPushButton:hover {
                border-radius: 12px;
            }
        """)
        self.expand_btn.clicked.connect(self.toggle_expand)
        self.header_layout.addWidget(self.expand_btn)
        
        self.container_layout.addWidget(self.header)
        
        # Details (Hidden by default)
        self.details = QWidget()
        self.details.setVisible(False)
        self.details_layout = QVBoxLayout(self.details)
        self.details_layout.setContentsMargins(0, 5, 0, 0)
        self.details_layout.setSpacing(8)
        
        self.critique_label = QLabel()
        self.critique_label.setWordWrap(True)
        # Remove hardcoded color
        self.critique_label.setStyleSheet("font-size: 12px;")
        self.details_layout.addWidget(self.critique_label)
        
        self.issues_container = QWidget()
        self.issues_layout = QHBoxLayout(self.issues_container)
        self.issues_layout.setContentsMargins(0, 0, 0, 0)
        self.issues_layout.setSpacing(4)
        self.issues_layout.addStretch()
        self.details_layout.addWidget(self.issues_container)
        
        self.suggestion_box = QFrame()
        # Keep suggestion box semantic colors (greenish) but maybe adapt?
        # For now, keep them as they are specific indicators
        self.suggestion_box.setStyleSheet("background-color: #f9f9f9; padding: 8px; border-radius: 2px;")
        self.suggestion_layout = QVBoxLayout(self.suggestion_box)
        self.suggestion_layout.setContentsMargins(0, 0, 0, 0)
        
        self.suggestion_text = QLabel()
        self.suggestion_text.setWordWrap(True)
        self.suggestion_text.setStyleSheet("color: #2e7d32; font-weight: 500; font-size: 12px;")
        self.suggestion_layout.addWidget(self.suggestion_text)
        
        self.reason_label = QLabel()
        self.reason_label.setWordWrap(True)
        self.reason_label.setStyleSheet("color: #558b2f; font-size: 11px; margin-top: 4px;")
        self.suggestion_layout.addWidget(self.reason_label)
        
        self.details_layout.addWidget(self.suggestion_box)
        
        self.container_layout.addWidget(self.details)
        self.layout.addWidget(self.container)
        
    def toggle_expand(self):
        self.is_expanded = not self.is_expanded
        self.details.setVisible(self.is_expanded)
        self.expand_btn.setText("▲" if self.is_expanded else "▼")
        
        # Update summary text based on state
        if self.data:
            if self.is_expanded:
                self.summary_label.setText("Analysis Result")
            else:
                suggestion = self.data.get('suggestion', '')
                if suggestion:
                    # Truncate if too long
                    if len(suggestion) > 40:
                        suggestion = suggestion[:37] + "..."
                    self.summary_label.setText(f"Suggestion: {suggestion}")
                else:
                    self.summary_label.setText("No suggestion provided.")

    def set_loading(self):
        self.container.setStyleSheet("""
            QFrame {
                border: none;
                border-bottom: 1px solid #eeeeee;
            }
        """)
        self.score_badge.setText("...")
        self.score_badge.setStyleSheet("background-color: #e0e0e0; color: #666; padding: 2px 6px; border-radius: 2px;")
        self.summary_label.setText("Analyzing...")
        self.expand_btn.setVisible(False)
        self.details.setVisible(False)

    def set_result(self, data):
        self.data = data
        self.expand_btn.setVisible(True)
        self.container.setStyleSheet("""
            QFrame {
                border: none;
                border-bottom: 1px solid #eeeeee;
            }
        """)
        
        score = data.get('score', 0)
        self.score_badge.setText(str(score))
        
        try:
            score_val = float(score)
            if score_val >= 8:
                bg = "#e8f5e9" # Lighter green
                fg = "#2e7d32"
            elif score_val >= 6:
                bg = "#fff8e1" # Lighter yellow
                fg = "#f57f17"
            else:
                bg = "#ffebee" # Lighter red
                fg = "#c62828"
        except (ValueError, TypeError):
            # Handle non-numeric score (e.g. "?")
            bg = "#f5f5f5"
            fg = "#616161"
            
        self.score_badge.setStyleSheet(f"background-color: {bg}; color: {fg}; padding: 2px 6px; border-radius: 2px; font-weight: bold;")
        
        # Summary (Collapsed view)
        suggestion = data.get('suggestion', '')
        if suggestion:
            if len(suggestion) > 40:
                suggestion = suggestion[:37] + "..."
            self.summary_label.setText(f"Suggestion: {suggestion}")
        else:
            self.summary_label.setText("No specific suggestion.")
            
        # Details
        self.critique_label.setText(data.get('critique', ''))
        self.suggestion_text.setText(data.get('suggestion', ''))
        self.reason_label.setText(data.get('reason', ''))
        
        # Issues
        # Clear previous issues
        while self.issues_layout.count() > 1: # Keep stretch
            item = self.issues_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
                
        for issue in data.get('issues', []):
            lbl = QLabel(issue)
            lbl.setStyleSheet("background-color: #ffebee; color: #c62828; border-radius: 2px; padding: 2px 6px; font-size: 10px;")
            self.issues_layout.insertWidget(self.issues_layout.count()-1, lbl)

    def set_error(self):
        self.container.setStyleSheet("border: none; border-bottom: 1px solid #ffcdd2;")
        self.score_badge.setText("!")
        self.score_badge.setStyleSheet("background-color: #e57373; color: white; padding: 2px 6px; border-radius: 2px;")
        self.summary_label.setText("Analysis Failed")
        self.expand_btn.setVisible(False)
        
        # Add retry button if not present
        if not hasattr(self, 'retry_btn'):
            self.retry_btn = QPushButton("Retry")
            self.retry_btn.setCursor(Qt.PointingHandCursor)
            self.retry_btn.setStyleSheet("background-color: #dc3545; color: white; border: none; padding: 2px 8px; border-radius: 3px; font-size: 11px;")
            # We need to connect this in the parent or via signal
            # Let's add a signal to the capsule
            self.header_layout.addWidget(self.retry_btn)
            self.retry_btn.clicked.connect(self.on_retry_clicked)
        self.retry_btn.setVisible(True)

    def on_retry_clicked(self):
        # Emit signal to parent
        # We need to define the signal first
        if self.parent() and hasattr(self.parent(), 'request_retry'):
            self.parent().request_retry()
        # Also try to find MainWindow directly if parent chain is broken or different
        else:
            main_window = self.window()
            if hasattr(main_window, 'retry_single_block'):
                main_window.retry_single_block(self.block_id)

class BatchStatusWidget(QFrame):
    retry_requested = Signal()

    def __init__(self, start_id, end_id, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.StyledPanel)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self.setStyleSheet("""
            BatchStatusWidget {
                background-color: rgba(128, 128, 128, 0.1);
                border-left: 1px solid rgba(128, 128, 128, 0.2);
                border-bottom: 1px solid rgba(128, 128, 128, 0.2);
            }
        """)
        
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        
        self.label = QLabel(f"Batch {start_id}-{end_id}\nWaiting...")
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setStyleSheet("font-weight: bold; font-size: 14px;")
        layout.addWidget(self.label)
        
        self.retry_btn = QPushButton("Retry Batch")
        self.retry_btn.setVisible(False)
        self.retry_btn.setCursor(Qt.PointingHandCursor)
        self.retry_btn.setStyleSheet("background-color: #dc3545; color: white; border: none; padding: 6px 12px; border-radius: 3px; font-weight: bold;")
        self.retry_btn.clicked.connect(self.retry_requested.emit)
        layout.addWidget(self.retry_btn)

    def set_status(self, status, color=None):
        self.label.setText(status)
        if color:
            self.label.setStyleSheet(f"color: {color}; font-weight: bold; font-size: 14px;")
        else:
            self.label.setStyleSheet("font-weight: bold; font-size: 14px;")
        self.retry_btn.setVisible(False)

    def set_error(self, error_msg):
        self.label.setText(f"Error:\n{error_msg}")
        self.label.setStyleSheet("color: #dc3545; font-weight: bold;")
        self.retry_btn.setVisible(True)

class EmptyStateWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(20)
        
        title = QLabel("Polished LQA")
        title.setStyleSheet("font-size: 24px; font-weight: bold;")
        layout.addWidget(title, alignment=Qt.AlignCenter)
        
        subtitle = QLabel("Load subtitle files to begin analysis")
        subtitle.setStyleSheet("font-size: 14px;")
        layout.addWidget(subtitle, alignment=Qt.AlignCenter)
        
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(20)
        
        self.load_src_btn = QPushButton("Open Source File...")
        self.load_src_btn.setCursor(Qt.PointingHandCursor)
        self.load_src_btn.setFixedSize(200, 50)
        self.load_src_btn.setStyleSheet("""
            QPushButton {
                border-radius: 5px;
                font-size: 14px;
                font-weight: bold;
            }
        """)
        
        self.load_tgt_btn = QPushButton("Open Target File...")
        self.load_tgt_btn.setCursor(Qt.PointingHandCursor)
        self.load_tgt_btn.setFixedSize(200, 50)
        self.load_tgt_btn.setStyleSheet("""
            QPushButton {
                border-radius: 5px;
                font-size: 14px;
                font-weight: bold;
            }
        """)
        
        btn_layout.addWidget(self.load_src_btn)
        btn_layout.addWidget(self.load_tgt_btn)
        
        layout.addLayout(btn_layout)

class AutoResizingTextEdit(QTextEdit):
    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self.setAcceptRichText(False)
        self.setPlainText(text)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        # Remove default frame to let stylesheet handle borders
        self.setFrameShape(QFrame.NoFrame)
        self.textChanged.connect(self.adjust_height)

    def adjust_height(self):
        doc = self.document()
        # Use contentsRect().width() for accurate inner width
        width = self.contentsRect().width()
        
        if width <= 0:
            return
            
        doc.setTextWidth(width)
        h = doc.size().height()
        
        # Add some padding for top/bottom
        margins = self.contentsMargins()
        height = h + margins.top() + margins.bottom() + 15
        
        if height < 45:
            height = 45
            
        self.setFixedHeight(int(height))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.adjust_height()

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self.adjust_height)

class SubtitleBlockWidget(QWidget):
    def __init__(self, block_data, parent=None):
        super().__init__(parent)
        self.block_data = block_data
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Source Side
        self.source_container = QWidget()
        # Use semi-transparent border for theme compatibility
        self.source_container.setStyleSheet("border-right: 1px solid rgba(128, 128, 128, 0.2);")
        source_layout = QVBoxLayout(self.source_container)
        source_layout.setContentsMargins(5, 5, 5, 5)
        source_layout.setSpacing(4)
        
        for sub in block_data['source']:
            # Timestamp Label
            time_lbl = QLabel(f"[{sub['start']} --> {sub['end']}]")
            time_lbl.setStyleSheet("font-size: 11px; font-family: Consolas, monospace; color: rgba(128, 128, 128, 0.8);")
            source_layout.addWidget(time_lbl)
            
            # Editable Text
            text_edit = AutoResizingTextEdit(sub['text'])
            text_edit.setPlaceholderText("Source text...")
            text_edit.setStyleSheet("""
                QTextEdit {
                    background-color: rgba(255, 0, 0, 0.05);
                    border: 1px solid rgba(255, 0, 0, 0.1);
                    border-radius: 3px;
                    font-family: 'Segoe UI';
                    font-size: 13px;
                    padding: 4px;
                }
                QTextEdit:focus {
                    border: 1px solid #d32f2f;
                    background-color: rgba(255, 0, 0, 0.08);
                }
            """)
            text_edit.textChanged.connect(lambda s=sub, t=text_edit: self.update_text(s, t))
            source_layout.addWidget(text_edit)
            
        source_layout.addStretch()
        
        # Target Side
        self.target_container = QWidget()
        target_layout = QVBoxLayout(self.target_container)
        target_layout.setContentsMargins(5, 5, 5, 5)
        target_layout.setSpacing(4)
        
        for sub in block_data['target']:
            # Timestamp Label
            time_lbl = QLabel(f"[{sub['start']} --> {sub['end']}]")
            time_lbl.setStyleSheet("font-size: 11px; font-family: Consolas, monospace; color: rgba(128, 128, 128, 0.8);")
            target_layout.addWidget(time_lbl)
            
            # Editable Text
            text_edit = AutoResizingTextEdit(sub['text'])
            text_edit.setPlaceholderText("Target text...")
            text_edit.setStyleSheet("""
                QTextEdit {
                    background-color: rgba(0, 120, 215, 0.05);
                    border: 1px solid rgba(0, 120, 215, 0.2);
                    border-radius: 3px;
                    font-family: 'Segoe UI';
                    font-size: 13px;
                    padding: 4px;
                }
                QTextEdit:focus {
                    border: 1px solid #007ACC;
                    background-color: rgba(0, 120, 215, 0.08);
                }
            """)
            text_edit.textChanged.connect(lambda s=sub, t=text_edit: self.update_text(s, t))
            target_layout.addWidget(text_edit)
            
        target_layout.addStretch()
        
        layout.addWidget(self.source_container, 1)
        layout.addWidget(self.target_container, 1)
        
        # Add a bottom border to separate blocks
        self.setStyleSheet("SubtitleBlockWidget { border-bottom: 1px solid rgba(128, 128, 128, 0.2); }")

    def update_text(self, sub_dict, text_edit):
        sub_dict['text'] = text_edit.toPlainText()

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
        
        # Root Layout (Horizontal: Sidebar | Splitter)
        root_layout = QHBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        
        # Sidebar
        self.sidebar = Sidebar()
        self.sidebar.action_triggered.connect(self.on_sidebar_action)
        root_layout.addWidget(self.sidebar)
        
        # Splitter for Side Panel and Main Content
        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setHandleWidth(1)
        self.splitter.setStyleSheet("QSplitter::handle { background-color: #e0e0e0; }")
        
        # Side Panel (Container)
        self.side_panel_container = QWidget()
        self.side_panel_container.setMinimumWidth(250)
        self.side_panel_container.setStyleSheet("background-color: palette(window); border-right: 1px solid palette(mid);")
        self.side_panel_container.setVisible(False)
        
        side_panel_layout = QVBoxLayout(self.side_panel_container)
        side_panel_layout.setContentsMargins(0, 0, 0, 0)
        
        self.side_stack = QStackedWidget()
        side_panel_layout.addWidget(self.side_stack)
        
        # Settings Panel
        self.settings_widget = SettingsWidget()
        self.side_stack.addWidget(self.settings_widget)
        
        self.splitter.addWidget(self.side_panel_container)
        
        # Main Content Area
        self.main_content = QWidget()
        main_layout = QVBoxLayout(self.main_content)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Top Control Bar
        control_bar = QFrame()
        control_bar.setStyleSheet("border-bottom: 1px solid #e0e0e0;")
        control_layout = QHBoxLayout(control_bar)
        control_layout.setContentsMargins(10, 5, 10, 5)
        
        # Load Buttons in Control Bar
        self.top_load_src_btn = QPushButton("Load Source")
        self.top_load_src_btn.setCursor(Qt.PointingHandCursor)
        self.top_load_src_btn.setStyleSheet("""
            QPushButton {
                border: 1px solid #b3e5fc;
                padding: 4px 10px;
                border-radius: 3px;
            }
            QPushButton:hover {
                background-color: #b3e5fc;
            }
        """)
        self.top_load_src_btn.clicked.connect(self.load_source)
        control_layout.addWidget(self.top_load_src_btn)
        
        self.top_load_tgt_btn = QPushButton("Load Target")
        self.top_load_tgt_btn.setCursor(Qt.PointingHandCursor)
        self.top_load_tgt_btn.setStyleSheet("""
            QPushButton {
                border: 1px solid #c8e6c9;
                padding: 4px 10px;
                border-radius: 3px;
            }
            QPushButton:hover {
                background-color: #c8e6c9;
            }
        """)
        self.top_load_tgt_btn.clicked.connect(self.load_target)
        control_layout.addWidget(self.top_load_tgt_btn)
        
        line = QFrame()
        line.setFrameShape(QFrame.VLine)
        line.setFrameShadow(QFrame.Sunken)
        control_layout.addWidget(line)
        
        control_layout.addWidget(QLabel("Context/Background:"))
        self.context_input = QLineEdit()
        self.context_input.setPlaceholderText("Enter context about the translation (e.g., 'Use internet slang', 'Formal tone')...")
        self.context_input.setStyleSheet("QLineEdit { border: 1px solid #ccc; border-radius: 3px; padding: 4px; }")
        control_layout.addWidget(self.context_input, 1)
        
        self.analyze_btn = QPushButton("Run Analysis")
        self.analyze_btn.setCursor(Qt.PointingHandCursor)
        self.analyze_btn.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                color: white;
                border: none;
                padding: 6px 16px;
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
        self.analyze_btn.clicked.connect(self.toggle_analysis)
        control_layout.addWidget(self.analyze_btn)
        
        main_layout.addWidget(control_bar)
        
        # Stack for Empty/Analysis
        self.stack = QStackedWidget()
        
        # Page 0: Empty State
        self.empty_state = EmptyStateWidget()
        self.empty_state.load_src_btn.clicked.connect(self.load_source)
        self.empty_state.load_tgt_btn.clicked.connect(self.load_target)
        self.stack.addWidget(self.empty_state)
        
        # Page 1: Analysis View
        self.main_scroll = QScrollArea()
        self.main_scroll.setWidgetResizable(True)
        self.main_scroll.setFrameShape(QFrame.NoFrame)
        
        self.main_container = QWidget()
        self.main_grid = QGridLayout(self.main_container)
        self.main_grid.setContentsMargins(0, 0, 0, 0)
        self.main_grid.setSpacing(0)
        self.main_grid.setColumnStretch(0, 2) # Subtitles
        self.main_grid.setColumnStretch(1, 1) # Analysis
        
        self.main_scroll.setWidget(self.main_container)
        self.stack.addWidget(self.main_scroll)
        
        main_layout.addWidget(self.stack)
        
        self.splitter.addWidget(self.main_content)
        self.splitter.setSizes([300, 900])
        self.splitter.setCollapsible(0, False)
        
        root_layout.addWidget(self.splitter)
        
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

    def on_sidebar_action(self, action):
        if action == "close":
            self.side_panel_container.setVisible(False)
        elif action == "settings":
            self.side_panel_container.setVisible(True)
            self.side_stack.setCurrentWidget(self.settings_widget)
            # Ensure reasonable width if it was collapsed
            if self.side_panel_container.width() < 50:
                current_sizes = self.splitter.sizes()
                total = sum(current_sizes)
                self.splitter.setSizes([300, total - 300])

    def setup_menu(self):
        menubar = self.menuBar()
        # Remove hardcoded menu style
        
        # File Menu
        file_menu = menubar.addMenu("File")
        
        load_src_action = QAction("Load Source...", self)
        load_src_action.triggered.connect(self.load_source)
        file_menu.addAction(load_src_action)
        
        load_tgt_action = QAction("Load Target...", self)
        load_tgt_action.triggered.connect(self.load_target)
        file_menu.addAction(load_tgt_action)
        
        file_menu.addSeparator()
        
        export_src_action = QAction("Export Source...", self)
        export_src_action.triggered.connect(self.export_source)
        file_menu.addAction(export_src_action)
        
        export_tgt_action = QAction("Export Target...", self)
        export_tgt_action.triggered.connect(self.export_target)
        file_menu.addAction(export_tgt_action)
        
        file_menu.addSeparator()
        
        settings_action = QAction("Settings", self)
        settings_action.triggered.connect(self.open_settings)
        file_menu.addAction(settings_action)
        
        file_menu.addSeparator()
        
        exit_action = QAction("Exit", self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

    def open_settings(self):
        self.sidebar.set_active("settings")
        self.on_sidebar_action("settings")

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

    def export_source(self):
        if not self.source_subs:
            QMessageBox.warning(self, "No Data", "No source subtitles loaded.")
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "Export Source", "", "SRT Files (*.srt);;Text Files (*.txt)")
        if file_path:
            save_subtitles_to_file(self.source_subs, file_path)
            self.status_bar.showMessage(f"Exported source to {file_path}")

    def export_target(self):
        if not self.target_subs:
            QMessageBox.warning(self, "No Data", "No target subtitles loaded.")
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "Export Target", "", "SRT Files (*.srt);;Text Files (*.txt)")
        if file_path:
            save_subtitles_to_file(self.target_subs, file_path)
            self.status_bar.showMessage(f"Exported target to {file_path}")
            
    def refresh_alignment(self):
        if not self.source_subs and not self.target_subs:
            self.stack.setCurrentIndex(0) # Show Empty State
            return
            
        self.stack.setCurrentIndex(1) # Show Analysis View
        self.aligned_blocks = align_subtitles(self.source_subs, self.target_subs)
        
        # Clear grid
        while self.main_grid.count():
            item = self.main_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        
        settings = QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, "PolishedLQA", "Config")
        batch_size = int(settings.value("batch_size", 10))
        
        self.subtitle_widgets = []
        self.batch_widgets = {} # Map start_index -> widget
        self.capsule_widgets = {} # Map block_id -> widget
        
        total = len(self.aligned_blocks)
        
        # Add Subtitle Widgets (Col 0)
        for i, block in enumerate(self.aligned_blocks):
            sub_widget = SubtitleBlockWidget(block)
            self.main_grid.addWidget(sub_widget, i, 0, alignment=Qt.AlignTop)
            self.subtitle_widgets.append(sub_widget)
            
        # Add Batch Widgets (Col 1)
        for i in range(0, total, batch_size):
            chunk_blocks = self.aligned_blocks[i : i + batch_size]
            start_id = chunk_blocks[0].get('id', '?')
            end_id = chunk_blocks[-1].get('id', '?')
            
            batch_widget = BatchStatusWidget(start_id, end_id)
            batch_widget.retry_requested.connect(lambda idx=i: self.retry_batch(idx))
            
            # Calculate span
            span = len(chunk_blocks)
            self.main_grid.addWidget(batch_widget, i, 1, span, 1)
            self.batch_widgets[i] = batch_widget
            
        # Add spacer at the bottom
        self.main_grid.setRowStretch(total, 1)

    def toggle_analysis(self):
        if hasattr(self, 'worker') and self.worker.isRunning():
            self.stop_analysis()
        else:
            self.start_analysis()

    def stop_analysis(self):
        if hasattr(self, 'worker') and self.worker.isRunning():
            self.worker.requestInterruption()
            self.analyze_btn.setEnabled(False)
            self.status_bar.showMessage("Stopping analysis...")

    def start_analysis(self):
        settings = QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, "PolishedLQA", "Config")
        api_key = settings.value("api_key")
        base_url = settings.value("base_url")
        model = settings.value("model")
        batch_size = int(settings.value("batch_size", 10))
        mock_api = settings.value("mock_api", False, type=bool)
        
        if not mock_api and not api_key:
            QMessageBox.warning(self, "Missing API Key", "Please configure your API Key in Settings.")
            self.open_settings()
            return
            
        if not self.aligned_blocks:
            QMessageBox.warning(self, "Missing Content", "Please load files to align first.")
            return
            
        self.analyze_btn.setText("Stop Analysis")
        self.analyze_btn.setStyleSheet("""
            QPushButton {
                background-color: #dc3545;
                color: white;
                border: none;
                padding: 6px 16px;
                border-radius: 3px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #c82333;
            }
        """)
        
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0) 
        self.status_bar.showMessage("Preparing analysis...")
        
        # Ensure we are in batch view mode (reset if needed)
        self.refresh_alignment()
        
        # Create chunks
        chunks_for_worker = []
        
        total_blocks = len(self.aligned_blocks)
        for i in range(0, total_blocks, batch_size):
            chunk_blocks = self.aligned_blocks[i : i + batch_size]
            
            # We use the starting index of the chunk as the identifier
            chunk_start_idx = i
            chunks_for_worker.append((chunk_blocks, chunk_start_idx))
            
        context = self.context_input.text()
        self.worker = AnalysisWorker(api_key, base_url, model, chunks_for_worker, context, mock_api=mock_api)
        self.worker.chunk_started.connect(self.on_chunk_started)
        self.worker.chunk_finished.connect(self.on_chunk_finished)
        self.worker.chunk_failed.connect(self.on_chunk_failed)
        self.worker.finished.connect(self.on_analysis_finished)
        self.worker.error.connect(self.on_analysis_error)
        self.worker.start()

    def on_chunk_started(self, start_index):
        if start_index in self.batch_widgets:
            # Use system highlight color if possible, or just bold text
            self.batch_widgets[start_index].set_status("Analyzing...")

    def on_chunk_finished(self, start_index, result, usage):
        # Remove Batch Widget
        if start_index in self.batch_widgets:
            widget = self.batch_widgets[start_index]
            self.main_grid.removeWidget(widget)
            widget.deleteLater()
            del self.batch_widgets[start_index]
            
        # Map results back to rows
        analysis_map = {}
        for item in result.get("sentence_analysis", []):
            analysis_map[str(item.get('id'))] = item
            
        settings = QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, "PolishedLQA", "Config")
        batch_size = int(settings.value("batch_size", 10))
        end_index = min(start_index + batch_size, len(self.aligned_blocks))
        
        for i in range(start_index, end_index):
            block = self.aligned_blocks[i]
            block_id = str(block.get('id', '?'))
            
            capsule = AnalysisCapsuleWidget(block_id)
            if block_id in analysis_map:
                capsule.set_result(analysis_map[block_id])
            else:
                capsule.set_result({
                    "score": "?", 
                    "suggestion": "No analysis returned.",
                    "critique": "The LLM did not return a specific analysis for this ID."
                })
            
            self.main_grid.addWidget(capsule, i, 1, alignment=Qt.AlignTop)
            self.capsule_widgets[block_id] = capsule

        self.status_bar.showMessage(f"Analyzed blocks {start_index+1}-{end_index}")

    def on_chunk_failed(self, start_index, error_msg):
        if start_index in self.batch_widgets:
            self.batch_widgets[start_index].set_error(error_msg)

    def on_analysis_finished(self):
        self.analyze_btn.setEnabled(True)
        self.analyze_btn.setText("Run Analysis")
        self.analyze_btn.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                color: white;
                border: none;
                padding: 6px 16px;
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
        self.progress_bar.setVisible(False)
        self.status_bar.showMessage("Analysis Complete", 5000)

    def on_analysis_error(self, error_msg):
        self.analyze_btn.setEnabled(True)
        self.analyze_btn.setText("Run Analysis")
        self.analyze_btn.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                color: white;
                border: none;
                padding: 6px 16px;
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
        self.progress_bar.setVisible(False)
        self.status_bar.showMessage("Analysis Failed", 5000)
        QMessageBox.critical(self, "Analysis Error", error_msg)

    def retry_batch(self, start_index):
        if start_index in self.batch_widgets:
            self.batch_widgets[start_index].set_status("Retrying...")
            
        settings = QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, "PolishedLQA", "Config")
        api_key = settings.value("api_key")
        base_url = settings.value("base_url")
        model = settings.value("model")
        batch_size = int(settings.value("batch_size", 10))
        mock_api = settings.value("mock_api", False, type=bool)
        
        # Reconstruct chunk
        chunk_blocks = self.aligned_blocks[start_index : start_index + batch_size]
        chunks = [(chunk_blocks, start_index)]
        
        if not hasattr(self, 'retry_workers'):
            self.retry_workers = {}
            
        context = self.context_input.text()
        worker = AnalysisWorker(api_key, base_url, model, chunks, context, mock_api=mock_api)
        
        worker.chunk_finished.connect(self.on_chunk_finished)
        worker.chunk_failed.connect(self.on_chunk_failed)
        worker.finished.connect(lambda: self.cleanup_retry_worker(start_index))
        
        self.retry_workers[start_index] = worker
        worker.start()

    def retry_single_block(self, block_id):
        # Find the capsule with this block_id
        capsule = self.capsule_widgets.get(str(block_id))
        if not capsule:
            return
            
        capsule.set_loading()
        
        settings = QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, "PolishedLQA", "Config")
        api_key = settings.value("api_key")
        base_url = settings.value("base_url")
        model = settings.value("model")
        mock_api = settings.value("mock_api", False, type=bool)
        
        # Find block data
        block_data = None
        for b in self.aligned_blocks:
            if str(b.get('id')) == str(block_id):
                block_data = b
                break
        
        if not block_data:
            return
            
        # Create a single-block chunk
        chunk_blocks = [block_data]
        chunks = [(chunk_blocks, 0)]
        
        if not hasattr(self, 'retry_workers'):
            self.retry_workers = {}
            
        context = self.context_input.text()
        worker = AnalysisWorker(api_key, base_url, model, chunks, context, mock_api=mock_api)
        
        worker.chunk_finished.connect(lambda _, res, usage: self.on_single_retry_finished(block_id, res))
        worker.chunk_failed.connect(lambda _, err: self.on_single_retry_failed(block_id, err))
        worker.finished.connect(lambda: self.cleanup_retry_worker(block_id))
        
        self.retry_workers[block_id] = worker
        worker.start()

    def on_single_retry_finished(self, block_id, result):
        capsule = self.capsule_widgets.get(str(block_id))
        if capsule:
            items = result.get("sentence_analysis", [])
            if items:
                capsule.set_result(items[0])
            else:
                capsule.set_error()

    def on_single_retry_failed(self, block_id, error_msg):
        capsule = self.capsule_widgets.get(str(block_id))
        if capsule:
            capsule.set_error()

    def cleanup_retry_worker(self, key):
        if hasattr(self, 'retry_workers') and key in self.retry_workers:
            del self.retry_workers[key]
