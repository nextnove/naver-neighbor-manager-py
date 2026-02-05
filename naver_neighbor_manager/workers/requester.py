"""이웃 신청 Worker"""
import logging
import time
import random
import pyperclip
from typing import Optional
from PySide6.QtCore import QThread, Signal as pyqtSignal
from playwright.sync_api import sync_playwright, BrowserContext, Browser, Playwright
from ..constants import (
    IPHONE_CONTEXT,
    REQUESTER_LOGIN_TIMEOUT,
    REQUESTER_PAGE_LOAD_DELAY_MIN,
    REQUESTER_PAGE_LOAD_DELAY_MAX,
    REQUESTER_BUTTON_CLICK_DELAY,
    REQUESTER_LOGIN_RETRY_COUNT,
    TYPING_SPEED_MIN,
    TYPING_SPEED_MAX,
    CLICK_DELAY_MIN,
    CLICK_DELAY_MAX,
    DELAY_RANDOM_VARIANCE,
    BROWSER_ARGS,
    DEFAULT_HEADERS,
    DAILY_WORK_LIMIT,
    DAILY_LIMIT_WARNING,
    READING_TIME_MIN,
    READING_TIME_MAX,
    MOUSE_MOVE_STEPS,
    MOUSE_MOVE_DURATION_MIN,
    MOUSE_MOVE_DURATION_MAX,
    BLOCKED_MESSAGES,
)
from ..config import (
    validate_credentials,
    validate_delay_range,
    increment_daily_work_count,
    get_daily_work_count,
    check_daily_limit_warning,
    save_cookies,
    load_cookies,
)

logger = logging.getLogger(__name__)


