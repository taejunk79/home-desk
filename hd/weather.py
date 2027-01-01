"""Open-Meteo 날씨(키 없음). 실패하면 마지막으로 받은 값을 쓴다."""
import json, threading, time
from urllib.parse import urlencode
from . import net

_cache, _lock = {}, threading.Lock()


def _json(url):
    return json.loads(net.get(url)[0])


def forecast(lat, lon):
    key = (round(float(lat), 3), round(float(lon), 3))
    with _lock:
        hit = _cache.get(key)
    if hit and time.time() - hit["at"] < 900:
        return hit
    q = {"latitude": key[0], "longitude": key[1], "timezone": "auto", "forecast_days": 7, "wind_speed_unit": "ms",
         "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code,is_day",
         "hourly": "temperature_2m,precipitation_probability,weather_code",
         "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,uv_index_max"}
    try:
        d = _json("https://api.open-meteo.com/v1/forecast?" + urlencode(q))
        out = {"at": time.time(), "stale": False, "current": d["current"], "hourly": d["hourly"], "daily": d["daily"]}
    except Exception:
        if hit:
            return dict(hit, stale=True)
        raise
    with _lock:
        _cache[key] = out
    return out


def geocode(q):
    d = _json("https://geocoding-api.open-meteo.com/v1/search?" + urlencode({"name": q, "count": 8, "language": "ko"}))
    return [{"name": r["name"], "area": " ".join(x for x in (r.get("country"), r.get("admin1")) if x),
             "lat": r["latitude"], "lon": r["longitude"]} for r in d.get("results", [])]
