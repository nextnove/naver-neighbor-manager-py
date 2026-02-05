"""블로그 타겟 수집 Worker"""
import logging
import time
import random
from typing import Optional
from PySide6.QtCore import QThread, Signal as pyqtSignal
from playwright.sync_api import sync_playwright, BrowserContext, Browser, Playwright
from ..constants import (
    IPHONE_CONTEXT,
    COLLECTOR_SCROLL_COUNT,
    COLLECTOR_INITIAL_DELAY,
    COLLECTOR_SCROLL_WHEEL,
    COLLECTOR_SCROLL_DELAY,
    SCROLL_DELAY_MIN,
    SCROLL_DELAY_MAX,
    SCROLL_SIZE_MIN,
    SCROLL_SIZE_MAX,
    BROWSER_ARGS,
    DEFAULT_HEADERS,
    READING_TIME_MIN,
    READING_TIME_MAX,
)

logger = logging.getLogger(__name__)


class CollectorWorker(QThread):
    """네이버 블로그 검색 결과를 수집하는 워커
    
    검색 키워드로 네이버 블로그를 검색하고 블로그 URL을 수집합니다.
    """
    log = pyqtSignal(str)  # 로그 메시지 신호
    collected = pyqtSignal(str, int, list)  # 검색어, 수집 개수, 블로그 리스트
    finished = pyqtSignal()  # 작업 완료 신호

    def __init__(self, keyword: str, target_count: int) -> None:
        """
        Args:
            keyword: 검색할 키워드
            target_count: 수집할 목표 블로그 개수
        """
        super().__init__()
        self.keyword: str = keyword
        self.target_count: int = target_count

    def run(self) -> None:
        """스레드 실행 - 블로그 검색 및 수집"""
        playwright: Optional[Playwright] = None
        browser: Optional[Browser] = None
        context: Optional[BrowserContext] = None
        try:
            logger.info(f"블로그 검색 시작: {self.keyword}")
            self.log.emit(f"🔍 '{self.keyword}' 검색 중...")
            
            playwright = sync_playwright().start()
            browser = playwright.chromium.launch(headless=True, args=BROWSER_ARGS)
            context = browser.new_context(**IPHONE_CONTEXT, extra_http_headers=DEFAULT_HEADERS)
            page = context.new_page()
            
            # 네이버 블로그 검색
            page.goto(f"https://m.search.naver.com/search.naver?ssc=tab.m_blog.all&query={self.keyword}")
            page.wait_for_load_state("networkidle")
            time.sleep(COLLECTOR_INITIAL_DELAY)
            
            # 읽기 시간 시뮬레이션 (인간적 행동)
            reading_time = random.uniform(READING_TIME_MIN, READING_TIME_MAX)
            time.sleep(reading_time)

            data_list = []
            seen_ids = set()
            
            # 스크롤하며 데이터 수집
            for scroll_idx in range(COLLECTOR_SCROLL_COUNT):
                anchors = page.query_selector_all(".api_subject_bx a")
                for a in anchors:
                    url = a.get_attribute("href")
                    title = a.inner_text().strip()
                    
                    if url and "blog.naver.com" in url:
                        # 모바일 URL로 변환
                        if "m.blog.naver.com" not in url:
                            url = url.replace("blog.naver.com", "m.blog.naver.com")
                        
                        try:
                            clean_path = url.split('naver.com/')[1].split('?')[0]
                            parts = [p for p in clean_path.split('/') if p.strip()]
                            
                            if len(parts) >= 2:
                                bid = parts[0]
                                if bid not in seen_ids and title:
                                    seen_ids.add(bid)
                                    data_list.append((title, url))
                                    logger.debug(f"블로그 수집: {title}")
                        except (IndexError, ValueError):
                            # URL 파싱 실패 - 다음 항목으로
                            continue
                    
                    if len(data_list) >= self.target_count:
                        break
                
                if len(data_list) >= self.target_count:
                    break
                
                # 불규칙한 스크롤 패턴
                scroll_size = random.randint(SCROLL_SIZE_MIN, SCROLL_SIZE_MAX)
                scroll_delay = random.uniform(SCROLL_DELAY_MIN, SCROLL_DELAY_MAX)
                self.log.emit(f"📜 스크롤 중... ({scroll_idx + 1}/{COLLECTOR_SCROLL_COUNT})")
                page.mouse.wheel(0, scroll_size)
                time.sleep(scroll_delay)

            # 결과 기반 로그
            if len(data_list) == 0:
                msg = f"결과 없음: '{self.keyword}' 검색어로 블로그를 찾을 수 없습니다."
                logger.warning(msg)
                self.log.emit(f"🔍 {msg}")
            else:
                msg = f"수집 완료: {self.keyword} ({len(data_list)}개)"
                logger.info(msg)
                self.log.emit(f"✅ {msg}")
            
            self.collected.emit(self.keyword, len(data_list), data_list)
            
        except TimeoutError:
            msg = "수집 타임아웃: 페이지 로딩 실패"
            logger.error(msg)
            self.log.emit(f"⏱️ {msg}")
        except Exception as e:
            msg = f"수집 에러: {type(e).__name__}: {str(e)}"
            logger.error(msg)
            self.log.emit(f"❌ {msg}")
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
            self.finished.emit()