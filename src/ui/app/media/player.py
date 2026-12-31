import importlib.util
import re
import sys
import time
from pathlib import Path
from PyQt6.QtCore import QEvent,QPointF,QSize,QTimer,Qt,QUrl
from PyQt6.QtGui import (QColor,QCursor,QIcon,QKeySequence,QPainter,
                         QPainterPath,QPen,QPixmap,QPolygonF,QShortcut)
from PyQt6.QtMultimedia import QAudioBufferOutput,QAudioOutput,QMediaPlayer
from PyQt6.QtNetwork import QNetworkAccessManager,QNetworkRequest,QNetworkReply
from PyQt6.QtWidgets import (
    QApplication,QComboBox,QHBoxLayout,QLabel,QSizePolicy,
    QPushButton,QSlider,QStackedWidget,QStyle,QVBoxLayout,QWidget,
)
from ui.dialogpaths import dialogs_default_folder
from dialogs import DialogsFile,DialogsInput,DialogsMessage
from files import files_register,files_media_suffixes,files_playlist_suffixes
from i18n import I18nModel,i18n_app,i18n_subscribe,i18n_unsubscribe
from windows import WindowsFrame,windows_manager
i18n_text=i18n_app('media/player')
def player_helper(name):
    key= "coubicals_player_" + name
    if key not in sys.modules:
        path=Path(__file__).parent / "player" / (name + ".py")
        spec=importlib.util.spec_from_file_location(key,path)
        module=importlib.util.module_from_spec(spec)
        sys.modules[key]=module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(key,None)
            raise
    return sys.modules[key]
def player_visualiser():
    return player_helper("visualiser").PlayerVisualiser
