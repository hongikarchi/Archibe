"""Static feature-flag registry for the admin dashboard (read-only, values only).

Each entry exposes ONLY: key, Korean label, Korean one-line description, current value
(bool or short enum string). Values are read from ``settings`` at request time. Never
add an entry whose value could be a key/token/secret.
"""
from django.conf import settings


def _attr_bool(name):
    return lambda: bool(getattr(settings, name, False))


def _attr_str(name):
    return lambda: str(getattr(settings, name, ''))


# (key, label_ko, description_ko, getter)
_REGISTRY = [
    ('MESSAGING_ENABLED', '메시지',
     '켜면 메시지 기능이 열리고, 끄면 관련 API가 모두 404를 돌려줍니다. 새 대화를 열려면 사람 팔로우도 켜져 있어야 합니다.',
     _attr_bool('MESSAGING_ENABLED')),
    ('FOLLOW_ENABLED', '사람 팔로우',
     '켜면 다른 사람을 팔로우할 수 있고, 끄면 팔로우 API가 모두 404를 돌려줍니다.',
     _attr_bool('FOLLOW_ENABLED')),
    ('VISIT_COUNTS_ENABLED', '방문 수 세기',
     '켜면 어느 SNS에서 왔는지를 날짜별 합계로만 셉니다. 바뀐 개인정보 처리방침이 사이트에 올라간 뒤에만 켭니다.',
     _attr_bool('VISIT_COUNTS_ENABLED')),
    ('PERF_TIMING_ENABLED', '성능 타이밍 로그',
     '켜면 요청 단계별 소요 시간을 서버 로그에 남깁니다. 약간의 오버헤드가 있어 측정할 때만 켭니다.',
     _attr_bool('PERF_TIMING_ENABLED')),
    ('PREWARM_ENABLED', '서버 예열',
     '서버가 시작될 때 자주 쓰는 연결과 캐시를 미리 준비해 첫 요청을 빠르게 합니다.',
     _attr_bool('PREWARM_ENABLED')),
    ('DB_POOL_ENABLED', 'DB 커넥션 풀',
     '데이터베이스 연결을 재사용해 응답을 빠르게 합니다. 문제가 생기면 끄고 이전 방식으로 되돌립니다.',
     _attr_bool('DB_POOL_ENABLED')),
    ('LLM_PROVIDER', '텍스트 AI 제공자',
     '보드 이름·취향 리포트 생성에 쓰는 AI 회사입니다 (gemini 또는 openai).',
     _attr_str('LLM_PROVIDER')),
]


def get_flags():
    return [
        {'key': key, 'label_ko': label, 'description_ko': desc, 'value': getter()}
        for key, label, desc, getter in _REGISTRY
    ]
