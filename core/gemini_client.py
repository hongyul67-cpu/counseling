"""
Gemini API 클라이언트 (API 호출 전담)

프롬프트 조립 등 순수 로직은 core/logic.py 에 있습니다.
이 파일은 키 읽기와 실제 API 호출만 담당합니다.
"""

import re

import streamlit as st
from google import genai
from google.genai import errors, types

from constants import GEMINI_MODELS
from core import logic


def _get_api_key() -> str | None:
    try:
        return st.secrets["GEMINI_API_KEY"]
    except (KeyError, FileNotFoundError):
        return None


def _thinking_level(model: str) -> str | None:
    """Gemini 3 이후: temperature 대신 생각 정도(thinking_level)로 속도를 정함. HTML판 thinkingLevelFor 와 같은 규칙.
    3.6 Flash·Flash-Lite 는 "minimal"(가장 빠름), 3.8 Flash·Gemini 4·latest 는 "low" 가 가장 낮은 값."""
    if re.search(r"gemini-(3\.8|4)|latest", model, re.I):
        return "low"
    if re.search(r"gemini-3", model, re.I):
        return "minimal"
    return None


def is_configured() -> bool:
    return bool(_get_api_key())


def generate_log(student_alias, counsel_date, topics, memo,
                 sections=None, previous_log=None):
    """
    일지 초안을 생성해 문자열로 반환.
    실패 시 (None, 오류메시지) 형태로 반환.
    """
    api_key = _get_api_key()
    if not api_key:
        return None, "API 키가 설정되지 않았습니다. 관리자에게 문의하세요."

    # 옛 google-generativeai 패키지는 구글이 지원을 끝내 google-genai 로 바꿈(2026-11-30)
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=60_000),  # 60초(밀리초 단위)
    )
    prompt = logic.build_prompt(
        student_alias, counsel_date, topics, memo,
        sections=sections, previous_log=previous_log,
    )
    last_err = None
    for name in GEMINI_MODELS:
        try:
            lvl = _thinking_level(name)
            config = (types.GenerateContentConfig(thinking_config=types.ThinkingConfig(thinking_level=lvl))
                      if lvl else None)
            response = client.models.generate_content(model=name, contents=prompt, config=config)
            if not response.text:
                raise RuntimeError(f"{name}: 빈 응답")
            return response.text, None
        except errors.APIError as e:
            last_err = e
            # 모델 쪽 문제(없음 404·한도 429·서버 5xx)일 때만 다음 모델로. 키 오류(400·403)는 바로 멈춤
            if e.code not in (404, 429, 500, 502, 503, 504):
                break
        except Exception as e:  # 시간초과·연결 끊김·빈 응답 → 다음 모델로
            last_err = e
    return None, f"일지 생성 중 오류가 발생했습니다: {last_err}"
