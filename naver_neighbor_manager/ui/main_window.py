"""메인 윈도우 UI"""
from typing import Any
from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QTableWidgetItem, QHeaderView, QAbstractItemView, QApplication, QLabel, QStackedWidget
from PySide6.QtCore import Qt
from qfluentwidgets import *
from qfluentwidgets import FluentIcon as FIF

from ..config import (
    load_config, save_config, load_messages, add_message, delete_messages,
    get_saved_accounts, load_credentials, save_credentials, delete_credentials,
    get_last_used_account, validate_credentials
)
from ..workers import CollectorWorker, NeighborRequester
from ..constants import SPEED_PRESETS


class MainWindow(QWidget):
    """메인 애플리케이션 윈도우
    
    탭 구조:
    - 설정 탭: 계정 정보, 신청 메시지, 기본 속도 설정
    - 실행 탭: 블로그 수집, 이웃 신청 관리
    - 통계 탭: (미구현)
    """
    
    def __init__(self) -> None:
        """메인 윈도우 초기화"""
        super().__init__()
        self.config: dict[str, Any] = load_config()
        self.setWindowTitle("네이버 서이추 매니저")
        self.resize(800, 850)
        self.setMinimumSize(800, 850)
        
        # 워커 스레드 참조 유지 (메모리 관리를 위해)
        self.collection_worker = None
        self.request_worker = None
        
        # 중복 실행 방지 플래그
        self.is_collecting = False
        
        self.setup_ui()
    
    def closeEvent(self, event) -> None:
        """윈도우 종료 시 스레드 안전하게 정리"""
        # 수집 워커 정리
        if self.collection_worker is not None and self.collection_worker.isRunning():
            self.collection_worker.quit()
            self.collection_worker.wait(2000)
            if self.collection_worker.isRunning():
                self.collection_worker.terminate()
                self.collection_worker.wait()
        
        # 이웃 신청 워커 정리
        if self.request_worker is not None and self.request_worker.isRunning():
            if hasattr(self.request_worker, 'stop'):
                self.request_worker.stop()
            self.request_worker.quit()
            self.request_worker.wait(2000)
            if self.request_worker.isRunning():
                self.request_worker.terminate()
                self.request_worker.wait()
        
        event.accept()

    def setup_ui(self) -> None:
        """UI 컴포넌트 구성 및 레이아웃 설정"""
        self.layout = QVBoxLayout(self)
        
        # 탭 헤더 컨테이너 생성 (왼쪽 정렬 및 스타일 적용)
        tab_header_widget = QWidget()
        tab_header_layout = QHBoxLayout(tab_header_widget)
        tab_header_layout.setContentsMargins(20, 15, 20, 10)
        tab_header_layout.setSpacing(0)
        
        # SegmentedWidget (탭) 생성 - 더 눈에 띄는 탭 스타일
        self.pivot = SegmentedWidget(self)
        self.stacked_widget = QStackedWidget(self)
        
        # 설정 탭
        self.settings_widget = QWidget()
        self._setup_settings_tab()
        self.stacked_widget.addWidget(self.settings_widget)
        self.pivot.addItem(
            routeKey="settings",
            text="⚙️ 설정",
            onClick=lambda: self.stacked_widget.setCurrentWidget(self.settings_widget)
        )
        
        # 실행 탭
        self.execution_widget = QWidget()
        self._setup_execution_tab()
        self.stacked_widget.addWidget(self.execution_widget)
        self.pivot.addItem(
            routeKey="execution",
            text="▶️ 실행",
            onClick=lambda: self.stacked_widget.setCurrentWidget(self.execution_widget)
        )
        
        # 통계 탭
        self.stats_widget = QWidget()
        self._setup_stats_tab()
        self.stacked_widget.addWidget(self.stats_widget)
        self.pivot.addItem(
            routeKey="stats",
            text="📊 통계",
            onClick=lambda: self._on_stats_tab_clicked()
        )
        # self._setup_stats_tab()
        # self.stacked_widget.addWidget(self.stats_widget)
        # self.pivot.addItem(
        #     routeKey="stats",
        #     text="📊 통계",
        #     onClick=lambda: self.stacked_widget.setCurrentWidget(self.stats_widget)
        # )
        
        # 탭을 왼쪽 정렬
        tab_header_layout.addWidget(self.pivot)
        tab_header_layout.addStretch()
        
        # 레이아웃 구성
        self.layout.addWidget(tab_header_widget)
        self.layout.addWidget(self.stacked_widget)
        
        # 기본 탭 선택
        self.pivot.setCurrentItem("settings")
        self.stacked_widget.setCurrentWidget(self.settings_widget)
        
        self._connect_signals()
        
        # 초기 버튼 상태 설정
        self._update_collection_btn()
        self._update_start_btn()

    def _setup_settings_tab(self) -> None:
        """설정 탭 구성 - 계정 정보, 신청 메시지, 기본 속도"""
        main_layout = QVBoxLayout(self.settings_widget)
        main_layout.setContentsMargins(20, 20, 20, 20)
        
        # ===== 상단: 2컬럼 레이아웃 (계정 정보 | 안전 속도 설정) =====
        top_layout = QHBoxLayout()
        
        # ----- 좌측 컬럼: 계정 정보 -----
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 10, 0)
        
        left_layout.addWidget(StrongBodyLabel("🔐 계정 정보"))
        
        # 저장된 계정 선택
        left_layout.addWidget(CaptionLabel("저장된 계정"))
        account_layout = QHBoxLayout()
        
        self.account_combo = ComboBox()
        self.account_combo.addItem("직접 입력")
        
        # 저장된 계정 목록 로드
        saved_accounts = get_saved_accounts()
        if saved_accounts:
            self.account_combo.addItems(saved_accounts)
        
        # 마지막 사용 계정 자동 선택 (시그널 연결 전에 설정)
        last_account = get_last_used_account()
        if last_account and saved_accounts and last_account in saved_accounts:
            self.account_combo.setCurrentText(last_account)
        
        # 시그널 연결 (UI 요소가 모두 생성된 후에 연결하기 위해 나중에 연결)
        
        # 삭제 버튼
        self.delete_account_btn = PushButton(FIF.DELETE, "삭제")
        self.delete_account_btn.clicked.connect(self._delete_account)
        self.delete_account_btn.setEnabled(False)
        self.delete_account_btn.setFixedWidth(80)
        
        account_layout.addWidget(self.account_combo, 1)
        account_layout.addWidget(self.delete_account_btn)
        left_layout.addLayout(account_layout)
        
        left_layout.addSpacing(10)
        
        # 구분선
        separator_label = CaptionLabel("또는 새로 입력")
        separator_label.setStyleSheet("color: gray;")
        left_layout.addWidget(separator_label)
        
        # 아이디
        left_layout.addWidget(CaptionLabel("아이디"))
        self.id_in = LineEdit()
        self.id_in.setPlaceholderText("네이버 ID 입력")
        left_layout.addWidget(self.id_in)
        
        # 비밀번호
        left_layout.addWidget(CaptionLabel("비밀번호"))
        self.pw_in = LineEdit()
        self.pw_in.setEchoMode(LineEdit.Password)
        self.pw_in.setPlaceholderText("비밀번호 입력")
        left_layout.addWidget(self.pw_in)
        
        # 로그인 정보 저장 체크박스
        self.save_chk = CheckBox("정보 저장 (안전하게 암호화)")
        left_layout.addWidget(self.save_chk)
        
        left_layout.addStretch()
        
        # ----- 우측 컬럼: 안전 속도 설정 -----
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(10, 0, 0, 0)
        
        right_layout.addWidget(StrongBodyLabel("🛡️ 기본 신청 간격 설정"))
        right_layout.addWidget(CaptionLabel("이웃 신청 시 사용할 기본 대기 시간"))
        right_layout.addSpacing(5)
        
        self.radio_fast = RadioButton("빠름 (5~10초)")
        self.radio_normal = RadioButton("보통 (15~20초) - 권장")
        self.radio_normal.setChecked(True)
        self.radio_slow = RadioButton("느림 (30~60초)")
        self.radio_custom = RadioButton("커스텀 간격")
        
        right_layout.addWidget(self.radio_fast)
        right_layout.addWidget(self.radio_normal)
        right_layout.addWidget(self.radio_slow)
        right_layout.addWidget(self.radio_custom)
        
        right_layout.addSpacing(10)
        
        # 커스텀 딜레이 설정
        custom_delay_layout = QVBoxLayout()
        
        self.custom_delay_min = DoubleSpinBox()
        self.custom_delay_min.setMinimum(1.0)
        self.custom_delay_min.setValue(15.0)
        self.custom_delay_min.setPrefix("최소: ")
        self.custom_delay_min.setSuffix("초")
        self.custom_delay_min.setEnabled(False)  # 초기에는 비활성화
        
        self.custom_delay_max = DoubleSpinBox()
        self.custom_delay_max.setMinimum(1.0)
        self.custom_delay_max.setValue(20.0)
        self.custom_delay_max.setPrefix("최대: ")
        self.custom_delay_max.setSuffix("초")
        self.custom_delay_max.setEnabled(False)  # 초기에는 비활성화
        
        custom_delay_layout.addWidget(self.custom_delay_min)
        custom_delay_layout.addWidget(self.custom_delay_max)
        right_layout.addLayout(custom_delay_layout)
        
        right_layout.addSpacing(10)
        
        # 경고 메시지
        self.warning = CaptionLabel(
            "⚠️ 주의: 빠르게 작업할 경우 네이버로부터\n"
            "스팸 계정으로 분류되어 계정이 영구 정지될\n"
            "위험이 있습니다. 신중하게 설정하세요."
        )
        self.warning.setStyleSheet("color: #ff4d4f; font-weight: bold;")
        right_layout.addWidget(self.warning)
        
        right_layout.addStretch()
        
        # 2컬럼 레이아웃에 추가
        top_layout.addWidget(left_widget, 1)
        top_layout.addWidget(right_widget, 1)
        main_layout.addLayout(top_layout)
        
        main_layout.addSpacing(30)
        
        # ===== 하단: 1단 레이아웃 (신청 메시지 영역) =====
        main_layout.addWidget(StrongBodyLabel("💬 신청 메시지"))
        main_layout.addWidget(CaptionLabel("메시지 입력"))
        self.msg_in = TextEdit()
        self.msg_in.setPlaceholderText("메시지 입력 후 '추가' 버튼으로 저장하세요.")
        self.msg_in.setFixedHeight(80)
        main_layout.addWidget(self.msg_in)
        
        # 메시지 추가/삭제 버튼
        msg_btn_layout = QHBoxLayout()
        self.msg_add_btn = PushButton(FIF.ADD, "추가")
        self.msg_del_btn = PushButton(FIF.DELETE, "삭제")
        msg_btn_layout.addWidget(self.msg_add_btn)
        msg_btn_layout.addWidget(self.msg_del_btn)
        msg_btn_layout.addStretch()
        main_layout.addLayout(msg_btn_layout)
        
        # 저장된 메시지 테이블
        main_layout.addWidget(CaptionLabel("저장된 메시지"))
        self.msg_table = TableWidget()
        self.msg_table.setColumnCount(2)
        self.msg_table.setHorizontalHeaderLabels(["선택", "메시지"])
        self.msg_table.setColumnWidth(0, 50)
        
        # 메시지 열을 가능한 모든 공간을 차지하도록 설정
        self.msg_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        
        # 각 행의 높이를 콘텐츠에 맞게 자동 조정
        self.msg_table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        
        # 테이블 편집 불가
        self.msg_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        
        self.msg_table.setFixedHeight(200)
        self._refresh_message_table()
        main_layout.addWidget(self.msg_table)
        
        main_layout.addStretch()

    def _setup_execution_tab(self) -> None:
        """실행 탭 구성 - 블로그 수집 및 이웃 신청 관리"""
        main_layout = QVBoxLayout(self.execution_widget)
        main_layout.setContentsMargins(20, 20, 20, 20)
        
        # ===== 상단: 2컬럼 레이아웃 (타겟 수집 | 수집된 블로그 목록) =====
        top_layout = QHBoxLayout()
        
        # ----- 좌측 컬럼: 타겟 수집 -----
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 10, 0)
        
        left_layout.addWidget(StrongBodyLabel("🔍 타겟 수집"))
        
        # 키워드
        left_layout.addWidget(CaptionLabel("검색 키워드"))
        self.kw_in = LineEdit()
        self.kw_in.setPlaceholderText("검색 키워드 입력 (예: 일상, 요리, 여행)")
        left_layout.addWidget(self.kw_in)
        
        # 수집 개수
        left_layout.addWidget(CaptionLabel("수집 개수"))
        self.cnt_sp = SpinBox()
        self.cnt_sp.setValue(10)
        self.cnt_sp.setRange(1, 100)
        left_layout.addWidget(self.cnt_sp)
        
        left_layout.addSpacing(10)
        
        # 이웃 신청 간격 설정
        left_layout.addWidget(StrongBodyLabel("⏱️ 이웃 신청 간격"))
        left_layout.addWidget(CaptionLabel("각 블로그 신청 사이 대기 시간"))
        self.exec_speed_combo = ComboBox()
        self.exec_speed_combo.addItems(["기본값 사용", "빠름 (5~10초)", "보통 (15~20초)", "느림 (30~60초)"])
        self.exec_speed_combo.setCurrentIndex(0)
        left_layout.addWidget(self.exec_speed_combo)
        
        left_layout.addSpacing(10)
        
        # 수집 버튼과 로딩 인디케이터
        collect_btn_layout = QVBoxLayout()
        
        self.coll_btn = PushButton(FIF.DOWNLOAD, "수집 시작")
        self.coll_btn.setFixedHeight(40)
        collect_btn_layout.addWidget(self.coll_btn)
        
        # 로딩 인디케이터 - ProgressRing 사용 (더 눈에 잘 띔)
        loading_container = QWidget()
        loading_layout = QHBoxLayout(loading_container)
        loading_layout.setContentsMargins(0, 5, 0, 5)
        
        self.collection_progress = ProgressRing(self)
        self.collection_progress.setFixedSize(24, 24)
        self.collection_progress_label = CaptionLabel("수집 중...")
        
        loading_layout.addStretch()
        loading_layout.addWidget(self.collection_progress)
        loading_layout.addSpacing(8)
        loading_layout.addWidget(self.collection_progress_label)
        loading_layout.addStretch()
        
        loading_container.setVisible(False)
        self.loading_container = loading_container
        
        collect_btn_layout.addWidget(loading_container)
        
        left_layout.addLayout(collect_btn_layout)
        
        left_layout.addStretch()
        
        # ----- 우측 컬럼: 수집된 블로그 목록 -----
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(10, 0, 0, 0)
        
        right_layout.addWidget(StrongBodyLabel("📋 수집된 블로그 목록"))
        
        # 테이블 상단: 개수 표시 레이아웃
        table_header_layout = QHBoxLayout()
        self.table_count_label = CaptionLabel("항목: 0")
        self.table_select_all_chk = CheckBox("전체 선택")
        table_header_layout.addWidget(self.table_count_label)
        table_header_layout.addStretch()
        table_header_layout.addWidget(self.table_select_all_chk)
        right_layout.addLayout(table_header_layout)
        
        self.table = TableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["선택", "키워드", "제목"])
        self.table.setColumnWidth(0, 60)
        self.table.setColumnWidth(1, 120)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        right_layout.addWidget(self.table)
        
        # 테이블 관리 버튼
        btn_layout = QHBoxLayout()
        self.del_btn = PushButton(FIF.DELETE, "체크 항목 삭제")
        self.clear_btn = PushButton(FIF.CLOSE, "전체 비우기")
        btn_layout.addWidget(self.del_btn)
        btn_layout.addWidget(self.clear_btn)
        btn_layout.addStretch()
        right_layout.addLayout(btn_layout)
        
        # 오른쪽 컬럼 높이를 왼쪽에 맞추기 위한 Stretch 제거
        # (왼쪽 컬럼이 기준이 되고 오른쪽이 따라감)
        
        # 2컬럼 레이아웃에 추가 (좌측 4 : 우측 6 비율)
        top_layout.addWidget(left_widget, 4)
        top_layout.addWidget(right_widget, 6)
        main_layout.addLayout(top_layout)
        
        main_layout.addSpacing(20)
        
        # ===== 하단: 1단 레이아웃 (실행 버튼, 로그) =====
        # 신청 시작 및 중단 버튼
        btn_start_layout = QHBoxLayout()
        self.start_btn = PrimaryPushButton(FIF.PLAY, "신청 시작")
        self.start_btn.setFixedHeight(40)
        self.stop_btn = PushButton(FIF.CLOSE, "중단")
        self.stop_btn.setFixedHeight(40)
        self.stop_btn.setEnabled(False)
        btn_start_layout.addWidget(self.start_btn)
        btn_start_layout.addWidget(self.stop_btn)
        main_layout.addLayout(btn_start_layout)
        
        # 로그 영역
        main_layout.addWidget(StrongBodyLabel("📝 작업 로그"))
        self.log_box = TextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setFixedHeight(150)
        main_layout.addWidget(self.log_box)
    
    def _setup_stats_tab(self) -> None:
        """통계 탭 구성 (미구현)"""
        layout = QVBoxLayout(self.stats_widget)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # 준비중 메시지
        layout.addStretch()
        coming_soon_label = SubtitleLabel("📊 통계 기능")
        coming_soon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(coming_soon_label)
        
        info_label = BodyLabel("이 기능은 향후 업데이트에서 제공됩니다.\n\n• 일일 작업량 추적\n• 성공/실패 통계\n• 주간 그래프")
        info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(info_label)
        layout.addStretch()

    def _connect_signals(self) -> None:
        """UI 신호 연결"""
        self.coll_btn.clicked.connect(self.start_collection)
        self.del_btn.clicked.connect(self.delete_checked)
        self.clear_btn.clicked.connect(self._clear_table)
        self.start_btn.clicked.connect(self.run_work)
        self.stop_btn.clicked.connect(self._stop_work)
        self.table_select_all_chk.stateChanged.connect(self._toggle_all_checkboxes)
        
        # 메시지 버튼 연결
        self.msg_add_btn.clicked.connect(self._add_message)
        self.msg_del_btn.clicked.connect(self._delete_message)
        
        # 계정 선택 콤보박스 연결 (UI 요소가 모두 생성된 후에 연결)
        self.account_combo.currentTextChanged.connect(self._on_account_selected)
        
        # 계정 정보 저장 체크박스 연결
        self.save_chk.stateChanged.connect(self._on_save_checkbox_changed)
        
        # 속도 설정 라디오 버튼 연결
        self.radio_fast.clicked.connect(self._on_speed_radio_changed)
        self.radio_normal.clicked.connect(self._on_speed_radio_changed)
        self.radio_slow.clicked.connect(self._on_speed_radio_changed)
        self.radio_custom.clicked.connect(self._on_speed_radio_changed)
        
        # 입력 상태 변경 시 버튼 상태 업데이트
        self.kw_in.textChanged.connect(self._update_collection_btn)
        self.msg_in.textChanged.connect(self._update_start_btn)
        self.id_in.textChanged.connect(self._update_start_btn)
        self.pw_in.textChanged.connect(self._update_start_btn)
        self.custom_delay_min.valueChanged.connect(self._update_start_btn)
        self.custom_delay_max.valueChanged.connect(self._update_start_btn)
        
        # 초기 계정 정보 로드 (시그널 연결 후 마지막 사용 계정 정보 표시)
        current_account = self.account_combo.currentText()
        if current_account and current_account != "직접 입력":
            self._on_account_selected(current_account)
    
    def _clear_table(self) -> None:
        """테이블 전체 비우기"""
        self.table.setRowCount(0)
        self._update_table_count()
        self._update_start_btn()
    
    def _update_table_count(self) -> None:
        """테이블 항목 개수 업데이트"""
        count = self.table.rowCount()
        self.table_count_label.setText(f"항목: {count}")
    
    def _toggle_all_checkboxes(self) -> None:
        """전체 선택/해제"""
        is_checked = self.table_select_all_chk.isChecked()
        for i in range(self.table.rowCount()):
            chk_widget = self.table.cellWidget(i, 0)
            if chk_widget:
                cb = chk_widget.findChild(CheckBox)
                if cb:
                    cb.setChecked(is_checked)
    
    def _update_collection_btn(self) -> None:
        """수집 버튼 활성화/비활성화 상태 업데이트"""
        has_keyword = bool(self.kw_in.text().strip())
        self.coll_btn.setEnabled(has_keyword)
    
    def _append_log(self, message: str) -> None:
        """로그 박스에 메시지 추가 (워커 시그널 연결용 헬퍼)"""
        self.log_box.append(message)
    
    def _update_start_btn(self) -> None:
        """신청 시작 버튼 활성화/비활성화 상태 업데이트"""
        has_table_data = self.table.rowCount() > 0
        
        # 테이블에 데이터가 있으면 활성화
        if has_table_data:
            self.start_btn.setEnabled(True)
            self.start_btn.setToolTip("이웃 신청 시작")
        else:
            self.start_btn.setEnabled(False)
            self.start_btn.setToolTip("블로그 목록 필요 (수집 필요)")

    def start_collection(self) -> None:
        """블로그 수집 시작
        
        입력한 키워드로 네이버 블로그를 검색하고 결과를 테이블에 추가합니다.
        """
        # 중복 실행 방지
        if self.is_collecting:
            return
        
        keyword = self.kw_in.text().strip()
        if not keyword:
            self.log_box.append("⚠️ 검색 키워드를 입력해주세요.")
            return
        
        # 기존 워커가 있으면 완전히 정리
        if self.collection_worker is not None:
            if self.collection_worker.isRunning():
                self.log_box.append("⚠️ 이미 수집 작업이 진행 중입니다.")
                return
            
            # 모든 시그널 연결 끊기
            try:
                self.collection_worker.log.disconnect()
                self.collection_worker.collected.disconnect()
                self.collection_worker.finished.disconnect()
            except:
                pass
            
            self.collection_worker.deleteLater()
            self.collection_worker = None
        
        # 수집 중 플래그 설정
        self.is_collecting = True
        
        self.coll_btn.setEnabled(False)
        self.coll_btn.setText("수집 중...")
        self.kw_in.setEnabled(False)
        self.cnt_sp.setEnabled(False)
        
        # 로딩 인디케이터 표시
        self.loading_container.setVisible(True)
        
        # 새 워커 생성
        self.collection_worker = CollectorWorker(keyword, self.cnt_sp.value())
        
        # 시그널 연결
        self.collection_worker.log.connect(self._append_log)
        self.collection_worker.collected.connect(self.on_collected)
        self.collection_worker.finished.connect(self._on_collection_finished)
        
        self.collection_worker.start()
    
    def _on_collection_finished(self) -> None:
        """수집 완료 후 UI 상태 복원"""
        # 수집 중 플래그 해제
        self.is_collecting = False
        
        # 로딩 인디케이터 숨기기
        self.loading_container.setVisible(False)
        
        self.coll_btn.setEnabled(True)
        self.coll_btn.setText("수집 시작")
        self.kw_in.setEnabled(True)
        self.cnt_sp.setEnabled(True)
        self._update_start_btn()

    def on_collected(self, keyword: str, count: int, data_list: list) -> None:
        """수집 완료 시 테이블에 데이터 추가
        
        Args:
            keyword: 검색 키워드
            count: 수집된 블로그 개수
            data_list: (제목, URL) 튜플 리스트
        """
        if count == 0:
            self.log_box.append(f"⚠️ '{keyword}'의 검색 결과가 없습니다.")
            return
        
        for title, url in data_list:
            row = self.table.rowCount()
            self.table.insertRow(row)
            
            # 체크박스 위젯 생성
            chk_widget = QWidget()
            chk_layout = QHBoxLayout(chk_widget)
            cb = CheckBox()
            chk_layout.addWidget(cb)
            chk_layout.setAlignment(Qt.AlignCenter)
            chk_layout.setContentsMargins(0, 0, 0, 0)
            self.table.setCellWidget(row, 0, chk_widget)
            
            # 데이터 추가 (URL은 내부적으로만 저장, 테이블에는 표시하지 않음)
            self.table.setItem(row, 1, QTableWidgetItem(keyword))
            
            # 제목 아이템 생성하고 URL을 UserRole로 저장
            title_item = QTableWidgetItem(title)
            title_item.setData(Qt.ItemDataRole.UserRole, url)  # URL을 데이터로 저장
            self.table.setItem(row, 2, title_item)
        
        self._update_table_count()
        self._update_start_btn()
        self.log_box.append(f"📋 테이블에 {count}개 항목 추가됨")

    def delete_checked(self) -> None:
        """테이블에서 체크된 항목 삭제"""
        deleted_count = 0
        for i in range(self.table.rowCount() - 1, -1, -1):
            chk_widget = self.table.cellWidget(i, 0)
            if chk_widget:
                cb = chk_widget.findChild(CheckBox)
                if cb and cb.isChecked():
                    self.table.removeRow(i)
                    deleted_count += 1
        
        if deleted_count > 0:
            self.log_box.append(f"🗑️ {deleted_count}개 항목 삭제됨")
        self._update_table_count()
        self._update_start_btn()
        self.table_select_all_chk.setChecked(False)

    def run_work(self) -> None:
        """이웃 신청 작업 시작
        
        테이블의 URL 목록으로 이웃 신청을 시작합니다.
        """
        # 계정 정보 가져오기
        account_id = self.account_combo.currentText()
        
        if account_id != "직접 입력" and account_id:
            # 저장된 계정 사용
            user_id = account_id
            password = load_credentials(account_id)
            
            if not password:
                InfoBar.error(
                    title="오류",
                    content="계정 정보를 불러올 수 없습니다.",
                    orient=Qt.Orientation.Horizontal,
                    isClosable=True,
                    duration=3000,
                    parent=self
                )
                return
        else:
            # 직접 입력된 정보 사용
            user_id = self.id_in.text().strip()
            password = self.pw_in.text().strip()
            
            is_valid, error_msg = validate_credentials(user_id, password)
            if not is_valid:
                InfoBar.error(
                    title="입력 오류",
                    content=error_msg,
                    orient=Qt.Orientation.Horizontal,
                    isClosable=True,
                    duration=3000,
                    parent=self
                )
                return
            
            # 저장 옵션 확인 (이미 저장된 계정이 아닐 때만)
            if self.save_chk.isChecked():
                # 이미 저장된 계정인지 확인
                saved_accounts = get_saved_accounts()
                if user_id not in saved_accounts:
                    # 새로운 계정이므로 저장
                    if save_credentials(user_id, password):
                        # 콤보박스에 추가
                        if self.account_combo.findText(user_id) < 0:
                            self.account_combo.addItem(user_id)
                        
                        InfoBar.success(
                            title="저장 완료",
                            content="계정 정보가 안전하게 저장되었습니다.",
                            orient=Qt.Orientation.Horizontal,
                            isClosable=True,
                            duration=2000,
                            parent=self
                        )
                # 이미 저장된 계정이면 아무것도 하지 않음 (중복 저장 방지)
        
        # 필수 항목 검증
        has_msg = len(load_messages()) > 0
        has_table = self.table.rowCount() > 0
        
        if not has_msg or not has_table:
            # 필수 항목 확인 메시지박스
            missing_items = []
            if not has_msg:
                missing_items.append("저장된 신청 메시지")
            if not has_table:
                missing_items.append("블로그 목록")
            
            message = f"다음 항목을 확인해주세요:\n\n" + "\n".join([f"• {item}" for item in missing_items])
            MessageBox("필수 입력 사항", message, self).exec()
            return
        
        # URL 리스트 수집 (제목 아이템의 UserRole에 저장된 URL 가져오기)
        url_list = []
        for i in range(self.table.rowCount()):
            title_item = self.table.item(i, 2)
            if title_item:
                url = title_item.data(Qt.ItemDataRole.UserRole)
                if url:
                    url_list.append(url)
        
        if not url_list:
            self.log_box.append("⚠️ 테이블에 항목이 없습니다.")
            return
        
        # 속도 설정 - 실행 탭의 "이번 실행 속도" 우선, 아니면 설정 탭의 기본값 사용
        exec_speed = self.exec_speed_combo.currentText()
        
        if exec_speed == "빠름 (5~10초)":
            delay = SPEED_PRESETS["fast"]
            self.log_box.append(f"⚡ 빠름 속도: {delay[0]}~{delay[1]}초")
        elif exec_speed == "보통 (15~20초)":
            delay = SPEED_PRESETS["normal"]
            self.log_box.append(f"⚙️ 보통 속도: {delay[0]}~{delay[1]}초")
        elif exec_speed == "느림 (30~60초)":
            delay = SPEED_PRESETS["slow"]
            self.log_box.append(f"🐢 느림 속도: {delay[0]}~{delay[1]}초")
        else:
            # "기본값 사용" - 설정 탭에서 가져오기
            if self.radio_fast.isChecked():
                delay = SPEED_PRESETS["fast"]
                self.log_box.append(f"⚡ 빠름 속도: {delay[0]}~{delay[1]}초")
            elif self.radio_normal.isChecked():
                delay = SPEED_PRESETS["normal"]
                self.log_box.append(f"⚙️ 보통 속도: {delay[0]}~{delay[1]}초")
            elif self.radio_slow.isChecked():
                delay = SPEED_PRESETS["slow"]
                self.log_box.append(f"🐢 느림 속도: {delay[0]}~{delay[1]}초")
            elif self.radio_custom.isChecked():
                # 커스텀 딜레이 사용
                custom_min = self.custom_delay_min.value()
                custom_max = self.custom_delay_max.value()
                
                if custom_min > custom_max:
                    self.log_box.append("⚠️ 최소 딜레이가 최대 딜레이보다 클 수 없습니다.")
                    return
                
                delay = (custom_min, custom_max)
                self.log_box.append(f"⚙️ 커스텀 딜레이 사용: {custom_min}초 ~ {custom_max}초")
            else:
                # 기본값 (보통)
                delay = SPEED_PRESETS["normal"]
                self.log_box.append(f"⚙️ 보통 속도: {delay[0]}~{delay[1]}초")
        
        # 메시지 리스트 (저장된 메시지 사용)
        msgs = load_messages()
        if not msgs:
            self.log_box.append("⚠️ 저장된 신청 메시지가 없습니다. 먼저 메시지를 추가해주세요.")
            return
        
        # 기존 워커가 실행 중이면 경고
        if self.request_worker is not None and self.request_worker.isRunning():
            self.log_box.append("⚠️ 이미 이웃 신청 작업이 진행 중입니다.")
            return
        
        # Worker 시작
        self.request_worker = NeighborRequester(
            user_id,
            password,
            url_list,
            msgs,
            delay
        )
        
        self.request_worker.log.connect(lambda m: self.log_box.append(m))
        self.request_worker.finished.connect(self._on_work_finished)
        
        # UI 상태 업데이트
        self._set_work_in_progress(True)
        self.request_worker.start()
    
    def _set_work_in_progress(self, in_progress: bool) -> None:
        """작업 진행 중 UI 상태 관리
        
        Args:
            in_progress: 작업 진행 중 여부
        """
        if in_progress:
            # 작업 진행 중: 버튼/입력 필드 비활성화
            self.pivot.setEnabled(False)  # 탭 전환 비활성화
            self.start_btn.setEnabled(False)
            self.stop_btn.setEnabled(True)
            self.exec_speed_combo.setEnabled(False)
            self.account_combo.setEnabled(False)
            self.delete_account_btn.setEnabled(False)
            self.id_in.setEnabled(False)
            self.pw_in.setEnabled(False)
            self.save_chk.setEnabled(False)
            self.msg_in.setEnabled(False)
            self.msg_add_btn.setEnabled(False)
            self.msg_del_btn.setEnabled(False)
            self.msg_table.setEnabled(False)
            self.table.setEnabled(False)
            self.del_btn.setEnabled(False)
            self.clear_btn.setEnabled(False)
            self.coll_btn.setEnabled(False)
            self.kw_in.setEnabled(False)
            self.cnt_sp.setEnabled(False)
        else:
            # 작업 완료: 조건에 따라 활성/비활성화
            self.pivot.setEnabled(True)  # 탭 전환 활성화
            self.stop_btn.setEnabled(False)
            self.exec_speed_combo.setEnabled(True)
            self.account_combo.setEnabled(True)
            # 계정 선택 상태에 따라 입력 필드와 삭제 버튼 활성화
            account_id = self.account_combo.currentText()
            if account_id != "직접 입력" and account_id:
                self.delete_account_btn.setEnabled(True)
                self.id_in.setEnabled(False)
                self.pw_in.setEnabled(False)
                self.save_chk.setEnabled(False)
            else:
                self.delete_account_btn.setEnabled(False)
                self.id_in.setEnabled(True)
                self.pw_in.setEnabled(True)
                self.save_chk.setEnabled(True)
            self.msg_in.setEnabled(True)
            self.msg_add_btn.setEnabled(True)
            self.msg_del_btn.setEnabled(True)
            self.msg_table.setEnabled(True)
            self.table.setEnabled(True)
            self.del_btn.setEnabled(True)
            self.clear_btn.setEnabled(True)
            self.coll_btn.setEnabled(True)
            self.kw_in.setEnabled(True)
            self.cnt_sp.setEnabled(True)
            # 버튼 상태는 조건에 따라 업데이트
            self._update_collection_btn()
            self._update_start_btn()
    
    def _on_work_finished(self, success: bool, message: str) -> None:
        """작업 완료 후 UI 복원
        
        Args:
            success: 작업 성공 여부
            message: 완료 메시지
        """
        self._set_work_in_progress(False)
        self.log_box.append(message)
    
    def _stop_work(self) -> None:
        """작업 중단"""
        if self.request_worker is not None and self.request_worker.isRunning():
            if hasattr(self.request_worker, 'stop'):
                self.request_worker.stop()
            self.log_box.append("⏹️ 작업 중단됨")
            self._set_work_in_progress(False)
    
    def _refresh_message_table(self) -> None:
        """저장된 메시지 테이블 새로고침"""
        messages = load_messages()
        self.msg_table.setRowCount(len(messages))
        
        for row, message in enumerate(messages):
            # 선택 체크박스
            checkbox = CheckBox()
            self.msg_table.setCellWidget(row, 0, checkbox)
            
            # 메시지를 QLabel 위젯으로 표시 (자동 줄바꿈)
            label = QLabel(message)
            label.setWordWrap(True)
            label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            label.setStyleSheet("padding: 5px;")
            self.msg_table.setCellWidget(row, 1, label)
        
        # 행 높이를 콘텐츠에 맞게 자동 조정
        self.msg_table.resizeRowsToContents()
    
    def _add_message(self) -> None:
        """신청 메시지 추가"""
        message = self.msg_in.toPlainText().strip()
        
        if not message:
            InfoBar.warning(
                title="입력 오류",
                content="메시지를 입력해주세요.",
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                duration=3000,
                parent=self
            )
            return
        
        if add_message(message):
            InfoBar.success(
                title="성공",
                content=f"메시지가 저장되었습니다.",
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                duration=2000,
                parent=self
            )
            self.msg_in.clear()
            self._refresh_message_table()
        else:
            InfoBar.warning(
                title="중복",
                content="이미 존재하는 메시지입니다.",
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                duration=3000,
                parent=self
            )
    
    def _delete_message(self) -> None:
        """선택한 신청 메시지 삭제"""
        selected_messages = []
        
        for row in range(self.msg_table.rowCount()):
            checkbox = self.msg_table.cellWidget(row, 0)
            if isinstance(checkbox, CheckBox) and checkbox.isChecked():
                # QLabel 위젯에서 텍스트 가져오기
                label = self.msg_table.cellWidget(row, 1)
                if isinstance(label, QLabel):
                    message = label.text()
                    selected_messages.append(message)
        
        if not selected_messages:
            InfoBar.warning(
                title="선택 안 됨",
                content="삭제할 메시지를 선택해주세요.",
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                duration=3000,
                parent=self
            )
            return
        
        if delete_messages(selected_messages):
            InfoBar.success(
                title="삭제 완료",
                content=f"{len(selected_messages)}개의 메시지가 삭제되었습니다.",
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                duration=2000,
                parent=self
            )
            self._refresh_message_table()
        else:
            InfoBar.warning(
                title="오류",
                content="메시지 삭제에 실패했습니다.",
                orient=Qt.Orientation.Horizontal,
                isClosable=True,
                duration=3000,
                parent=self
            )
    
    def _on_speed_radio_changed(self) -> None:
        """속도 설정 라디오 버튼 변경 시 커스텀 스핀박스 활성화/비활성화"""
        is_custom = self.radio_custom.isChecked()
        self.custom_delay_min.setEnabled(is_custom)
        self.custom_delay_max.setEnabled(is_custom)
    
    def _on_save_checkbox_changed(self, state: int) -> None:
        """저장 체크박스 상태 변경 시 자동 저장/삭제"""
        # 직접 입력 모드가 아니면 무시
        if self.account_combo.currentText() != "직접 입력":
            return
        
        user_id = self.id_in.text().strip()
        password = self.pw_in.text().strip()
        
        # 체크박스가 체크된 경우 - 저장
        if state == Qt.CheckState.Checked.value:
            # 유효성 검사
            is_valid, error_msg = validate_credentials(user_id, password)
            if not is_valid:
                # 유효하지 않으면 체크 해제
                self.save_chk.blockSignals(True)
                self.save_chk.setChecked(False)
                self.save_chk.blockSignals(False)
                
                InfoBar.error(
                    title="입력 오류",
                    content=error_msg,
                    orient=Qt.Orientation.Horizontal,
                    isClosable=True,
                    duration=3000,
                    parent=self
                )
                return
            
            # 계정 정보 저장
            if save_credentials(user_id, password):
                # 콤보박스에 추가
                if self.account_combo.findText(user_id) < 0:
                    self.account_combo.addItem(user_id)
                
                InfoBar.success(
                    title="저장 완료",
                    content=f"'{user_id}' 계정 정보가 안전하게 저장되었습니다.",
                    orient=Qt.Orientation.Horizontal,
                    isClosable=True,
                    duration=2000,
                    parent=self
                )
            else:
                # 저장 실패 시 체크 해제
                self.save_chk.blockSignals(True)
                self.save_chk.setChecked(False)
                self.save_chk.blockSignals(False)
                
                InfoBar.error(
                    title="저장 실패",
                    content="계정 정보 저장에 실패했습니다.",
                    orient=Qt.Orientation.Horizontal,
                    isClosable=True,
                    duration=3000,
                    parent=self
                )
        
        # 체크박스가 해제된 경우 - 저장된 정보 삭제 (선택적)
        else:
            # 이미 저장된 계정이면 삭제 확인
            if user_id and self.account_combo.findText(user_id) >= 0:
                w = MessageBox(
                    "계정 정보 삭제",
                    f"'{user_id}' 계정 정보를 삭제하시겠습니까?",
                    self
                )
                
                if w.exec():
                    if delete_credentials(user_id):
                        # 콤보박스에서 제거
                        index = self.account_combo.findText(user_id)
                        if index >= 0:
                            self.account_combo.removeItem(index)
                        
                        InfoBar.success(
                            title="삭제 완료",
                            content=f"'{user_id}' 계정 정보가 삭제되었습니다.",
                            orient=Qt.Orientation.Horizontal,
                            isClosable=True,
                            duration=2000,
                            parent=self
                        )
                else:
                    # 삭제 취소 시 체크박스 다시 체크
                    self.save_chk.blockSignals(True)
                    self.save_chk.setChecked(True)
                    self.save_chk.blockSignals(False)
    
    def _on_account_selected(self, account_id: str) -> None:
        """저장된 계정 선택 시 호출
        
        Args:
            account_id: 선택된 계정 ID
        """
        if account_id == "직접 입력" or not account_id:
            # 직접 입력 모드
            self.id_in.clear()
            self.pw_in.clear()
            self.id_in.setEnabled(True)
            self.pw_in.setEnabled(True)
            self.save_chk.setChecked(False)
            self.save_chk.setEnabled(True)
            self.delete_account_btn.setEnabled(False)
        else:
            # 저장된 계정 로드
            password = load_credentials(account_id)
            
            if password:
                # 성공적으로 로드
                self.id_in.setText(account_id)
                self.pw_in.setText(password)
                self.id_in.setEnabled(False)  # 읽기 전용
                self.pw_in.setEnabled(False)  # 읽기 전용
                self.save_chk.setChecked(True)
                self.save_chk.setEnabled(False)
                self.delete_account_btn.setEnabled(True)
                
                InfoBar.success(
                    title="계정 로드",
                    content=f"'{account_id}' 계정 정보를 불러왔습니다.",
                    orient=Qt.Orientation.Horizontal,
                    isClosable=True,
                    duration=2000,
                    parent=self
                )
            else:
                # 로드 실패 (수동 삭제된 경우)
                w = MessageBox(
                    "계정 정보 오류",
                    f"'{account_id}' 계정의 비밀번호를 불러올 수 없습니다.\n"
                    "계정이 수동으로 삭제되었을 수 있습니다.\n\n"
                    "목록에서 제거하시겠습니까?",
                    self
                )
                
                if w.exec():
                    delete_credentials(account_id)
                    # 콤보박스에서 제거
                    index = self.account_combo.findText(account_id)
                    if index >= 0:
                        self.account_combo.removeItem(index)
                    self.account_combo.setCurrentText("직접 입력")
    
    def _delete_account(self) -> None:
        """계정 정보 삭제"""
        account_id = self.account_combo.currentText()
        
        if account_id == "직접 입력" or not account_id:
            return
        
        # 확인 대화상자
        w = MessageBox(
            "계정 삭제 확인",
            f"'{account_id}' 계정 정보를 삭제하시겠습니까?\n\n"
            "이 작업은 되돌릴 수 없습니다.",
            self
        )
        
        if w.exec():
            if delete_credentials(account_id):
                # 콤보박스에서 제거
                index = self.account_combo.findText(account_id)
                if index >= 0:
                    self.account_combo.removeItem(index)
                
                # 직접 입력 모드로 전환
                self.account_combo.setCurrentText("직접 입력")
                
                InfoBar.success(
                    title="삭제 완료",
                    content=f"'{account_id}' 계정 정보가 안전하게 삭제되었습니다.",
                    orient=Qt.Orientation.Horizontal,
                    isClosable=True,
                    duration=3000,
                    parent=self
                )
            else:
                InfoBar.error(
                    title="삭제 실패",
                    content="계정 정보 삭제에 실패했습니다.",
                    orient=Qt.Orientation.Horizontal,
                    isClosable=True,
                    duration=3000,
                    parent=self
                )

    def _setup_stats_tab(self) -> None:
        """통계 탭 구성 - 일일/주간 통계, 계정 정보"""
        main_layout = QVBoxLayout(self.stats_widget)
        main_layout.setContentsMargins(30, 30, 30, 30)
        main_layout.setSpacing(20)
        
        # 제목
        title = TitleLabel("📊 통계")
        main_layout.addWidget(title)
        
        # 오늘의 통계 카드
        today_card = CardWidget(self.stats_widget)
        today_layout = QVBoxLayout(today_card)
        today_layout.setContentsMargins(20, 20, 20, 20)
        today_layout.setSpacing(15)
        
        today_title = SubtitleLabel("오늘의 통계")
        today_layout.addWidget(today_title)
        
        # 통계 정보를 담을 컨테이너
        stats_container = QWidget()
        stats_grid = QVBoxLayout(stats_container)
        stats_grid.setSpacing(10)
        
        # 오늘 신청한 개수
        self.today_count_label = BodyLabel("오늘 신청: 0개")
        self.today_count_label.setStyleSheet("font-size: 16px; font-weight: bold;")
        stats_grid.addWidget(self.today_count_label)
        
        # 남은 개수
        self.remaining_count_label = BodyLabel("남은 개수: 100개")
        self.remaining_count_label.setStyleSheet("font-size: 16px;")
        stats_grid.addWidget(self.remaining_count_label)
        
        # 진행률 바
        self.progress_bar = ProgressBar(self.stats_widget)
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(100)
        self.progress_bar.setValue(0)
        stats_grid.addWidget(self.progress_bar)
        
        today_layout.addWidget(stats_container)
        main_layout.addWidget(today_card)
        
        # 주간 통계 카드
        week_card = CardWidget(self.stats_widget)
        week_layout = QVBoxLayout(week_card)
        week_layout.setContentsMargins(20, 20, 20, 20)
        week_layout.setSpacing(15)
        
        week_title = SubtitleLabel("최근 7일 통계")
        week_layout.addWidget(week_title)
        
        # 주간 통계 테이블
        self.week_table = TableWidget(self.stats_widget)
        self.week_table.setColumnCount(2)
        self.week_table.setHorizontalHeaderLabels(["날짜", "신청 개수"])
        self.week_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.week_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.week_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.week_table.setMaximumHeight(250)
        
        week_layout.addWidget(self.week_table)
        main_layout.addWidget(week_card)
        
        # 계정 및 메시지 정보 카드
        info_card = CardWidget(self.stats_widget)
        info_layout = QVBoxLayout(info_card)
        info_layout.setContentsMargins(20, 20, 20, 20)
        info_layout.setSpacing(15)
        
        info_title = SubtitleLabel("기타 정보")
        info_layout.addWidget(info_title)
        
        # 계정 정보
        self.account_info_label = BodyLabel("저장된 계정: 0개")
        self.account_info_label.setStyleSheet("font-size: 14px;")
        info_layout.addWidget(self.account_info_label)
        
        # 마지막 사용 계정
        self.last_account_label = BodyLabel("마지막 사용: 없음")
        self.last_account_label.setStyleSheet("font-size: 14px;")
        info_layout.addWidget(self.last_account_label)
        
        # 메시지 개수
        self.message_count_label = BodyLabel("등록된 메시지: 0개")
        self.message_count_label.setStyleSheet("font-size: 14px;")
        info_layout.addWidget(self.message_count_label)
        
        main_layout.addWidget(info_card)
        
        # 새로고침 버튼
        refresh_btn = PrimaryPushButton("🔄 새로고침", self.stats_widget)
        refresh_btn.clicked.connect(self._refresh_stats)
        main_layout.addWidget(refresh_btn)
        
        main_layout.addStretch()
    
    def _on_stats_tab_clicked(self) -> None:
        """통계 탭 클릭 시 호출 - 통계 데이터 새로고침"""
        self.stacked_widget.setCurrentWidget(self.stats_widget)
        self._refresh_stats()
    
    def _refresh_stats(self) -> None:
        """통계 데이터 새로고침"""
        from datetime import datetime, timedelta
        from ..config import get_daily_work_count
        from ..constants import DAILY_WORK_LIMIT
        
        # 오늘의 통계
        today_count = get_daily_work_count()
        remaining = max(0, DAILY_WORK_LIMIT - today_count)
        
        self.today_count_label.setText(f"오늘 신청: {today_count}개")
        self.remaining_count_label.setText(f"남은 개수: {remaining}개")
        
        # 진행률 계산
        progress = min(100, int((today_count / DAILY_WORK_LIMIT) * 100))
        self.progress_bar.setValue(progress)
        
        # 진행률에 따라 색상 변경
        if progress >= 100:
            self.progress_bar.setStyleSheet("QProgressBar::chunk { background-color: #d32f2f; }")
        elif progress >= 80:
            self.progress_bar.setStyleSheet("QProgressBar::chunk { background-color: #f57c00; }")
        else:
            self.progress_bar.setStyleSheet("QProgressBar::chunk { background-color: #388e3c; }")
        
        # 주간 통계
        config = load_config()
        daily_work = config.get("daily_work", {})
        
        # 최근 7일 데이터 생성
        self.week_table.setRowCount(0)
        today = datetime.now()
        
        for i in range(6, -1, -1):  # 7일 전부터 오늘까지
            date = today - timedelta(days=i)
            date_str = date.strftime("%Y-%m-%d")
            display_date = date.strftime("%m월 %d일 (%a)")
            
            # 요일 한글로 변환
            weekday_map = {
                "Mon": "월", "Tue": "화", "Wed": "수",
                "Thu": "목", "Fri": "금", "Sat": "토", "Sun": "일"
            }
            for eng, kor in weekday_map.items():
                display_date = display_date.replace(eng, kor)
            
            count = daily_work.get(date_str, 0)
            
            row = self.week_table.rowCount()
            self.week_table.insertRow(row)
            self.week_table.setItem(row, 0, QTableWidgetItem(display_date))
            self.week_table.setItem(row, 1, QTableWidgetItem(f"{count}개"))
        
        # 계정 정보
        saved_accounts = get_saved_accounts()
        self.account_info_label.setText(f"저장된 계정: {len(saved_accounts)}개")
        
        last_account = get_last_used_account()
        if last_account:
            self.last_account_label.setText(f"마지막 사용: {last_account}")
        else:
            self.last_account_label.setText("마지막 사용: 없음")
        
        # 메시지 개수
        messages = load_messages()
        self.message_count_label.setText(f"등록된 메시지: {len(messages)}개")
