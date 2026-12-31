import json
from urllib.parse import urlsplit
from session import session_get,session_set
HOME= "about:blank"
def browser_address(value):
    value=str(value).strip()
    if value == HOME:
        return value
    if not value or any(char.isspace() or ord(char) < 32 for char in value):
        raise ValueError("Invalid web address")
    if "://" not in value:
        head=value.split("/",1)[0].split("?",1)[0].split("#",1)[0]
        if ":" in head and not head.rsplit(":",1)[1].isdigit() and not head.startswith("["):
            raise ValueError("Invalid web address")
        value= "https://" + value
    try:
        parts=urlsplit(value)
        if parts.scheme.lower() not in ("http", "https") or not parts.hostname or parts.username is not None or parts.password is not None:
            raise ValueError
        _=parts.port
    except ValueError:
        raise ValueError("Invalid web address") from None
    return value
def browser_favourites():
    try:
        entries=json.loads(session_get("browser_favourites") or "[]")
    except (TypeError,ValueError):
        return []
    if not isinstance(entries,list):
        return []
    result=[]
    for item in entries:
        if not isinstance(item,dict) or not isinstance(item.get("title"),str) or not isinstance(item.get("url"),str):
            continue
        try:
            url=browser_address(item["url"])
        except ValueError:
            continue
        if url != HOME and not any(entry["url"] == url for entry in result):
            result.append({"title":item["title"], "url":url})
    return result
def browser_save_favourites(entries):
    session_set("browser_favourites",json.dumps(entries,ensure_ascii=False))
def browser_home():
    try:
        return browser_address(session_get("browser_home") or HOME)
    except ValueError:
        return HOME
