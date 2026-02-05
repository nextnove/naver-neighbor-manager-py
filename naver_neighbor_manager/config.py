"""설정 파일 관리"""
import json
import os
import logging
from datetime import datetime
import keyring
from keyring.errors import PasswordDeleteError, KeyringError
from .constants import (
    CONFIG_FILE,
    DAILY_WORK_LIMIT,
    DAILY_LIMIT_WARNING,
    COOKIES_DIR,
)

logger = logging.getLogger(__name__)

# OS 자격증명 관리자에 저장할 서비스명
SERVICE_NAME = "naver-neighbor-manager"


def load_config() -> dict:
    """설정 파일을 로드합니다.
    
    Returns:
        dict: 설정 딕셔너리. 파일이 없거나 손상되었으면 기본값 반환
    """
    default_config = {
        "saved_accounts": [],  # 저장된 계정 ID 목록
        "last_used_account": None,  # 마지막 사용 계정
        "daily_work": {},
        "messages": [
            "안녕하세요!\n블로그 글 잘 보고 공감되어 서로이웃 신청드립니다.\n소통하며 지내고 싶어요. 감사합니다",
            "안녕하세요!\n서로 방문하며 꾸준히 소통하고 싶어\n서로이웃 신청드립니다.\n잘 부탁드립니다!",
            "안녕하세요.\n블로그 내용이 좋아 서로이웃 신청드립니다.\n서로 소통하며 좋은 이웃으로 지내면 좋겠습니다.\n감사합니다.",
            "안녕하세요!\n블로그에 자주 방문하고 싶은 글들이 많아\n서로이웃 신청드립니다.\n앞으로 잘 부탁드립니다!",
            "안녕하세요.\n블로그 내용이 좋아 서로이웃 신청드립니다 🙂"
        ],
    }
    
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError:
            logger.warning(f"설정 파일 형식 오류: {CONFIG_FILE}")
        except IOError as e:
            logger.warning(f"설정 파일 읽기 오류: {e}")
    else:
        # 첫 실행 시 기본 설정 파일 생성
        logger.info("설정 파일이 없습니다. 기본 설정으로 생성합니다.")
        try:
            save_config(default_config)
            logger.info(f"기본 설정 파일 생성 완료: {CONFIG_FILE}")
        except Exception as e:
            logger.warning(f"설정 파일 생성 실패: {e}")
    
    return default_config



def save_config(config_data: dict) -> None:
    """설정 파일을 저장합니다.
    
    Args:
        config_data: 저장할 설정 딕셔너리
    
    Raises:
        IOError: 파일 쓰기 실패 시
    """
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config_data, f, indent=4, ensure_ascii=False)
    except IOError as e:
        logger.error(f"설정 파일 저장 실패: {e}")
        raise


def validate_credentials(user_id: str, password: str) -> tuple[bool, str]:
    """네이버 ID와 비밀번호 검증.
    
    Args:
        user_id: 네이버 ID
        password: 네이버 비밀번호
    
    Returns:
        (유효 여부, 에러 메시지) 튜플
    """
    if not user_id or not user_id.strip():
        return False, "네이버 ID를 입력해주세요."
    if not password or not password.strip():
        return False, "비밀번호를 입력해주세요."
    return True, ""


def save_credentials(user_id: str, password: str) -> bool:
    """OS 자격증명 관리자에 계정 정보를 저장합니다.
    
    Args:
        user_id: 네이버 ID
        password: 네이버 비밀번호
    
    Returns:
        bool: 성공 여부
    """
    try:
        # OS 자격증명 관리자에 저장
        keyring.set_password(SERVICE_NAME, user_id, password)
        logger.info(f"자격증명 저장 완료: {user_id}")
        
        # config.json에 계정 목록 추가
        config = load_config()
        if 'saved_accounts' not in config:
            config['saved_accounts'] = []
        
        if user_id not in config['saved_accounts']:
            config['saved_accounts'].append(user_id)
        
        config['last_used_account'] = user_id
        save_config(config)
        
        return True
    except KeyringError as e:
        logger.error(f"자격증명 저장 실패: {e}")
        return False


