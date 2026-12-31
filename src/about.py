def about_name():
    return "Coubicals"
def about_version():
    return '3.1.0'
def about_developer():
    return 'Alexandre Raduly'
def about_email():
    return 'alexander14k28@gmail.com'
def about_license():
    return 'BSD-3-Clause'
def about_copyright_holder():
    return 'Alexandre Raduly <alexander14k28@gmail.com>'
def about_copyright_year():
    return '2026'
def about_license_url():
    return 'https://opensource.org/license/bsd-3-clause'
def about_info():
    return {
        "name":about_name(),
        "version":about_version(),
        "developer":about_developer(),
        "email":about_email(),
        "license":about_license(),
        "copyright_holder":about_copyright_holder(),
        "copyright_year":about_copyright_year(),
        "license_url":about_license_url(),
    }
def about_configured(value):
    return bool(str(value or "").strip()) and str(value).strip().casefold() not in (
        "tbd", "unknown", "none", "[copyright holder]",
    )
def about_legal_dir(root):
    from pathlib import Path
    root=Path(root)
    return root / "lic" if (root / "lic").is_dir() else root
def about_license_path(root):
    from pathlib import Path
    root=Path(root)
    for name in (".coubicals-export", ".cu" + "bes-export"):
        stamp=root / name
        if (not stamp.is_symlink() and stamp.is_file()
                and stamp.read_bytes() in (b"Coubicals source export\n", b"Cu" + b"bes source export\n")):
            return root / "LICENSE"
    return about_legal_dir(root) / "LICENSE"
def about_sync_documents(root):
    import os
    import re
    import tempfile
    from pathlib import Path
    root=Path(root)
    directory=about_legal_dir(root)
    info=about_info()
    if info["license"] != "BSD-3-Clause":
        raise OSError("Update the project license text explicitly before changing its identifier")
    if directory.is_symlink() or getattr(directory, "is_junction",lambda:False)():
        raise OSError("License directory must not be a link")
    def read(path):
        if not path.is_file() or path.is_symlink():
            raise OSError("Missing regular project document: " + str(path))
        return path.read_bytes().decode("utf-8")
    def single_line(value):
        value=str(value).strip()
        if not value or any(ord(char) < 32 for char in value):
            raise OSError("Invalid project metadata")
        return value
    license_path=about_license_path(root)
    readme_path=license_path.with_name("README.md")
    license_text=read(license_path)
    readme=read(readme_path)
    if not license_text.startswith("BSD 3-Clause License"):
        raise OSError("Project LICENSE does not match BSD-3-Clause")
    year=single_line(info["copyright_year"])
    if not re.fullmatch(r"[0-9]{4}(?:-[0-9]{4})?",year):
        raise OSError("Invalid copyright year")
    holder=info["copyright_holder"]
    match=re.search(r"(?m)^Copyright \(c\) ([0-9]{4}(?:-[0-9]{4})?), ([^\r\n]+)",license_text)
    if not match:
        raise OSError("Project copyright header not found")
    holder=single_line(holder) if about_configured(holder) else match.group(2)
    if about_configured(info["copyright_holder"]):
        license_text = license_text[:match.start()] + f"Copyright (c) {year}, {holder}" + license_text[match.end():]
    else:
        year=match.group(1)
    def md(value):
        import html
        return re.sub(r"([\\`*_{}\[\]#|])", r"\\\1",html.escape(single_line(value)))
    name=md(info["name"])
    version=md(info["version"])
    owner=md(holder) if about_configured(holder) else "[copyright holder]"
    email= " &lt;[email]&gt;"
    if about_configured(info["email"]):
        address=single_line(info["email"])
        email = f" <{address}>" if re.fullmatch(r"[^<>\s]+@[^<>\s]+", address) else " " + md(address)
    license_link=license_path.relative_to(readme_path.parent).as_posix()
    metadata=(
        "<!-- coubicals-metadata:start -->\n"
        "This project's original code is licensed under the BSD 3-Clause License - see the LICENSE\n"
        "file for details.\n\n"
        f"Copyright (c) {year} {owner}{email}\n\n"
        f"See [LICENSE]({license_link}) for the license governing this project.\n\n"
        f"**Version:** {version}\n"
        "<!-- coubicals-metadata:end -->"
    )
    prefix= r"(?:coubicals|cu(?:bes))-metadata"
    marker=re.compile(r"<!-- " + prefix + r":start -->.*?<!-- " + prefix + r":end -->",re.S)
    if len(marker.findall(readme)) != 1:
        raise OSError("README metadata markers are missing or duplicated")
    readme=marker.sub(lambda _:metadata,readme,count=1)
    readme=re.sub(r"\A# [^\r\n]+",lambda _: "# " + name,readme,count=1)
    readme=re.sub(r"\[LICENSE\]\((?:lic/)?LICENSE\)",
                    lambda _: f"[LICENSE]({license_link})", readme)
    notices_link=(directory / "THIRD-PARTY-NOTICES.md").relative_to(readme_path.parent).as_posix()
    readme=re.sub(r"\[third-party notices\]\((?:lic/)?THIRD-PARTY-NOTICES\.md\)",
                    lambda _: f"[third-party notices]({notices_link})", readme)
    doc_prefix= "../doc/" if readme_path.parent != root else "doc/"
    readme=re.sub(r"\((?:\.\./)?doc/([A-Za-z0-9_-]+\.md)\)",
                    lambda match: f"({doc_prefix}{match.group(1)})", readme)
    documents=[(license_path,license_text),(readme_path,readme)]
    for path,text in documents:
        data=text.encode("utf-8")
        if path.is_file() and path.read_bytes() == data:
            continue
        mode=(path if path.exists() else license_path).stat().st_mode & 0o777
        fd,temporary=tempfile.mkstemp(prefix=".license-",dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
            os.chmod(temporary,mode)
            os.replace(temporary,path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    return about_configured(info["copyright_holder"])
