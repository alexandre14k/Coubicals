import json
import math
import re
from dataclasses import dataclass
from datetime import date,timedelta
from PyQt6 import sip
from PyQt6.QtCore import QObject,QUrl,QUrlQuery
from PyQt6.QtNetwork import QNetworkAccessManager,QNetworkReply,QNetworkRequest
FORECAST_URL= "https://api.open-meteo.com/v1/forecast"
SEARCH_URL= "https://geocoding-api.open-meteo.com/v1/search"
AIR_URL= "https://air-quality-api.open-meteo.com/v1/air-quality"
MAX_RESPONSE=1024 * 1024
@dataclass(frozen=True)
class MeteoPlace:
    name:str
    latitude:float
    longitude:float
def meteo_clean(value):
    return re.sub(r"[\x00-\x1f\x7f]+", " ",str(value or "")).strip()[:240]
def meteo_place(name,latitude,longitude):
    name=meteo_clean(name)
    try:
        lat,lon=float(latitude),float(longitude)
    except (ValueError,TypeError,OverflowError):
        return None
    if not name or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return MeteoPlace(name,round(lat,4),round(lon,4))
def meteo_search_results(payload):
    results=[]
    seen=set()
    rows=payload.get("results",[]) if isinstance(payload,dict) else []
    if not isinstance(rows,list):
        return results
    for row in rows[:20]:
        if not isinstance(row,dict):
            continue
        parts=[]
        for key in ("name", "admin1", "country"):
            part=meteo_clean(row.get(key))
            if part and part not in parts:
                parts.append(part)
        place=meteo_place(", ".join(parts),row.get("latitude"),row.get("longitude"))
        if place and place not in seen:
            seen.add(place)
            results.append(place)
    return results
@dataclass(frozen=True)
class MeteoDay:
    day:date
    minimum:float | None=None
    maximum:float | None=None
    precipitation_probability:float | None=None
@dataclass(frozen=True)
class MeteoReading:
    temperature:float
    wind:float
    humidity:float
    cloud_cover:float | None=None
    raining:bool | None=None
    forecast:tuple[MeteoDay,...]=()
def meteo_number(value,minimum,maximum=None):
    if value is None or isinstance(value,bool):
        return None
    try:
        number=float(value)
    except (ValueError,TypeError,OverflowError):
        return None
    if not math.isfinite(number) or number < minimum:
        return None
    if maximum is not None and number > maximum:
        return None
    return number
RAIN_CODES=frozenset((51,53,55,56,57,61,63,65,66,67,80,81,82))
DRY_CODES=frozenset((0,1,2,3,45,48,71,73,75,77,85,86))
def meteo_raining(current):
    rain=meteo_number(current.get("rain"),0)
    showers=meteo_number(current.get("showers"),0)
    code=meteo_number(current.get("weather_code"),0,99)
    if (rain is not None and rain > 0) or (showers is not None and showers > 0):
        return True
    if code in RAIN_CODES:
        return True
    if rain is not None and showers is not None:
        return False
    if code in DRY_CODES:
        return False
    return None