def load_credentials(user_id: str) -> str | None:
    """OS 자격증명 관리자에서 비밀번호를 로드합니다.
    
    Args:
        user_id: 네이버 ID
    
    Returns:
        str | None: 비밀번호 (없으면 None)
    """
    try:
        password = keyring.get_password(SERVICE_NAME, user_id)
        if password:
            logger.info(f"자격증명 로드 완료: {user_id}")
        else:
            logger.info(f"저장된 자격증명 없음: {user_id}")
        return password
    except KeyringError as e:
        logger.error(f"자격증명 로드 실패: {e}")
        return None


def delete_credentials(user_id: str) -> bool:
    """저장된 계정 정보를 삭제합니다.
    
    Args:
        user_id: 네이버 ID
    
    Returns:
        bool: 성공 여부
    """
    try:
        # OS 자격증명 관리자에서 삭제
        keyring.delete_password(SERVICE_NAME, user_id)
        logger.info(f"자격증명 삭제 완료: {user_id}")
    except PasswordDeleteError:
        # 이미 없는 경우 (무시)
        logger.info(f"자격증명 이미 없음: {user_id}")
    except KeyringError as e:
        logger.error(f"자격증명 삭제 실패: {e}")
        return False
    
    try:
        # config.json에서 제거
        config = load_config()
        if 'saved_accounts' in config and user_id in config['saved_accounts']:
            config['saved_accounts'].remove(user_id)
        
        # 마지막 사용 계정이었다면 초기화
        if config.get('last_used_account') == user_id:
            config['last_used_account'] = None
        
        save_config(config)
        logger.info(f"계정 목록에서 제거 완료: {user_id}")
        return True
    except Exception as e:
        logger.error(f"계정 목록 업데이트 실패: {e}")
        return False


def get_saved_accounts() -> list[str]:
    """저장된 계정 목록을 반환합니다.
    
    Returns:
        list[str]: 계정 ID 리스트
    """
    config = load_config()
    return config.get('saved_accounts', [])


def get_last_used_account() -> str | None:
    """마지막으로 사용한 계정 ID를 반환합니다.
    
    Returns:
        str | None: 계정 ID (없으면 None)
    """
    config = load_config()
    return config.get('last_used_account')


def validate_delay_range(min_delay: float, max_delay: float) -> tuple[bool, str]:
    """딜레이 범위 검증.
    
    Args:
        min_delay: 최소 딜레이
        max_delay: 최대 딜레이
    
    Returns:
        (유효 여부, 에러 메시지) 튜플
    """
    try:
        min_val = float(min_delay)
        max_val = float(max_delay)
        if min_val < 0 or max_val < 0:
            return False, "딜레이는 0 이상이어야 합니다."
        if min_val > max_val:
            return False, "최소 딜레이가 최대 딜레이보다 클 수 없습니다."
        return True, ""
    except (ValueError, TypeError):
        return False, "딜레이는 숫자여야 합니다."


def increment_daily_work_count(count: int = 1) -> tuple[int, bool]:
    """일일 작업량을 증가시킵니다.
    
    Args:
        count: 증가량 (기본값: 1)
    
    Returns:
        (현재 일일 작업량, 제한 초과 여부) 튜플
    """
    config = load_config()
    if "daily_work" not in config:
        config["daily_work"] = {}
    
    today = datetime.now().strftime("%Y-%m-%d")
    current_count = config["daily_work"].get(today, 0)
    new_count = current_count + count
    
    # 당일 기록 업데이트
    config["daily_work"][today] = new_count
    
    # 7일 이상 된 기록 삭제
    dates_to_remove = []
    for date_key in config["daily_work"].keys():
        try:
            date_obj = datetime.strptime(date_key, "%Y-%m-%d")
            if (datetime.now() - date_obj).days > 7:
                dates_to_remove.append(date_key)
        except ValueError:
            continue
    
    for date_key in dates_to_remove:
        del config["daily_work"][date_key]
    
    save_config(config)
    
    is_exceeded = new_count > DAILY_WORK_LIMIT
    return new_count, is_exceeded


def get_daily_work_count() -> int:
    """오늘의 작업량을 조회합니다.
    
    Returns:
        int: 오늘의 이웃 신청 개수
    """
    config = load_config()
    today = datetime.now().strftime("%Y-%m-%d")
    return config.get("daily_work", {}).get(today, 0)