def player_time(milliseconds):
    seconds=max(0,milliseconds // 1000)
    hours,seconds=divmod(seconds,3600)
    minutes,seconds=divmod(seconds,60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"
def player_pls(data,base):
    if len(data) > 256 * 1024:
        raise ValueError("PLS playlist is too large")
    text=data.decode("utf-8-sig",errors="replace")
    matches=re.findall(r"^\s*File(\d+)\s*=\s*(.*?)\s*$",
                         text,re.MULTILINE | re.IGNORECASE)
    titles={int(n):title.strip() for n,title in re.findall(r"^[ \t]*Title(\d+)[ \t]*=[ \t]*(.*)$",text,re.MULTILINE|re.IGNORECASE)}
    result=[]
    for number,value in sorted(matches,key=lambda match:int(match[0])):
        url=base.resolved(QUrl(value))
        if (url.isValid() and url.scheme().lower() in ("http", "https")
                and url.host()):
            result.append((url,titles.get(int(number),"")))
        elif base.isLocalFile() and url.isLocalFile():
            result.append((url,titles.get(int(number),"")))
    if not result:
        raise ValueError("No playable FileN entry in PLS playlist")
    return result
def player_folder_paths(folder):
    suffixes=files_media_suffixes() - files_playlist_suffixes()
    return sorted(
        (path for path in Path(folder).iterdir()
         if path.is_file() and path.suffix.lower() in suffixes),
        key=lambda path:(path.name.casefold(),path.name),
    )
def player_filters():
    return sorted({f"*{suffix}" for suffix in files_media_suffixes()}
                  | {f"*{suffix.upper()}" for suffix in files_media_suffixes()})
class PlayerIconButton(QPushButton):
    ICONS={
        "Play": "SP_MediaPlay", "Pause": "SP_MediaPause",
        "Stop": "SP_MediaStop", "Previous": "SP_MediaSkipBackward",
        "Next": "SP_MediaSkipForward", "Mute": "SP_MediaVolume",
        "Unmute": "SP_MediaVolumeMuted", "Fullscreen": "SP_TitleBarMaxButton",
        "Exit fullscreen": "SP_TitleBarNormalButton",
    }
    def __init__(self,name):
        super().__init__()
        self.control_name=name
        self.setIconSize(QSize(20,20))
        self.setMinimumSize(32,30)
        self.set_control(name)
    def set_control(self,name):
        self.control_name=name
        self.setToolTip(i18n_text(name))
        self.setAccessibleName(i18n_text(name))
        self.refresh_icon()
    def refresh_icon(self):
        from menu import menu_icon
        icon=self.style().standardIcon(getattr(QStyle.StandardPixmap,self.ICONS[self.control_name]))
        self.setIcon(menu_icon(icon))
    def changeEvent(self,event):
        super().changeEvent(event)
        if hasattr(self, "control_name") and event.type() in (
                QEvent.Type.PaletteChange,QEvent.Type.ApplicationPaletteChange,
                QEvent.Type.StyleChange):
            self.refresh_icon()
class PlayerLoopI18n(I18nModel):
    translations={
        "Loop playback: on":("Lecture en boucle : activée", "Wiedergabeschleife: ein",
                              "Riproduzione in loop: attiva", "Reproducción en bucle: activada"),
        "Loop playback: off":("Lecture en boucle : désactivée", "Wiedergabeschleife: aus",
                               "Riproduzione in loop: disattiva", "Reproducción en bucle: desactivada"),
    }
loop_text=PlayerLoopI18n()
class PlayerLoopButton(QPushButton):
    """Checkable repeat button, with a drawn icon independent of OS themes."""
    def __init__(self):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(False)
        self.setMinimumSize(32,30)
        self.setIconSize(QSize(20,20))
        self.toggled.connect(self.refresh)
        self.refresh()
    def refresh(self,*args):
        label=loop_text("Loop playback: on" if self.isChecked() else "Loop playback: off")
        self.setToolTip(label)
        self.setAccessibleName(label)
        pixmap=QPixmap(40,40)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter=QPainter(pixmap)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.scale(2,2)
            color=QColor("#3b9bea") if self.isChecked() else self.palette().buttonText().color()
            painter.setPen(QPen(color,1.8,Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            top=QPainterPath(QPointF(3,10))
            top.lineTo(3,7)
            top.quadTo(3,4,6,4)
            top.lineTo(16,4)
            bottom=QPainterPath(QPointF(17,10))
            bottom.lineTo(17,13)
            bottom.quadTo(17,16,14,16)
            bottom.lineTo(4,16)
            painter.drawPath(top)
            painter.drawPath(bottom)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawPolygon(QPolygonF([QPointF(13,1),QPointF(18.5,4),QPointF(13,7)]))
            painter.drawPolygon(QPolygonF([QPointF(7,13),QPointF(1.5,16),QPointF(7,19)]))
        finally:
            painter.end()
        self.setIcon(QIcon(pixmap))
    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type() in (QEvent.Type.PaletteChange,QEvent.Type.ApplicationPaletteChange,
                            QEvent.Type.StyleChange):
            self.refresh()
MEDIA_STATUS_KEYS={
    "NoMedia": "No media",
    "LoadingMedia": "Loading media…",
    "LoadedMedia": "Media loaded",
    "StalledMedia": "Media stalled",
    "BufferingMedia": "Buffering media…",
    "BufferedMedia": "Buffered media",
    "EndOfMedia": "End of media",
    "InvalidMedia": "Invalid media",
}
class PlayerWindow(WindowsFrame):
    icon_name= "desktop"
    def __init__(self):
        super().__init__(i18n_text("Media player"))
        self.file_path=None
        self.source_title= ""
        self.track_title= ""
        self.shutting_down=False
        self._system_paused=None
        self._standby_restore=None
        self.status_key= "No media"
        self.entries=[]
        self.entry_titles=[]
        self.entry_index=-1
        self.generation=0
        self.last_folder=dialogs_default_folder()
        self.pending=None
        self.probe_data=bytearray()
        self.probe_explicit=False
        self.probe_playlist=False
        self.overlay=None
        self.network=QNetworkAccessManager(self)
        self.probe_timeout=QTimer(self)
        self.probe_timeout.setSingleShot(True)
        self.probe_timeout.timeout.connect(self.probe_timed_out)
        self.seek_pending=None
        self.seek_active=None
        self.seek_resume=False
        self.seek_time=0.0
        self.seek_timer=QTimer(self)
        self.seek_timer.setInterval(100)
        self.seek_timer.timeout.connect(self.process_seek)
        self.media=QMediaPlayer(self)
        self.audio=QAudioOutput(self)
        self.audio.setVolume(0.7)
        self.media.setAudioOutput(self.audio)
        self.buffers=QAudioBufferOutput(self)
        self.media.setAudioBufferOutput(self.buffers)
        self.page=QWidget()
        self.page._coubicals_drop_owner=self
        layout=QVBoxLayout(self.page)
        layout.setContentsMargins(2,2,2,2)
        self.surface=QStackedWidget()
        self.video=player_helper("video").PlayerVideoSurface()
        self.visualiser=player_visualiser()()
        self.placeholder=QLabel(i18n_text("No video"))
        self.placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.surface.addWidget(self.video)
        self.surface.addWidget(self.visualiser)
        self.surface.addWidget(self.placeholder)
        self.media.setVideoSink(self.video.sink)
        layout.addWidget(self.surface,1)
        self.buffers.audioBufferReceived.connect(self.visualiser.feed)
        self.control_panel=QWidget()
        panel=QVBoxLayout(self.control_panel)
        panel.setContentsMargins(0,0,0,0)
        layout.addWidget(self.control_panel)
        self.controls_timer=QTimer(self)
        self.controls_timer.setInterval(80)
        self.controls_timer.timeout.connect(self.update_fullscreen_controls)
        self.page.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.track_row=QWidget()
        tracks=QHBoxLayout(self.track_row)
        tracks.setContentsMargins(0,0,0,0)
        self.previous_button=self.button(tracks, "Previous",lambda:self.step_track(-1))
        self.track_choice=QComboBox()
        self.track_choice.currentIndexChanged.connect(self.play_index)
        tracks.addWidget(self.track_choice,1)
        self.next_button=self.button(tracks, "Next",lambda:self.step_track(1))
        panel.addWidget(self.track_row)
        self.track_row.hide()
        self.now_playing_label=QLabel()
        self.now_playing_label.setTextFormat(Qt.TextFormat.PlainText)
        self.now_playing_label.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.now_playing_label.setAlignment(Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter)
        self.now_playing_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        panel.addWidget(self.now_playing_label)
        self.now_playing_label.hide()
        metadata=player_helper("metadata")
        self.now_playing=metadata.NowPlaying(self,self.media,self.network)
        self.now_playing.changed.connect(self.show_now_playing)
        self.position=QSlider(Qt.Orientation.Horizontal)
        self.position.setRange(0,0)
        self.position.setEnabled(False)
        self.position.sliderMoved.connect(self.preview_seek)
        self.position.sliderReleased.connect(lambda:self.seek(self.position.value()))
        self.position.valueChanged.connect(self.seek_if_not_dragging)
        panel.addWidget(self.position)
        controls=QHBoxLayout()
        self.play_button=self.button(controls, "Play",self.toggle_play)
        self.button(controls, "Stop",self.stop)
        self.loop_button=PlayerLoopButton()
        controls.addWidget(self.loop_button)
        self.time_label=QLabel("00:00 / 00:00")
        controls.addWidget(self.time_label)
        controls.addStretch(1)
        self.mute_button=self.button(controls, "Mute",self.toggle_mute)
        self.volume=QSlider(Qt.Orientation.Horizontal)
        self.volume.setRange(0,100)
        self.volume.setValue(70)
        self.volume.setMaximumWidth(110)
        self.volume.valueChanged.connect(
            lambda value:self.audio.setVolume(value / 100)
        )
        controls.addWidget(self.volume)
        self.rate=QComboBox()
        for speed in (0.5,0.75,1.0,1.25,1.5,2.0):
            self.rate.addItem(f"{speed:g}×", speed)
        self.rate.setCurrentIndex(2)
        self.rate.currentIndexChanged.connect(
            lambda index:self.media.setPlaybackRate(self.rate.itemData(index))
        )
        controls.addWidget(self.rate)
        self.full_button=self.button(controls, "Fullscreen",self.toggle_fullscreen)
        panel.addLayout(controls)
        self.set_work(self.page)
        self.build_actions()
        self.media.positionChanged.connect(self.update_position)
        self.media.durationChanged.connect(self.update_duration)
        self.media.seekableChanged.connect(self.position.setEnabled)
        self.media.seekableChanged.connect(self.restore_standby_position)
        self.media.durationChanged.connect(self.restore_standby_position)
        self.media.playbackStateChanged.connect(self.update_playback)
        self.media.hasVideoChanged.connect(self.update_surface)
        self.media.hasAudioChanged.connect(self.update_surface)
        self.media.mediaStatusChanged.connect(self.update_status)
        self.media.errorOccurred.connect(self.media_error)
        self.closed.connect(self.shutdown)
        i18n_subscribe(self.refresh_status_translation)
        self.refresh_status_translation()
        for key,callback in (("F11",self.toggle_fullscreen),
                              ("Escape",self.leave_fullscreen)):
            shortcut=QShortcut(QKeySequence(key),self.page)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(callback)
        self.update_surface()
    def button(self,layout,name,callback):
        button=PlayerIconButton(name)
        button.clicked.connect(lambda checked=False:callback())
        layout.addWidget(button)
        return button
    def build_actions(self):
        self.add_action("File", "Open",self.open_file)
        self.add_action("File", "Open folder",self.open_folder)
        self.add_action("File", "Open URL",self.open_url)
        self.add_action("File", "Properties",self.show_properties)
        self.add_action("File", "Exit",self.close_window)
        self.add_action("View", "Fullscreen",self.toggle_fullscreen).setShortcuts([])
        self.visual_action=self.add_action(
            "View", "Visualiser animation",self.update_surface
        )
        self.visual_action.setCheckable(True)
        self.visual_action.setChecked(False)
    def show_properties(self):
        url=self.media.source()
        if url.isEmpty():
            self.error(i18n_text("No media"))
            return
        from datetime import datetime
        lines=[]
        if url.isLocalFile():
            path=Path(url.toLocalFile())
            copy_text=path.name
            lines.append(f"{i18n_text('File')}: {path.name}")
            try:
                info=path.stat()
                lines.append(f"{i18n_text('Size')}: {info.st_size/1024:.2f} KiB")
                lines.append(f"{i18n_text('Modified')}: {datetime.fromtimestamp(info.st_mtime):%d/%m/%Y %H:%M}")
            except OSError:
                pass
        else:
            copy_text=bytes(url.toEncoded()).decode('ascii')
            lines.append(f"{i18n_text('Stream URL')}: {copy_text}")
        if 0<=self.entry_index<len(self.entry_titles) and self.entry_titles[self.entry_index]:
            lines.append(self.entry_titles[self.entry_index])
        if self.media.duration()>0:
            lines.append(f"{i18n_text('Duration')}: {player_time(self.media.duration())}")
        from PyQt6.QtMultimedia import QMediaMetaData
        data=self.media.metaData()
        for key in (QMediaMetaData.Key.Title,QMediaMetaData.Key.ContributingArtist,QMediaMetaData.Key.AudioCodec,QMediaMetaData.Key.VideoCodec,QMediaMetaData.Key.Resolution):
            value=data.stringValue(key)
            if value:lines.append(f"{i18n_text(QMediaMetaData.metaDataKeyToString(key))}: {value}")
        dialog=DialogsMessage(self.overlay or self,i18n_text("Properties"),"\n".join(lines))
        copy_button=QPushButton(i18n_text("Copy"))
        copy_button.clicked.connect(lambda checked=False:QApplication.clipboard().setText(copy_text))
        dialog.content.addWidget(copy_button)
        dialog.launch()
    def open_file(self):
        DialogsFile(
            self.overlay or self,i18n_text("Open"), "open",
            player_filters(),self.last_folder,
        ).launch(lambda path:path and self.open_source(path))
    def open_folder(self):
        DialogsFile(
            self.overlay or self,i18n_text("Open folder"), "folder",
            folder=self.last_folder,
        ).launch(lambda path:path and self.load_folder(path))
    def open_url(self):
        DialogsInput(
            self.overlay or self,i18n_text("Open URL"),
            i18n_text("Stream URL"),
        ).launch(lambda text:text and text.strip() and self.open_source(text.strip()))
    def reset_playback(self):
        self._standby_restore=None
        self.file_path=None
        self.source_title= ""
        self.now_playing.set_source(QUrl())
        self.show_now_playing("", "")
        self.generation += 1
        self.cancel_seek()
        self.cancel_probe()
        self.entries.clear()
        self.entry_titles.clear()
        self.entry_index=-1
        self.media.stop()
        self.video.clear()
        if not self.media.source().isEmpty():
            self.media.setSource(QUrl())
        self.refresh_tracks()
    def load_folder(self,folder):
        if self.shutting_down or self._system_paused is not None:
            return
        try:
            folder=Path(folder).resolve()
            paths=player_folder_paths(folder)
        except OSError as error:
            self.error(str(error))
            return
        if not paths:
            self.error(i18n_text("No supported media in this folder"))
            return
        self.last_folder=folder
        self.reset_playback()
        self.set_playlist([QUrl.fromLocalFile(str(path.resolve())) for path in paths])
    def open_dropped(self,paths):
        if self.shutting_down or self._system_paused is not None:
            return
        if len(paths) == 1:
            self.open_source(paths[0])
            return
        entries=[]
        try:
            for path in paths:
                path=Path(path)
                if path.is_dir():
                    entries.extend(QUrl.fromLocalFile(str(item.resolve()))
                                   for item in player_folder_paths(path))
                elif path.is_file() and path.suffix.lower() in files_media_suffixes():
                    url=QUrl.fromLocalFile(str(path.resolve()))
                    if path.suffix.lower() in files_playlist_suffixes():
                        with path.open("rb") as stream:
                            entries.extend(player_pls(stream.read(256 * 1024 + 1),url))
                    else:
                        entries.append(url)
        except (OSError,ValueError) as error:
            self.error(str(error))
            return
        if entries:
            self.reset_playback()
            self.set_playlist(entries)
        else:
            self.error(i18n_text("No supported media in the drop"))
    def open_source(self,source):
        if self.shutting_down or self._system_paused is not None:
            return
        source=str(source)
        url=QUrl(source)
        entries=None
        if url.scheme().lower() not in ("http", "https"):
            path=Path(source).expanduser()
            if path.is_dir():
                self.load_folder(path)
                return
            if not path.is_file():
                self.error(i18n_text("File not found"))
                return
            path=path.resolve()
            url=QUrl.fromLocalFile(str(path))
            if path.suffix.lower() == ".pls":
                try:
                    with path.open("rb") as stream:
                        entries=player_pls(stream.read(256 * 1024 + 1),url)
                except (OSError,ValueError) as error:
                    self.error(str(error))
                    return
            else:
                entries=[url]
            self.last_folder=path.parent
        self.reset_playback()
        if entries is not None:
            self.set_playlist(entries)
        else:
            self.probe(url)
    def set_playlist(self,entries):
        if self.shutting_down or self._system_paused is not None:
            return
        self.entries=[]
        self.entry_titles=[]
        for entry in entries:
            url,title=entry if isinstance(entry,tuple) else (entry,"")
            self.entries.append(url)
            self.entry_titles.append(title)
        self.entry_index=-1
        if self.entries:
            self.play_index(0)
        else:
            self.refresh_tracks()
    def refresh_tracks(self):
        from fileicons import fileicons_media_icon
        blocked=self.track_choice.blockSignals(True)
        try:
            self.track_choice.clear()
            for index,url in enumerate(self.entries):
                label=self.entry_titles[index] or url.fileName() or url.host() or url.toDisplayString()
                icon=fileicons_media_icon(url.path())
                self.track_choice.addItem(icon,label)
            self.track_choice.setCurrentIndex(self.entry_index)
        finally:
            self.track_choice.blockSignals(blocked)
        self.track_row.setVisible(len(self.entries) > 1 or any(self.entry_titles))
        self.previous_button.setEnabled(self.entry_index > 0)
        self.next_button.setEnabled(0 <= self.entry_index < len(self.entries) - 1)
    def play_index(self,index):
        if self.shutting_down or self._system_paused is not None or not 0 <= index < len(self.entries):
            return
        self._standby_restore=None
        self.generation += 1
        self.cancel_seek()
        self.cancel_probe()
        self.entry_index=index
        self.media.stop()
        self.refresh_tracks()
        self.play_source(self.entries[index])
    def step_track(self,direction):
        self.play_index(self.entry_index + direction)
    def queue_next(self,allow_loop=False):
        if self.shutting_down or self._system_paused is not None or not 0 <= self.entry_index < len(self.entries):
            return False
        index=self.entry_index + 1
        wrapping=index >= len(self.entries)
        if wrapping:
            if (not allow_loop or not self.loop_button.isChecked()
                    or self.media.duration() <= 0):
                return False
            index=0
        generation=self.generation
        def advance():
            if self.shutting_down or self._system_paused is not None or generation != self.generation:
                return
            if wrapping and (not self.loop_button.isChecked()
                             or self.media.mediaStatus() != QMediaPlayer.MediaStatus.EndOfMedia):
                return
            self.play_index(index)
        QTimer.singleShot(0,advance)
        return True
    def probe(self,url):
        if self.shutting_down or self._system_paused is not None:
            return
        self.probe_explicit=url.path().lower().endswith(".pls")
        self.probe_playlist=self.probe_explicit
        self.probe_data.clear()
        request=QNetworkRequest(url)
        request.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy,
        )
        reply=self.network.get(request)
        self.pending=reply
        reply.setReadBufferSize(256 * 1024 + 1)
        reply.metaDataChanged.connect(lambda:self.probe_headers(reply))
        reply.readyRead.connect(lambda:self.probe_read(reply))
        reply.finished.connect(lambda:self.probe_finished(reply))
        self.probe_timeout.start(12000)
        self.set_status("Connecting…")
    def probe_headers(self,reply):
        if reply is not self.pending:
            return
        content=str(reply.header(QNetworkRequest.KnownHeaders.ContentTypeHeader) or "").lower()
        if "scpls" in content or "mpegurl" not in content and "pls" in content:
            self.probe_playlist=True
        status=reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if (not self.probe_playlist and status is not None
                and 200 <= int(status) < 300
                and content.startswith(("audio/", "video/"))):
            url=reply.url()
            self.cancel_probe()
            self.set_playlist([url])
    def probe_read(self,reply):
        if reply is not self.pending:
            return
        self.probe_data.extend(bytes(reply.readAll()))
        head=bytes(self.probe_data[:512]).lstrip(b"\xef\xbb\xbf \r\n\t").lower()
        if head.startswith(b"[playlist]"):
            self.probe_playlist=True
        if not self.probe_playlist and len(self.probe_data) >= 512:
            url=reply.url()
            self.cancel_probe()
            self.set_playlist([url])
        elif len(self.probe_data) > 256 * 1024:
            self.cancel_probe()
            self.error("PLS playlist is too large")
    def probe_finished(self,reply):
        if reply is not self.pending:
            return
        self.probe_read(reply)
        if reply is not self.pending:
            return
        url=reply.url()
        data=bytes(self.probe_data)
        playlist=self.probe_playlist
        failed=reply.error() != QNetworkReply.NetworkError.NoError
        message=reply.errorString()
        self.cancel_probe()
        if playlist:
            try:
                if failed:
                    raise ValueError(message)
                self.set_playlist(player_pls(data,url))
            except ValueError as error:
                self.error(str(error))
        else:
            self.set_playlist([url])
    def probe_timed_out(self):
        if self.pending is None:
            return
        url=self.pending.url()
        playlist=self.probe_playlist
        self.cancel_probe()
        if playlist:
            self.error(i18n_text("Playlist request timed out"))
        else:
            self.set_playlist([url])
    def cancel_probe(self):
        self.probe_timeout.stop()
        reply,self.pending=self.pending,None
        if reply is not None:
            reply.abort()
            reply.deleteLater()
    def play_source(self,url):
        if self.shutting_down or self._system_paused is not None:
            return
        self.file_path=Path(url.toLocalFile()) if url.isLocalFile() else None
        self.source_title=url.fileName() or url.host()
        self.video.clear()
        self.now_playing.set_source(url)
        self.show_now_playing("", "")
        self.media.setSource(url)
        self.now_playing.update_native()
        self.media.play()
    def refresh_media_title(self):
        title=self.track_title or self.source_title or i18n_text("Media player")
        if self.title != title:
            self.set_title(title)
    def show_now_playing(self,title,artist):
        if self.shutting_down:
            return
        self.track_title=title
        self.refresh_media_title()
        text=player_helper("metadata").metadata_label(title,artist)
        self.now_playing_label.setText(text)
        self.now_playing_label.setToolTip(text)
        self.now_playing_label.setVisible(bool(text))
    def stop(self):
        if self.shutting_down or self._system_paused is not None:
            return
        self._standby_restore=None
        self.generation += 1
        self.cancel_seek()
        self.cancel_probe()
        self.media.stop()
        self.now_playing.set_source(self.media.source())
        self.show_now_playing("", "")
        self.video.clear()
    def toggle_play(self):
        if self.shutting_down or self._system_paused is not None:
            return
        if self.seek_active is not None:
            self.seek_resume=not self.seek_resume
            self.play_button.set_control("Pause" if self.seek_resume else "Play")
            return
        if self.media.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.media.pause()
        elif self.media.source().isEmpty():
            self.open_file()
        else:
            self.media.play()
    def toggle_mute(self):
        self.audio.setMuted(not self.audio.isMuted())
        self.mute_button.set_control("Unmute" if self.audio.isMuted() else "Mute")
    def preview_seek(self,value):
        total=self.media.duration()
        self.time_label.setText(
            f"{player_time(value)} / {player_time(total) if total else 'LIVE'}"
        )
    def seek_if_not_dragging(self,value):
        if not self.position.isSliderDown():
            self.seek(value)
    def seek(self,value):
        if self.shutting_down or self._system_paused is not None or not self.media.isSeekable():
            return
        self._standby_restore=None
        self.seek_pending=max(0,min(int(value),self.media.duration()))
        self.preview_seek(self.seek_pending)
        if not self.seek_timer.isActive():
            self.seek_timer.start()
    def process_seek(self):
        if self.shutting_down or self._system_paused is not None or not self.media.isSeekable():
            self.cancel_seek()
            return
        now=time.monotonic()
        status=self.media.mediaStatus()
        states=QMediaPlayer.MediaStatus
        if self.seek_active is not None:
            elapsed=now - self.seek_time
            busy=status in (states.LoadingMedia,states.StalledMedia,
                              states.BufferingMedia)
            arrived=abs(self.media.position() - self.seek_active) <= 1000
            if elapsed < .20 or (elapsed < 3.0 and
                    (not arrived or (busy and self.media.bufferProgress() < .99))):
                return
            self.seek_active=None
            self.video.finish_seek()
            if self.seek_pending is None:
                self.seek_timer.stop()
                if self.seek_resume:
                    self.media.play()
                self.seek_resume=False
                self.update_position(self.media.position())
                return
        if self.seek_pending is None:
            self.seek_timer.stop()
            return
        if not self.seek_resume and self.media.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.seek_resume=True
        target,self.seek_pending=self.seek_pending,None
        self.seek_active=target
        self.seek_time=now
        self.media.pause()
        self.video.prepare_seek(target)
        self.media.setPosition(target)
    def cancel_seek(self):
        self.seek_timer.stop()
        self.seek_pending=self.seek_active=None
        self.seek_resume=False
        self.video.finish_seek()
    def update_position(self,value):
        if self.position.isSliderDown() or self.seek_pending is not None or self.seek_active is not None:
            return
        blocked=self.position.blockSignals(True)
        try:
            self.position.setValue(value)
        finally:
            self.position.blockSignals(blocked)
        self.preview_seek(value)
    def update_duration(self,duration):
        blocked=self.position.blockSignals(True)
        try:
            self.position.setRange(0,max(0,duration))
        finally:
            self.position.blockSignals(blocked)
        self.position.setEnabled(self.media.isSeekable())
        self.update_position(self.media.position())
    def update_playback(self,state):
        if self._system_paused is not None and state == QMediaPlayer.PlaybackState.PlayingState:
            self.media.stop()
            return
        self.now_playing.set_running(self._system_paused is None and state==QMediaPlayer.PlaybackState.PlayingState)
        playing=(self.seek_resume if self.seek_active is not None
                   else state == QMediaPlayer.PlaybackState.PlayingState)
        self.play_button.set_control("Pause" if playing else "Play")
        self.update_surface()
    def update_surface(self,*args):
        visual=self.visual_action.isChecked()
        if self.media.hasVideo():
            self.surface.setCurrentWidget(self.video)
        elif visual and self.media.hasAudio():
            self.surface.setCurrentWidget(self.visualiser)
        else:
            self.surface.setCurrentWidget(self.placeholder)
        self.visualiser.set_running(
            self._system_paused is None and visual and self.media.hasAudio() and not self.media.hasVideo()
            and self.media.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        )
    def set_status(self,key):
        self.status_key=key
        self.refresh_status_translation()
    def refresh_status_translation(self):
        if not self.shutting_down:
            self.refresh_media_title()
            self.status_bar.showMessage(i18n_text(self.status_key))
            label=loop_text("Loop playback: on" if self.loop_button.isChecked() else "Loop playback: off")
            if self.loop_button.toolTip()!=label:
                self.loop_button.refresh()
    def update_status(self,status):
        if self.shutting_down or self._system_paused is not None:
            return
        self.restore_standby_position()
        self.set_status(MEDIA_STATUS_KEYS.get(status.name,status.name))
        if (status == QMediaPlayer.MediaStatus.EndOfMedia and self.entry_index >= 0
                and self.seek_active is None and self.seek_pending is None):
            self.queue_next(allow_loop=True)
    def media_error(self,code,message):
        if self.shutting_down or self._system_paused is not None or code == QMediaPlayer.Error.NoError:
            return
        self._standby_restore=None
        self.cancel_seek()
        if self.entry_index >= 0 and self.queue_next():
            return
        self.error(message or i18n_text("Cannot play media"))
    def error(self,message):
        if not self.shutting_down:
            DialogsMessage(self.overlay or self,i18n_text("Media player"),str(message)).launch()
    def set_active(self,active):
        super().set_active(active)
        if not active and getattr(self, "overlay",None) is not None:
            self.leave_fullscreen(focus=False)
    def toggle_fullscreen(self):
        if self.shutting_down or self._system_paused is not None:
            return
        if self.overlay is not None:
            self.leave_fullscreen()
            return
        host=self.window()
        root=host.centralWidget() if hasattr(host, "centralWidget") else host
        self.overlay=QWidget(root)
        self.overlay.setObjectName("playerFullscreen")
        self.overlay.setStyleSheet("QWidget#playerFullscreen { background: black; }")
        self.overlay.setGeometry(root.rect())
        layout=QVBoxLayout(self.overlay)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        page_layout=self.page.layout()
        self.normal_margins=page_layout.contentsMargins()
        self.normal_spacing=page_layout.spacing()
        self.normal_panel_fill=self.control_panel.autoFillBackground()
        page_layout.setContentsMargins(0,0,0,0)
        page_layout.setSpacing(0)
        page_layout.removeWidget(self.control_panel)
        self.control_panel.setAutoFillBackground(True)
        self.control_panel.hide()
        self.work_layout.removeWidget(self.page)
        layout.addWidget(self.page)
        root.installEventFilter(self)
        self.overlay.show()
        self.overlay.raise_()
        self.page.show()
        self.full_button.set_control("Exit fullscreen")
        self.page.setFocus()
        self.fullscreen_pointer=self.page.mapFromGlobal(QCursor.pos())
        self.controls_timer.start()
    def update_fullscreen_controls(self):
        if self.overlay is None:
            return
        point=self.page.mapFromGlobal(QCursor.pos())
        previous=self.fullscreen_pointer
        self.fullscreen_pointer=point
        panel=self.control_panel
        rect=self.page.rect()
        panel.setGeometry(0,max(0,rect.height() - panel.sizeHint().height()),
                          rect.width(),panel.sizeHint().height())
        bottom=rect.contains(point) and point.y() >= rect.height() - 24
        moved=point != previous
        hovered=panel.isVisible() and panel.geometry().contains(point)
        popup=self.track_choice.view().isVisible() or self.rate.view().isVisible()
        visible=((bottom and moved) or hovered or popup
                   or self.position.isSliderDown() or self.volume.isSliderDown())
        if visible:
            panel.show()
            panel.raise_()
        else:
            focus=self.page.focusWidget()
            if focus is not None and panel.isAncestorOf(focus):
                self.page.setFocus()
            panel.hide()
    def leave_fullscreen(self,focus=True):
        if self.overlay is None:
            return
        self.controls_timer.stop()
        page_layout=self.page.layout()
        page_layout.setContentsMargins(self.normal_margins)
        page_layout.setSpacing(self.normal_spacing)
        page_layout.addWidget(self.control_panel)
        self.control_panel.setAutoFillBackground(self.normal_panel_fill)
        self.control_panel.show()
        overlay,self.overlay=self.overlay,None
        overlay.parentWidget().removeEventFilter(self)
        overlay.layout().removeWidget(self.page)
        self.work_layout.addWidget(self.page)
        self.page.show()
        overlay.hide()
        overlay.deleteLater()
        self.full_button.set_control("Fullscreen")
        if focus:
            self.full_button.setFocus()
    def eventFilter(self,watched,event):
        if (self.overlay is not None and watched is self.overlay.parentWidget()
                and event.type() == QEvent.Type.Resize):
            self.overlay.setGeometry(watched.rect())
            self.overlay.raise_()
        return super().eventFilter(watched,event)
    def system_suspend(self):
        if self.shutting_down or self._system_paused is not None:
            return
        state=self.media.playbackState()
        source=QUrl(self.media.source())
        position=self.seek_pending if self.seek_pending is not None else self.seek_active
        if position is None:
            position=self.media.position()
        if self._standby_restore is not None:
            position=self._standby_restore
        snapshot={
            "source":source,
            "position":position if self.media.isSeekable() or self._standby_restore is not None else 0,
            "playing":self.seek_resume or state == QMediaPlayer.PlaybackState.PlayingState,
            "probe":QUrl(self.pending.url()) if self.pending is not None else None,
            "fullscreen":self.overlay is not None,
        }
        self._system_paused=snapshot
        self._standby_restore=None
        self.generation += 1
        self.cancel_seek()
        self.cancel_probe()
        self.now_playing.set_running(False)
        self.visualiser.set_running(False)
        self.leave_fullscreen(focus=False)
        if not source.isEmpty():
            self.media.stop()
            self.media.setSource(QUrl())
            self.media.setVideoSink(None)
            self.media.setAudioBufferOutput(None)
            self.media.setAudioOutput(None)
            self.video.clear()
    def system_continue(self):
        snapshot,self._system_paused=self._system_paused,None
        if snapshot is None or self.shutting_down:
            return
        source=snapshot["source"]
        probe=snapshot["probe"]
        if probe is not None:
            self.probe(probe)
        elif not source.isEmpty():
            self.media.setAudioOutput(self.audio)
            self.media.setAudioBufferOutput(self.buffers)
            self.media.setVideoSink(self.video.sink)
            self._standby_restore=snapshot["position"] if snapshot["position"] > 0 else None
            self.now_playing.set_source(source)
            self.media.setSource(source)
            self.restore_standby_position()
            if snapshot["playing"]:
                self.media.play()
        self.update_surface()
        if snapshot["fullscreen"] and self.overlay is None:
            self.toggle_fullscreen()
    def restore_standby_position(self,*args):
        target=self._standby_restore
        if (target is None or self._system_paused is not None or self.shutting_down
                or not self.media.isSeekable() or self.media.duration() <= 0):
            return
        self._standby_restore=None
        self.media.setPosition(min(int(target),self.media.duration()))
    def shutdown(self):
        if self.shutting_down:
            return
        self.shutting_down=True
        self._system_paused=self._standby_restore=None
        self.now_playing.set_source(QUrl())
        self.cancel_seek()
        i18n_unsubscribe(self.refresh_status_translation)
        self.entries.clear()
        self.entry_titles.clear()
        self.leave_fullscreen()
        self.cancel_probe()
        self.visualiser.set_running(False)
        try:
            self.buffers.audioBufferReceived.disconnect(self.visualiser.feed)
        except (TypeError,RuntimeError):
            pass
        self.media.stop()
        self.media.setAudioBufferOutput(None)
        self.media.setVideoSink(None)
        self.video.clear()
        self.media.setAudioOutput(None)
        if not self.media.source().isEmpty():
            self.media.setSource(QUrl())
    def show_about(self):
        DialogsMessage(self.overlay or self,i18n_text("Media player"),
                       i18n_text("Polyvalent audio and video player")).launch()
def player_launch(path=None):
    manager=windows_manager()
    if manager is None:
        return None
    for window in list(manager.windows):
        if isinstance(window,PlayerWindow) and not window.shutting_down:
            manager.activate(window)
            if path:
                window.open_source(path)
            return window
    window=manager.open(PlayerWindow())
    if path:
        window.open_source(path)
    return window
files_register("media",player_launch)
