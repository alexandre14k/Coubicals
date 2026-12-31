import json
import os
import shutil
from pathlib import Path
from urllib.parse import urlsplit
from session import session_get,session_set
DEFAULTS={
    "password":True,
    "address":True,
    "payment":True,
    "personal":True,
    "strict":False,
    "clear_on_close":True,
}
CACHE_LIMIT=300
ORIGIN_LIMIT=250
def privacy_settings():
    try:
        stored=json.loads(session_get("browser_privacy") or "{}")
    except (ValueError,TypeError):
        stored={}
    if not isinstance(stored,dict):
        stored={}
    return {key:stored.get(key,default) if type(stored.get(key)) is bool else default
            for key,default in DEFAULTS.items()}
def privacy_save(settings):
    values={key:settings.get(key,default) if type(settings.get(key)) is bool else default
              for key,default in DEFAULTS.items()}
    session_set("browser_privacy",json.dumps(values))
    return values
def privacy_origin(url):
    try:
        parts=urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            return None
        name = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
        port = f":{parts.port}" if parts.port is not None else ""
        return f"{parts.scheme}://{name}{port}"
    except ValueError:
        return None
def privacy_link(path):
    return path.is_symlink() or bool(getattr(path, "is_junction",lambda:False)())
def privacy_legacy_root(root):
    root=Path(root)
    out=root / "out"
    directory=out / "browser"
    if privacy_link(out) or privacy_link(directory):
        raise OSError("Browser data directory is redirected; cleanup refused")
    return directory
def privacy_legacy_inventory(root):
    directory=privacy_legacy_root(root)
    result=[]
    total=0
    size=0
    for name in ("cache", "profile"):
        base=directory / name
        if privacy_link(base):
            raise OSError("Browser data directory is redirected; cleanup refused")
        if not base.exists():
            continue
        if not base.is_dir():
            raise OSError("Browser data directory is invalid; cleanup refused")
        for folder,dirs,files in os.walk(base,followlinks=False):
            folder=Path(folder)
            dirs[:]=[item for item in dirs if not privacy_link(folder / item)]
            for item in files:
                file=folder / item
                if privacy_link(file):
                    continue
                try:
                    stat=file.stat()
                except OSError:
                    continue
                total += 1
                size += stat.st_size
                if len(result) < CACHE_LIMIT:
                    result.append((file.relative_to(directory).as_posix(),stat.st_size))
    return {"files":sorted(result), "count":total, "bytes":size}
def privacy_purge_legacy(root):
    directory=privacy_legacy_root(root)
    inventory=privacy_legacy_inventory(root)
    for name in ("cache", "profile"):
        path=directory / name
        if privacy_link(path):
            raise OSError("Browser data directory is redirected; cleanup refused")
        if path.exists():
            shutil.rmtree(path)
        if path.exists() or privacy_link(path):
            raise OSError("Old browser data could not be removed")
    return inventory
def privacy_script(settings):
    policy=json.dumps({key:bool(settings.get(key,DEFAULTS[key])) for key in DEFAULTS
                         if key != "clear_on_close"})
    return r"""
(() => {
    const policy = """ + policy + r""";
    const original = new WeakMap();
    const selector = "input,select,textarea";
    const tokens = {
        password: /^(current-password|new-password|password)$/,
        address: /^(street-address|address-line[123]|address-level[1-4]|postal-code|country|country-name)$/,
        payment: /^(cc-name|cc-given-name|cc-additional-name|cc-family-name|cc-number|cc-exp|cc-exp-month|cc-exp-year|cc-csc|cc-type|transaction-currency|transaction-amount)$/,
        personal: /^(name|honorific-prefix|given-name|additional-name|family-name|honorific-suffix|nickname|username|email|tel(?:-.*)?|bday(?:-.*)?|sex|organization|organization-title|photo|url|one-time-code)$/
    };
    function categories(field) {
        const previous = original.get(field);
        const autocomplete = (previous !== undefined ? previous :
            (field.getAttribute("autocomplete") || "")).toLowerCase();
        const words = autocomplete.split(/\s+/);
        const name = ((field.getAttribute("name") || "") + " " +
                      (field.getAttribute("id") || "")).toLowerCase()
                      .replace(/[^a-z0-9]+/g, " ");
        const type = (field.getAttribute("type") || "").toLowerCase();
        const match = group => words.some(word => tokens[group].test(word));
        return {
            password: type === "password" || match("password") || /\b(pass(word|wd)?|pwd)\b/.test(name),
            address: match("address") || /\b(address|street|postal|postcode|zipcode|zip|city|country)\b/.test(name),
            payment: match("payment") || /\b(card(number|holder|expiry|expirydate)?|creditcard|cvv|cvc|csc|ccnum|cc number|cc exp)\b/.test(name),
            personal: match("personal") || type === "email" || type === "tel" ||
                /\b(email|phone|telephone|mobile|firstname|lastname|fullname|first name|last name|birthdate|birthday|dob|username|ssn)\b/.test(name)
        };
    }
    function protect(field) {
        if (!field || !field.matches || !field.matches(selector)) return;
        const groups = categories(field);
        if (!Object.keys(groups).some(group => policy[group] && groups[group])) return;
        if (!original.has(field)) original.set(field, field.getAttribute("autocomplete") || "");
        if (field.getAttribute("autocomplete") !== "off")
            field.setAttribute("autocomplete", "off");
        if (policy.strict && !field.disabled) field.disabled = true;
    }
    function scan(node) {
        if (!node) return;
        protect(node);
        if (node.querySelectorAll) node.querySelectorAll(selector).forEach(protect);
    }
    const observer = new MutationObserver(records => {
        for (const record of records) {
            if (record.type === "attributes") protect(record.target);
            else for (const node of record.addedNodes) scan(node);
        }
    });
    observer.observe(document, {subtree:true, childList:true, attributes:true,
        attributeFilter:["type","name","id","autocomplete","disabled"]});
    document.addEventListener("DOMContentLoaded", () => scan(document), {once:true});
    document.addEventListener("focusin", event => protect(event.target), true);
    scan(document);
})();
"""