def check_daily_limit_warning() -> bool:
    """일일 작업량 경고 기준을 초과했는지 확인합니다.
    
    Returns:
        bool: 경고 기준 초과 여부
    """
    return get_daily_work_count() >= DAILY_LIMIT_WARNING


def save_cookies(storage_state: dict, user_id: str) -> None:
    """세션 쿠키를 저장합니다.
    
    Args:
        storage_state: Playwright context.storage_state() 결과
        user_id: 네이버 ID
    """
    try:
        # 쿠키 디렉토리 생성
        if not os.path.exists(COOKIES_DIR):
            os.makedirs(COOKIES_DIR)
        
        cookie_path = os.path.join(COOKIES_DIR, f"{user_id}.json")
        with open(cookie_path, "w", encoding="utf-8") as f:
            json.dump(storage_state, f, indent=4, ensure_ascii=False)
        logger.info(f"쿠키 저장 완료: {user_id}")
    except IOError as e:
        logger.error(f"쿠키 저장 실패: {e}")


def load_cookies(user_id: str) -> dict | None:
    """저장된 세션 쿠키를 로드합니다.
    
    Args:
        user_id: 네이버 ID
    
    Returns:
        쿠키 딕셔너리 또는 None (없을 경우)
    """
    try:
        cookie_path = os.path.join(COOKIES_DIR, f"{user_id}.json")
        if os.path.exists(cookie_path):
            with open(cookie_path, "r", encoding="utf-8") as f:
                cookies = json.load(f)
            logger.info(f"쿠키 로드 완료: {user_id}")
            return cookies
        else:
            logger.info(f"저장된 쿠키 없음: {user_id}")
            return None
    except (IOError, json.JSONDecodeError) as e:
        logger.warning(f"쿠키 로드 실패: {e}")
        return None


def delete_cookies(user_id: str) -> None:
    """저장된 쿠키를 삭제합니다.
    
    Args:
        user_id: 네이버 ID
    """
    try:
        cookie_path = os.path.join(COOKIES_DIR, f"{user_id}.json")
        if os.path.exists(cookie_path):
            os.remove(cookie_path)
            logger.info(f"쿠키 삭제 완료: {user_id}")
    except IOError as e:
        logger.error(f"쿠키 삭제 실패: {e}")


def load_messages() -> list[str]:
    """저장된 신청 메시지 목록을 로드합니다.
    
    Returns:
        list: 신청 메시지 목록
    """
    config = load_config()
    messages = config.get("messages", [])
    if not isinstance(messages, list):
        messages = []
    return messages


def add_message(message: str) -> bool:
    """신청 메시지를 추가합니다.
    
    Args:
        message: 추가할 메시지
    
    Returns:
        bool: 성공 여부
    """
    if not message or not message.strip():
        logger.warning("빈 메시지는 추가할 수 없습니다.")
        return False
    
    config = load_config()
    if "messages" not in config:
        config["messages"] = []
    
    # 중복 체크
    if message in config["messages"]:
        logger.warning("이미 존재하는 메시지입니다.")
        return False
    
    config["messages"].append(message)
    save_config(config)
    logger.info(f"메시지 추가: {message}")
    return True


def delete_message(message: str) -> bool:
    """신청 메시지를 삭제합니다.
    
    Args:
        message: 삭제할 메시지
    
    Returns:
        bool: 성공 여부
    """
    config = load_config()
    if "messages" not in config:
        config["messages"] = []
    
    if message in config["messages"]:
        config["messages"].remove(message)
        save_config(config)
        logger.info(f"메시지 삭제: {message}")
        return True
    
    logger.warning(f"삭제할 메시지를 찾을 수 없습니다: {message}")
    return False


def delete_messages(messages: list[str]) -> bool:
    """여러 신청 메시지를 한 번에 삭제합니다.
    
    Args:
        messages: 삭제할 메시지 목록
    
    Returns:
        bool: 성공 여부
    """
    config = load_config()
    if "messages" not in config:
        config["messages"] = []
    
    success_count = 0
    for message in messages:
        if message in config["messages"]:
            config["messages"].remove(message)
            success_count += 1
    
    if success_count > 0:
        save_config(config)
        logger.info(f"{success_count}개의 메시지 삭제 완료")
        return True
    
    logger.warning("삭제할 메시지가 없습니다.")
    return False