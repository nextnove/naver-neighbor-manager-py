"""상수 정의"""
from typing import Any
import random

CONFIG_FILE: str = "config.json"

IPHONE_CONTEXT: dict[str, Any] = {
    "user_agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.0 Mobile/15E148 Safari/604.1",
    "viewport": {'width': 390, 'height': 844},
    "has_touch": True,
    "is_mobile": True
}

# Collector Worker 설정
COLLECTOR_SCROLL_COUNT: int = 15  # 스크롤 횟수
COLLECTOR_INITIAL_DELAY: float = 2.0  # 페이지 로딩 대기 시간 (초)
COLLECTOR_SCROLL_WHEEL: int = 4000  # 마우스 스크롤 픽셀
COLLECTOR_SCROLL_DELAY: float = 1.5  # 스크롤 후 대기 시간 (초)

# Requester Worker 설정
REQUESTER_LOGIN_TIMEOUT: int = 60000  # 로그인 타임아웃 (밀리초)
REQUESTER_PAGE_LOAD_DELAY_MIN: float = 2.0  # 페이지 로딩 최소 대기 (초)
REQUESTER_PAGE_LOAD_DELAY_MAX: float = 4.0  # 페이지 로딩 최대 대기 (초)
REQUESTER_BUTTON_CLICK_DELAY: float = 1.5  # 버튼 클릭 후 대기 (초)
REQUESTER_LOGIN_RETRY_COUNT: int = 3  # 로그인 재시도 횟수

# 속도 설정 프리셋 (최소 딜레이, 최대 딜레이)
SPEED_PRESETS: dict[str, tuple[float, float]] = {
    "fast": (5, 10),      # 빠름
    "normal": (15, 20),   # 보통
    "slow": (30, 60),     # 느림
}

# ============ 보안 강화 설정 ============

# 1. 인간적인 행동 패턴
TYPING_SPEED_MIN: float = 0.05  # 타이핑 최소 속도 (초/글자)
TYPING_SPEED_MAX: float = 0.15  # 타이핑 최대 속도 (초/글자)
CLICK_DELAY_MIN: float = 0.3    # 클릭 후 최소 딜레이 (초)
CLICK_DELAY_MAX: float = 1.0    # 클릭 후 최대 딜레이 (초)
SCROLL_DELAY_MIN: float = 0.8   # 스크롤 후 최소 딜레이 (초)
SCROLL_DELAY_MAX: float = 2.5   # 스크롤 후 최대 딜레이 (초)
SCROLL_SIZE_MIN: int = 2000     # 스크롤 최소 크기 (픽셀)
SCROLL_SIZE_MAX: int = 6000     # 스크롤 최대 크기 (픽셀)

# 2. 불규칙한 딜레이 변동
DELAY_RANDOM_VARIANCE: float = 3.0  # 딜레이에 ±N초 랜덤 변동 (더 자연스러운 패턴)

# 3. 마우스 움직임 시뮬레이션
MOUSE_MOVE_POINTS: int = 5  # 마우스 이동 경로 점 개수
MOUSE_MOVE_DELAY_MIN: float = 0.05
MOUSE_MOVE_DELAY_MAX: float = 0.15

# 4. 읽기 시간 시뮬레이션
READING_TIME_MIN: float = 0.5   # 최소 읽기 시간 (초)
READING_TIME_MAX: float = 2.0   # 최대 읽기 시간 (초)

# 5. 일일 작업량 제한
DAILY_WORK_LIMIT: int = 100      # 일일 최대 이웃 신청 개수
DAILY_LIMIT_WARNING: int = 100   # 경고 시작 개수

# 6. 로그인 실패 관련
MAX_LOGIN_ATTEMPTS: int = 3     # 최대 로그인 시도 횟수
LOGIN_ATTEMPT_DELAY_MIN: float = 5.0   # 로그인 실패 후 대기 최소값 (초)
LOGIN_ATTEMPT_DELAY_MAX: float = 10.0  # 로그인 실패 후 대기 최대값 (초)

# 7. Cookie/Session 관리
COOKIE_STORAGE_PATH: str = "cookies"  # 쿠키 저장 경로
SESSION_REUSE_ENABLED: bool = True    # 세션 재사용 활성화

# 8. WebDriver 탐지 우회 설정
BROWSER_ARGS: list[str] = [
    "--disable-blink-features=AutomationControlled",  # WebDriver 탐지 우회
    "--disable-dev-shm-usage",                        # 메모리 부족 방지
    "--no-first-run",                                 # 첫 실행 화면 스킵
    "--no-default-browser-check",                     # 기본 브라우저 확인 스킵
]

# 9. HTTP 요청 헤더 최적화
DEFAULT_HEADERS: dict[str, str] = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Encoding": "gzip, deflate",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
    "Cache-Control": "max-age=0",
    "Connection": "keep-alive",
    "DNT": "1",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Pragma": "no-cache",
}

# 10. Cookie 저장 경로
COOKIES_DIR: str = "cookies"

# 11. 마우스 움직임 시뮬레이션
MOUSE_MOVE_STEPS: int = random.randint(5, 10)  # 마우스 이동 단계 수 (5~10)
MOUSE_MOVE_DURATION_MIN: float = 0.3  # 마우스 이동 최소 시간 (초)
MOUSE_MOVE_DURATION_MAX: float = 0.8  # 마우스 이동 최대 시간 (초)


# 12. IP 차단 감지
BLOCKED_MESSAGES: list[str] = [
    "접근이 차단되었습니다",
    "악의적인 접근으로 판단",
    "비정상적인 접근",
    "보안 검사가 필요합니다",
    "일시적으로 이용이 제한",
    "자동 입력 방지",
]