def meteo_date(value):
    if not isinstance(value,str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None
def meteo_forecast(payload):
    daily=payload.get("daily")
    if not isinstance(daily,dict):
        daily={}
    current=payload.get("current")
    today=meteo_date(current.get("time")) if isinstance(current,dict) else None
    times=daily.get("time")
    times=times if isinstance(times,list) else []
    if today is None and times:
        today=meteo_date(times[0])
    if today is None or today > date.max - timedelta(days=3):
        return ()
    positions={}
    for index,value in enumerate(times[:4]):
        day=meteo_date(value)
        if day is not None:
            positions.setdefault(day,index)
    def number(key,index,minimum,maximum=None):
        values=daily.get(key)
        if index is None or not isinstance(values,list) or index >= len(values):
            return None
        return meteo_number(values[index],minimum,maximum)
    forecast=[]
    for offset in range(1,4):
        day=today + timedelta(days=offset)
        index=positions.get(day)
        low=number("temperature_2m_min",index,-100,100)
        high=number("temperature_2m_max",index,-100,100)
        if low is not None and high is not None and low > high:
            low=high=None
        probability=number("precipitation_probability_max",index,0,100)
        forecast.append(MeteoDay(day,low,high,probability))
    return tuple(forecast)
def meteo_weather(payload):
    current=payload.get("current") if isinstance(payload,dict) else None
    if not isinstance(current,dict):
        raise ValueError("Invalid response")
    temp=meteo_number(current.get("temperature_2m"),-100,100)
    wind=meteo_number(current.get("wind_speed_10m"),0)
    humidity=meteo_number(current.get("relative_humidity_2m"),0,100)
    if None in (temp,wind,humidity):
        raise ValueError("Invalid response")
    return MeteoReading(temp,wind,humidity,
                        meteo_number(current.get("cloud_cover"),0,100),
                        meteo_raining(current),meteo_forecast(payload))
def meteo_air_quality(payload):
    current=payload.get("current") if isinstance(payload,dict) else None
    if not isinstance(current,dict):
        return None
    value=meteo_number(current.get("european_aqi"),0)
    return round(value) if value is not None else None
def meteo_air_category(index):
    for limit,label in ((20,"Good"),(40,"Fair"),(60,"Moderate"),
                        (80,"Poor"),(100,"Very poor")):
        if index <= limit:
            return label
    return "Extremely poor"
class MeteoHttp(QObject):
    """One asynchronous, cancellable JSON request at a time."""
    def __init__(self,parent):
        super().__init__(parent)
        self.manager=QNetworkAccessManager(self)
        self.reply=None
    def cancel(self):
        reply,self.reply=self.reply,None
        if reply is not None and not sip.isdeleted(reply):
            reply.abort()
            reply.deleteLater()
    def search(self,name,language,callback):
        self.get(SEARCH_URL,{
            "name":name, "count":10, "language":language, "format": "json",
        },callback)
    def forecast(self,place,callback):
        self.get(FORECAST_URL,{
            "latitude":place.latitude, "longitude":place.longitude,
            "current": "temperature_2m,wind_speed_10m,relative_humidity_2m,cloud_cover,rain,showers,weather_code",
            "daily": "temperature_2m_min,temperature_2m_max,precipitation_probability_max",
            "forecast_days":4,
            "temperature_unit": "celsius", "wind_speed_unit": "kmh",
            "timezone": "auto",
        },callback)
    def air_quality(self,place,callback):
        self.get(AIR_URL,{
            "latitude":place.latitude, "longitude":place.longitude,
            "current": "european_aqi", "timezone": "auto",
        },callback)
    def get(self,endpoint,params,callback):
        self.cancel()
        url=QUrl(endpoint)
        query=QUrlQuery()
        for key,value in params.items():
            query.addQueryItem(key,str(value))
        url.setQuery(query)
        request=QNetworkRequest(url)
        request.setRawHeader(b"User-Agent", b"Coubicals weather")
        request.setRawHeader(b"Accept", b"application/json")
        request.setTransferTimeout(15000)
        reply=self.manager.get(request)
        self.reply=reply
        reply.downloadProgress.connect(
            lambda received,total:reply.abort()
            if received > MAX_RESPONSE or total > MAX_RESPONSE else None
        )
        reply.finished.connect(lambda:self.finish(reply,callback))
    def finish(self,reply,callback):
        if self.reply is not reply:
            return
        self.reply=None
        payload=None
        try:
            if reply.error() == QNetworkReply.NetworkError.NoError:
                raw=bytes(reply.readAll())
                if len(raw) <= MAX_RESPONSE:
                    value=json.loads(raw)
                    if isinstance(value,dict) and not value.get("error"):
                        payload=value
        except (ValueError,UnicodeError,TypeError):
            pass
        finally:
            reply.deleteLater()
        callback(payload)
