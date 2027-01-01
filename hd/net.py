"""바깥 주소를 읽는 공통 함수."""
import urllib.request
from urllib.parse import urlsplit

UA = "HomeDesk/1.0 (personal dashboard)"


def get(url, timeout=12, limit=8_000_000):
    if urlsplit(url).scheme not in ("http", "https"):
        raise ValueError("http 또는 https 주소만 쓸 수 있습니다")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if urlsplit(r.geturl()).scheme not in ("http", "https"):
            raise ValueError("허용하지 않는 주소로 이동했습니다")
        body = r.read(limit + 1)
        if len(body) > limit:
            raise ValueError("내려받을 내용이 너무 큽니다")
        return body, r.geturl(), r.headers