class NeighborRequester(QThread):
    """네이버 블로그 이웃 신청을 수행하는 워커
    
    로그인 후 제공된 블로그 목록에 자동으로 이웃 신청을 진행합니다.
    """
    log = pyqtSignal(str)  # 로그 메시지 신호
    finished = pyqtSignal(bool, str)  # 성공 여부, 메시지

    def __init__(
        self,
        naver_id: str,
        naver_pw: str,
        url_list: list[str],
        messages: list[str],
        delay_range: tuple[float, float],
    ) -> None:
        """
        Args:
            naver_id: 네이버 ID
            naver_pw: 네이버 비밀번호
            url_list: 이웃 신청할 블로그 URL 리스트
            messages: 이웃 신청 메시지 목록
            delay_range: (최소 딜레이, 최대 딜레이) 튜플 (초)
        """
        super().__init__()
        self.naver_id: str = naver_id
        self.naver_pw: str = naver_pw
        self.url_list: list[str] = url_list
        self.messages: list[str] = messages
        self.delay_range: tuple[float, float] = delay_range
        self.running: bool = True

    def run(self) -> None:
        """스레드 실행 - 이웃 신청 수행"""
        # 입력값 검증
        valid, err_msg = validate_credentials(self.naver_id, self.naver_pw)
        if not valid:
            logger.error(f"인증 오류: {err_msg}")
            self.finished.emit(False, err_msg)
            return
        
        valid, err_msg = validate_delay_range(self.delay_range[0], self.delay_range[1])
        if not valid:
            logger.error(f"설정 오류: {err_msg}")
            self.finished.emit(False, err_msg)
            return
        
        # 일일 작업량 확인
        today_count = get_daily_work_count()
        if check_daily_limit_warning():
            warning_msg = f"⚠️ 오늘 {today_count}개 신청 완료 (제한: {DAILY_WORK_LIMIT}개)"
            logger.warning(warning_msg)
            self.log.emit(warning_msg)
        
        if today_count >= DAILY_WORK_LIMIT:
            msg = f"❌ 일일 작업량 초과! 내일 다시 시도해주세요. (오늘: {today_count}/{DAILY_WORK_LIMIT})"
            logger.error(msg)
            self.finished.emit(False, msg)
            return
        
        playwright: Optional[Playwright] = None
        browser: Optional[Browser] = None
        context: Optional[BrowserContext] = None
        login_success: bool = False
        try:
            logger.info(f"이웃 신청 시작: {len(self.url_list)}개 블로그")
            self.log.emit(f"🚀 이웃 신청 시작 ({len(self.url_list)}개)")
            
            playwright = sync_playwright().start()
            # WebDriver 탐지 우회 및 보안 강화
            browser = playwright.chromium.launch(
                headless=False,
                args=BROWSER_ARGS
            )
            
            # 저장된 쿠키 로드 시도
            cookies = load_cookies(self.naver_id)
            context_kwargs = {**IPHONE_CONTEXT, "extra_http_headers": DEFAULT_HEADERS}
            
            if cookies:
                # 쿠키가 있으면 로드
                context_kwargs["storage_state"] = cookies
                self.log.emit("🍪 저장된 세션으로 로그인 시도")
                logger.info("저장된 쿠키로 로그인 시도")
            
            context = browser.new_context(**context_kwargs)
            page = context.new_page()
            
            # 쿠키가 있으면 먼저 세션 유효성 확인
            if cookies:
                try:
                    self.log.emit("🔍 세션 유효성 확인 중...")
                    page.goto("https://m.naver.com", timeout=10000)
                    time.sleep(2)
                    
                    # 로그인 상태 확인 (로그인되어 있으면 특정 요소가 있음)
                    # 예: 프로필 아이콘, 로그아웃 버튼 등
                    if page.url.startswith("https://m.naver.com"):
                        self.log.emit("✅ 저장된 세션으로 로그인 성공")
                        logger.info("쿠키 세션 유효 - 로그인 과정 스킵")
                        login_success = True
                    else:
                        self.log.emit("⚠️ 세션 만료 - 재로그인 필요")
                        logger.info("쿠키 세션 만료")
                except Exception as e:
                    self.log.emit("⚠️ 세션 확인 실패 - 재로그인 필요")
                    logger.warning(f"세션 확인 실패: {e}")
            
            # 로그인이 필요한 경우에만 로그인 진행
            if not login_success:
                for attempt in range(REQUESTER_LOGIN_RETRY_COUNT):
                    try:
                        self.log.emit(f"🔐 로그인 중... (시도 {attempt + 1}/{REQUESTER_LOGIN_RETRY_COUNT})")
                        logger.info(f"네이버 로그인 시도 {attempt + 1}")
                        
                        page.goto("https://nid.naver.com/nidlogin.login")
                        time.sleep(random.uniform(REQUESTER_PAGE_LOAD_DELAY_MIN, REQUESTER_PAGE_LOAD_DELAY_MAX))
                        
                        # IP 차단 확인
                        if self._check_ip_blocked(page):
                            return
                        
                        # Captcha 확인
                        if self._check_captcha(page):
                            return
                        
                        # ID 입력 (마우스 움직임 후 클릭)
                        self._move_mouse_naturally(page, "#id")
                        page.click("#id")
                        self._type_with_human_speed(page, self.naver_id)
                        time.sleep(random.uniform(CLICK_DELAY_MIN, CLICK_DELAY_MAX))
                        
                        # PW 입력 (마우스 움직임 후 클릭)
                        self._move_mouse_naturally(page, "#pw")
                        page.click("#pw")
                        self._type_with_human_speed(page, self.naver_pw)
                        time.sleep(random.uniform(CLICK_DELAY_MIN, CLICK_DELAY_MAX))
                        
                        # 로그인 버튼 클릭
                        page.click(r"#log\.login")
                        
                        try:
                            page.wait_for_url("**/m.naver.com/**", timeout=REQUESTER_LOGIN_TIMEOUT)
                            logger.info("네이버 로그인 성공")
                            self.log.emit("✅ 로그인 성공")
                            
                            # 로그인 성공 후 쿠키 저장
                            storage_state = context.storage_state()
                            save_cookies(storage_state, self.naver_id)
                            self.log.emit("💾 세션 저장됨")
                            
                            login_success = True
                            break
                        except Exception:
                            if attempt < REQUESTER_LOGIN_RETRY_COUNT - 1:
                                retry_delay = random.uniform(5, 10)
                                self.log.emit(f"⚠️ 로그인 실패, {retry_delay:.0f}초 후 재시도...")
                                logger.warning(f"로그인 실패, 재시도 대기 중...")
                                time.sleep(retry_delay)
                            continue
                    except Exception as e:
                        logger.warning(f"로그인 시도 {attempt + 1} 오류: {str(e)}")
                        if attempt == REQUESTER_LOGIN_RETRY_COUNT - 1:
                            raise
                        continue
                
                if not login_success:
                    raise Exception("로그인 실패: 3회 시도 모두 실패")
            # 각 블로그에 이웃 신청
            success_count = 0
            for idx, url in enumerate(self.url_list, 1):
                if not self.running:
                    logger.info("작업 중단됨")
                    break
                
                # 일일 제한 재확인
                if get_daily_work_count() >= DAILY_WORK_LIMIT:
                    self.log.emit(f"⛔ 일일 작업량 도달! ({get_daily_work_count()}/{DAILY_WORK_LIMIT})")
                    break
                
                self.log.emit(f"\n📝 [{idx}/{len(self.url_list)}] {url}")
                logger.debug(f"이웃 신청: {url}")
                page.goto(url)
                time.sleep(random.uniform(REQUESTER_PAGE_LOAD_DELAY_MIN, REQUESTER_PAGE_LOAD_DELAY_MAX))
                
                # IP 차단 확인
                if self._check_ip_blocked(page):
                    break  # 차단되면 전체 작업 중단
                
                # 읽기 시간 시뮬레이션 (인간적 행동)
                reading_time = random.uniform(READING_TIME_MIN, READING_TIME_MAX)
                time.sleep(reading_time)
                
                try:
                    # 이웃 상태 확인 (CSS 클래스로 구분)
                    # level2: 서로이웃, level1: 일방이웃, _buddyadd_default: 이웃 아님
                    
                    # 서로이웃인지 확인
                    if page.query_selector(".btn_buddyadd.level2"):
                        self.log.emit("ℹ️ 이미 서로이웃입니다.")
                        continue
                    
                    # 일방이웃인지 확인
                    if page.query_selector(".btn_buddyadd.level1"):
                        self.log.emit("ℹ️ 이미 이웃입니다.")
                        continue
                    
                    # 이웃 추가 버튼 찾기 (이웃이 아닌 경우)
                    buddy_btn = page.query_selector(".btn_buddyadd._buddyadd_default")
                    if not buddy_btn:
                        self.log.emit("⏭️ 이웃 버튼 없음 (스킵)")
                        continue
                    
                    # 이웃 추가 버튼 클릭 (마우스 움직임)
                    self._move_mouse_naturally(page, ".btn_buddyadd._buddyadd_default")
                    buddy_btn.click()
                    time.sleep(random.uniform(CLICK_DELAY_MIN, CLICK_DELAY_MAX))
                    
                    # 서로이웃 라디오 버튼 선택
                    target_radio = page.query_selector("#bothBuddyRadio")
                    if target_radio:
                        if target_radio.get_attribute("disabled") is not None:
                            self.log.emit("🔒 서로이웃 닫힘 (스킵)")
                            page.keyboard.press("Escape")
                        else:
                            page.click("label[for='bothBuddyRadio']")
                            time.sleep(random.uniform(CLICK_DELAY_MIN, CLICK_DELAY_MAX))
                            
                            # 메시지 입력 (타이핑 시뮬레이션)
                            msg = random.choice(self.messages) if self.messages else "안녕하세요. 블로그 내용이 좋아 서로이웃 신청드립니다"
                            self.log.emit(f"💬 메시지 입력: {msg[:20]}...")
                            
                            # 메시지 입력 필드 찾기 (div.add_msg 안의 textarea.textarea_t1)
                            msg_input = page.query_selector("div.add_msg textarea.textarea_t1")
                            if msg_input:
                                # 입력 필드 클릭 및 포커스
                                msg_input.click()
                                time.sleep(random.uniform(CLICK_DELAY_MIN, CLICK_DELAY_MAX))
                                
                                # 기존 내용 지우기
                                page.keyboard.press("Control+A")
                                time.sleep(0.1)
                                
                                # 메시지 입력
                                self._type_with_human_speed(page, msg)
                                logger.debug(f"메시지 입력 완료: {msg}")
                            else:
                                self.log.emit("⚠️ 메시지 입력란을 찾을 수 없음")
                                logger.warning("메시지 입력 필드를 찾을 수 없음")
                            
                            time.sleep(random.uniform(CLICK_DELAY_MIN, CLICK_DELAY_MAX))
                            
                            # 확인 버튼 클릭
                            page.click(".btn_ok, button:has-text('확인')")
                            time.sleep(random.uniform(CLICK_DELAY_MIN, CLICK_DELAY_MAX))
                            
                            logger.info(f"이웃 신청 성공: {url}")
                            self.log.emit("✅ 신청 완료")
                            success_count += 1
                            increment_daily_work_count(1)
                    else:
                        page.keyboard.press("Escape")
                        
                except TimeoutError:
                    logger.warning(f"타임아웃: {url}")
                    self.log.emit(f"⏱️ 타임아웃: {url}")
                except Exception as e:
                    logger.warning(f"오류 발생: {type(e).__name__}")
                    self.log.emit(f"⚠️ 오류 발생 스킵")
                
                # 마지막 블로그가 아니면 딜레이 적용
                if idx < len(self.url_list):
                    # 불규칙한 딜레이 (±VARIANCE 변동)
                    variance = random.uniform(-DELAY_RANDOM_VARIANCE, DELAY_RANDOM_VARIANCE)
                    actual_delay = max(0.5, random.uniform(*self.delay_range) + variance)
                    
                    self.log.emit(f"⏳ 다음 신청까지 {actual_delay:.1f}초 대기 중... (설정: {self.delay_range[0]:.0f}~{self.delay_range[1]:.0f}초)")
                    logger.debug(f"딜레이: {actual_delay:.1f}초")
                    time.sleep(actual_delay)
            
            logger.info(f"이웃 신청 완료: {success_count}개 성공")
            today_count = get_daily_work_count()
            self.finished.emit(True, f"✅ 작업 완료 ({success_count}개 신청, 오늘: {today_count}/{DAILY_WORK_LIMIT})")
            
        except TimeoutError:
            msg = "로그인 타임아웃"
            logger.error(msg)
            self.finished.emit(False, f"❌ {msg}")
        except Exception as e:
            msg = f"{type(e).__name__}: {str(e)}"
            logger.error(f"이웃 신청 에러: {msg}")
            self.finished.emit(False, f"❌ {msg}")
        finally:
            # 리소스 정리
            try:
                if context:
                    context.close()
            except Exception:
                pass
            try:
                if browser:
                    browser.close()
            except Exception:
                pass
            try:
                if playwright:
                    playwright.stop()
            except Exception:
                pass

    def _move_mouse_naturally(self, page, target_selector: str) -> None:
        """요소로 자연스러운 마우스 움직임을 시뮬레이션합니다.
        
        Args:
            page: Playwright 페이지 객체
            target_selector: 대상 요소 선택자
        """
        try:
            target = page.query_selector(target_selector)
            if not target:
                return
            
            # 현재 마우스 위치 (대략 화면 중앙)
            start_x, start_y = 200, 400
            
            # 대상 요소의 중심 좌표
            box = target.bounding_box()
            if not box:
                return
            
            end_x = box['x'] + box['width'] / 2
            end_y = box['y'] + box['height'] / 2
            
            # 단계별 이동
            steps = random.randint(5, 10)
            duration = random.uniform(MOUSE_MOVE_DURATION_MIN, MOUSE_MOVE_DURATION_MAX)
            step_delay = duration / steps
            
            for i in range(steps):
                progress = i / steps
                current_x = start_x + (end_x - start_x) * progress
                current_y = start_y + (end_y - start_y) * progress
                page.mouse.move(current_x, current_y)
                time.sleep(step_delay)
            
            # 최종 위치로 이동
            page.mouse.move(end_x, end_y)
            logger.debug(f"마우스 움직임 시뮬레이션: {target_selector}")
        except Exception as e:
            logger.debug(f"마우스 움직임 실패: {e}")

    def _check_captcha(self, page) -> bool:
        """CAPTCHA 감지 및 사용자에게 알림.
        
        Args:
            page: Playwright 페이지 객체
        
        Returns:
            bool: CAPTCHA 감지 여부
        """
        captcha_selectors = [
            ".captcha_image",
            ".g-recaptcha",
            "iframe[src*='recaptcha']",
            ".bnc-content",  # 네이버 봇 차단
        ]
        
        for selector in captcha_selectors:
            if page.query_selector(selector):
                logger.warning("CAPTCHA 감지!")
                self.log.emit("🤖 CAPTCHA 감지! 수동으로 해결한 후 계속하세요...")
                return True
        
        return False

    def _check_ip_blocked(self, page) -> bool:
        """IP 차단 감지
        
        Args:
            page: Playwright 페이지 객체
        
        Returns:
            bool: IP 차단 감지 여부
        """
        try:
            content = page.content()
            
            for msg in BLOCKED_MESSAGES:
                if msg in content:
                    logger.warning(f"IP 차단 감지: {msg}")
                    self.log.emit(f"🚫 IP 차단 감지: {msg}")
                    self.log.emit("⚠️ 작업을 중단합니다. 잠시 후 다시 시도하거나 프록시를 사용하세요.")
                    return True
            
            return False
        except Exception as e:
            logger.debug(f"IP 차단 확인 실패: {e}")
            return False

    def _type_with_human_speed(self, page, text: str) -> None:
        """복사 붙여넣기 방식으로 텍스트를 입력합니다.
        
        Args:
            page: Playwright 페이지 객체
            text: 입력할 텍스트
        """
        # 클립보드에 텍스트 복사
        pyperclip.copy(text)
        
        # 딜레이 (사용자 동작 시뮬레이션)
        time.sleep(random.uniform(CLICK_DELAY_MIN, CLICK_DELAY_MAX))
        
        # Ctrl+V로 붙여넣기
        page.keyboard.press("Control+V")
        
        # 붙여넣기 후 딜레이
        time.sleep(random.uniform(CLICK_DELAY_MIN, CLICK_DELAY_MAX))

    def stop(self) -> None:
        """작업 중지"""
        self.running = False