import json
import re
from PyQt6.QtCore import QObject,QTimer,QUrl,pyqtSignal
from PyQt6.QtMultimedia import QMediaMetaData
from PyQt6.QtNetwork import QNetworkRequest,QNetworkReply
def metadata_text(value):
    if isinstance(value,(tuple,list)):
        value=", ".join(str(part) for part in value if part)
    if not isinstance(value,str):
        return ""
    return " ".join(value.split())[:600]
def metadata_pair(title,artist=""):
    title,artist=metadata_text(title),metadata_text(artist)
    if not artist and " - " in title:
        artist,title=(part.strip() for part in title.split(" - ",1))
    return title,artist
def metadata_label(title,artist):
    return " — ".join(part for part in (artist,title) if part)
def metadata_native(data,stream=False):
    key=QMediaMetaData.Key
    title=metadata_text(data.value(key.Title))
    artist=""
    for name in ("ContributingArtist","AlbumArtist","LeadPerformer","Author","Composer"):
        field=getattr(key,name,None)
        if field is not None:
            artist=metadata_text(data.value(field))
            if artist:
                break
    return metadata_pair(title,artist) if stream else (title,artist)
def somafm_channel(url):
    host=url.host().casefold().rstrip(".")
    if url.scheme().casefold() not in ("http","https") or not (host=="somafm.com" or host.endswith(".somafm.com")):
        return ""
    match=re.fullmatch(r"/([a-z0-9][a-z0-9_-]{0,60})-\d{1,4}-(?:mp3|aac|aacp|ogg|opus)/?",url.path(),re.I)
    return match.group(1).lower() if match else ""
def somafm_track(data):
    parsed=json.loads(data)
    if not isinstance(parsed,dict):
        return ("","")
    songs=parsed.get("songs")
    if not isinstance(songs,list) or not songs or not isinstance(songs[0],dict):
        return ("","")
    row=songs[0]
    return metadata_text(row.get("title")),metadata_text(row.get("artist"))
class NowPlaying(QObject):
    changed=pyqtSignal(str,str)
    LIMIT=128*1024
    def __init__(self,parent,media,network):
        super().__init__(parent)
        self.media=media
        self.network=network
        self.source=QUrl()
        self.channel=""
        self.running=False
        self.reply=None
        self.buffer=bytearray()
        self.native=("","")
        self.feed=("","")
        self.current=("","")
        self.poll=QTimer(self)
        self.poll.setInterval(30000)
        self.poll.timeout.connect(self.request)
        self.timeout=QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.cancel)
        media.metaDataChanged.connect(self.update_native)
    def set_source(self,url):
        self.set_running(False)
        self.source=QUrl(url)
        self.channel=somafm_channel(self.source)
        self.native=self.feed=("","")
        self.publish()
    def set_running(self,active):
        active=bool(active)
        if active==self.running:
            return
        self.running=active
        if not active:
            self.poll.stop()
            self.cancel()
            return
        self.update_native()
        if self.channel:
            self.poll.start()
            self.request()
    def update_native(self):
        if self.source.isEmpty() or self.media.source()!=self.source:
            return
        native=metadata_native(self.media.metaData(),self.source.scheme() in ("http","https"))
        if any(native):
            self.native=native
            self.publish()
    def publish(self):
        pair=self.feed if self.feed[0] else self.native
        if pair!=self.current:
            self.current=pair
            self.changed.emit(*pair)
    def request(self):
        if not self.running or not self.channel or self.reply is not None:
            return
        request=QNetworkRequest(QUrl("https://somafm.com/songs/"+self.channel+".json"))
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
        request.setRawHeader(b"Accept",b"application/json")
        reply=self.network.get(request)
        self.reply=reply
        self.buffer.clear()
        reply.setReadBufferSize(self.LIMIT+1)
        reply.readyRead.connect(lambda:self.read(reply))
        reply.finished.connect(lambda:self.finish(reply))
        self.timeout.start(8000)
    def read(self,reply):
        if reply is not self.reply:
            return
        self.buffer.extend(bytes(reply.readAll()))
        if len(self.buffer)>self.LIMIT:
            self.cancel()
    def finish(self,reply):
        if reply is not self.reply:
            return
        self.read(reply)
        if reply is not self.reply:
            return
        data=bytes(self.buffer)
        ok=reply.error()==QNetworkReply.NetworkError.NoError
        self.cancel()
        if not ok or not self.running:
            return
        try:
            pair=somafm_track(data)
        except (ValueError,TypeError,UnicodeError):
            return
        if pair[0]:
            self.feed=pair
            self.publish()
    def cancel(self):
        self.timeout.stop()
        reply,self.reply=self.reply,None
        self.buffer.clear()
        if reply is not None:
            if not reply.isFinished():
                reply.abort()
            reply.deleteLater()
