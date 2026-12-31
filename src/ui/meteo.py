import html
import importlib.util
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from PyQt6 import sip
from PyQt6.QtCore import QObject,QPointF,QRectF,QSize,Qt,QTimer,pyqtSignal
from PyQt6.QtGui import QColor,QIcon,QPainter,QPen,QPixmap
from PyQt6.QtWidgets import (
    QCheckBox,QFormLayout,QHBoxLayout,QLabel,QLineEdit,QListWidget,
    QListWidgetItem,QPushButton,QSpinBox,QVBoxLayout,QWidget,
)
from i18n import I18nModel,i18n_culture,i18n_subscribe
from session import session_load,session_save
from windows import WindowsFrame,windows_manager
def meteo_provider():
    key= "coubicals_meteo_provider"
    if key not in sys.modules:
        path=Path(__file__).with_suffix("") / "provider.py"
        spec=importlib.util.spec_from_file_location(key,path)
        module=importlib.util.module_from_spec(spec)
        sys.modules[key]=module
        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(key,None)
            raise
    return sys.modules[key]
provider=meteo_provider()
MeteoPlace=provider.MeteoPlace
MeteoHttp=provider.MeteoHttp
meteo_place=provider.meteo_place
meteo_weather=provider.meteo_weather
meteo_air_quality=provider.meteo_air_quality
meteo_air_category=provider.meteo_air_category
meteo_search_results=provider.meteo_search_results
MIN_INTERVAL=10
MAX_INTERVAL=60
DEFAULT_INTERVAL=30
class MeteoI18n(I18nModel):
    translations={
        "Weather":("Météo", "Wetter", "Meteo", "Tiempo"),
        "Location":("Lieu", "Ort", "Località", "Ubicación"),
        "Search":("Rechercher", "Suchen", "Cerca", "Buscar"),
        "Search for a city or postal code":("Rechercher une ville ou un code postal", "Stadt oder Postleitzahl suchen", "Cerca città o codice postale", "Buscar ciudad o código postal"),
        "Enable weather service":("Activer le service météo", "Wetterdienst aktivieren", "Attiva il servizio meteo", "Activar el servicio meteorológico"),
        "Refresh interval":("Intervalle d'actualisation", "Aktualisierungsintervall", "Intervallo di aggiornamento", "Intervalo de actualización"),
        "Cloud cover":("Couverture nuageuse", "Bewölkung", "Copertura nuvolosa", "Nubosidad"),
        "Rain":("Pluie", "Regen", "Pioggia", "Lluvia"),
        "Monday":("Lundi", "Montag", "Lunedì", "Lunes"),
        "Tuesday":("Mardi", "Dienstag", "Martedì", "Martes"),
        "Wednesday":("Mercredi", "Mittwoch", "Mercoledì", "Miércoles"),
        "Thursday":("Jeudi", "Donnerstag", "Giovedì", "Jueves"),
        "Friday":("Vendredi", "Freitag", "Venerdì", "Viernes"),
        "Saturday":("Samedi", "Samstag", "Sabato", "Sábado"),
        "Sunday":("Dimanche", "Sonntag", "Domenica", "Domingo"),
        "Rain percentage is the daily maximum probability of precipitation, including snow.":(
            "Le pourcentage de pluie est la probabilité maximale quotidienne de précipitations, neige comprise.",
            "Der Regenprozentsatz ist die maximale tägliche Niederschlagswahrscheinlichkeit, einschließlich Schnee.",
            "La percentuale di pioggia è la probabilità massima giornaliera di precipitazioni, neve inclusa.",
            "El porcentaje de lluvia es la probabilidad máxima diaria de precipitación, incluida la nieve."),
        "Yes":("Oui", "Ja", "Sì", "Sí"),
        "No":("Non", "Nein", "No", "No"),
        "Unavailable":("Indisponible", "Nicht verfügbar", "Non disponibile", "No disponible"),
        "Air quality (European AQI)":("Qualité de l’air (AQI européen)", "Luftqualität (europäischer AQI)", "Qualità dell’aria (AQI europeo)", "Calidad del aire (ICA europeo)"),
        "Good":("Bonne", "Gut", "Buona", "Buena"),
        "Fair":("Acceptable", "Befriedigend", "Discreta", "Aceptable"),
        "Moderate":("Modérée", "Mäßig", "Moderata", "Moderada"),
        "Poor":("Mauvaise", "Schlecht", "Scarsa", "Mala"),
        "Very poor":("Très mauvaise", "Sehr schlecht", "Molto scarsa", "Muy mala"),
        "Extremely poor":("Extrêmement mauvaise", "Extrem schlecht", "Estremamente scarsa", "Extremadamente mala"),
        "Temperature":("Température", "Temperatur", "Temperatura", "Temperatura"),
        "Wind speed":("Vitesse du vent", "Windgeschwindigkeit", "Velocità del vento", "Velocidad del viento"),
        "Humidity":("Humidité", "Luftfeuchtigkeit", "Umidità", "Humedad"),
        "No location selected":("Aucun lieu sélectionné", "Kein Ort ausgewählt", "Nessuna località selezionata", "Ninguna ubicación seleccionada"),
        "Choose a location to enable weather":("Choisissez un lieu pour activer la météo", "Ort für Wetterdaten auswählen", "Scegli una località per attivare il meteo", "Elige una ubicación para activar el tiempo"),
        "Weather service disabled":("Service météo désactivé", "Wetterdienst deaktiviert", "Servizio meteo disattivato", "Servicio meteorológico desactivado"),
        "Searching…":("Recherche…", "Suche läuft…", "Ricerca…", "Buscando…"),
        "Updating weather…":("Actualisation de la météo…", "Wetter wird aktualisiert…", "Aggiornamento meteo…", "Actualizando el tiempo…"),
        "No matching location":("Aucun lieu correspondant", "Kein passender Ort", "Nessuna località corrispondente", "No se encontró ninguna ubicación"),
        "Search failed":("Échec de la recherche", "Suche fehlgeschlagen", "Ricerca non riuscita", "Error de búsqueda"),
        "Weather unavailable":("Météo indisponible", "Wetter nicht verfügbar", "Meteo non disponibile", "Tiempo no disponible"),
        "Last available reading":("Dernière mesure disponible", "Letzter verfügbarer Messwert", "Ultima lettura disponibile", "Última lectura disponible"),
        "Type at least two characters":("Saisissez au moins deux caractères", "Mindestens zwei Zeichen eingeben", "Digita almeno due caratteri", "Introduce al menos dos caracteres"),
        "Select a search result":("Sélectionnez un résultat", "Suchergebnis auswählen", "Seleziona un risultato", "Selecciona un resultado"),
        "Apply":("Appliquer", "Anwenden", "Applica", "Aplicar"),
        "Close":("Fermer", "Schließen", "Chiudi", "Cerrar"),
        "Saved":("Enregistré", "Gespeichert", "Salvato", "Guardado"),
        "Cannot save weather settings":("Impossible d’enregistrer les paramètres météo", "Wettereinstellungen konnten nicht gespeichert werden", "Impossibile salvare le impostazioni meteo", "No se pudo guardar la configuración meteorológica"),
        "Air quality data: CAMS ENSEMBLE via Open-Meteo.":("Qualité de l’air : CAMS ENSEMBLE via Open-Meteo.", "Luftqualitätsdaten: CAMS ENSEMBLE über Open-Meteo.", "Dati qualità dell’aria: CAMS ENSEMBLE tramite Open-Meteo.", "Datos de calidad del aire: CAMS ENSEMBLE a través de Open-Meteo."),
        "Weather data: Open-Meteo (CC BY 4.0). Location data: GeoNames.":("Données météo : Open-Meteo (CC BY 4.0). Lieux : GeoNames.", "Wetterdaten: Open-Meteo (CC BY 4.0). Ortsdaten: GeoNames.", "Dati meteo: Open-Meteo (CC BY 4.0). Località: GeoNames.", "Datos meteorológicos: Open-Meteo (CC BY 4.0). Ubicaciones: GeoNames."),
        "Free hosted service for non-commercial use. Searches and selected coordinates are sent to Open-Meteo.":("Service hébergé gratuit pour un usage non commercial. Les recherches et coordonnées choisies sont envoyées à Open-Meteo.", "Kostenloser gehosteter Dienst für nichtkommerzielle Nutzung. Suchanfragen und ausgewählte Koordinaten werden an Open-Meteo gesendet.", "Servizio gratuito ospitato per uso non commerciale. Ricerche e coordinate selezionate sono inviate a Open-Meteo.", "Servicio alojado gratuito para uso no comercial. Las búsquedas y coordenadas seleccionadas se envían a Open-Meteo."),
    }
tr=MeteoI18n()
def meteo_forecast_line(forecast):
    weekday=tr(("Monday", "Tuesday", "Wednesday", "Thursday",
                  "Friday", "Saturday", "Sunday")[forecast.day.weekday()])
    low = "–" if forecast.minimum is None else f"{forecast.minimum:.0f}"
    high = "–" if forecast.maximum is None else f"{forecast.maximum:.0f}"
    temperature = f"{low}/{high}°C"
    probability=forecast.precipitation_probability
    rain = tr("Unavailable") if probability is None else f"{probability:.0f}%"
    return f"{weekday} {forecast.day:%d/%m} :    {temperature}    {tr('Rain')} {rain}"
@dataclass(frozen=True)
class MeteoOptions:
    enabled:bool=True
    interval:int=DEFAULT_INTERVAL
    place:MeteoPlace | None=None
def meteo_interval(value):
    try:
        return max(MIN_INTERVAL,min(MAX_INTERVAL,int(value)))
    except (ValueError,TypeError,OverflowError):
        return DEFAULT_INTERVAL
def meteo_options(values=None):
    if values is None:
        values=session_load()
    try:
        raw=json.loads(values.get("meteo_location", "{}"))
        place=meteo_place(raw["name"],raw["latitude"],raw["longitude"])
    except (KeyError,ValueError,TypeError):
        place=None
    enabled=str(values.get("meteo_enabled", "1")).lower() in ("1", "true", "yes")
    return MeteoOptions(enabled,meteo_interval(values.get("meteo_interval")),place)
def meteo_save(options):
    values=session_load()
    place=options.place
    values.update(
        meteo_enabled="1" if options.enabled else "0",
        meteo_interval=str(meteo_interval(options.interval)),
        meteo_location=json.dumps({
            "name":place.name, "latitude":place.latitude, "longitude":place.longitude,
        },ensure_ascii=False) if place else "{}",
    )
    session_save(values)
class MeteoService(QObject):
    changed=pyqtSignal()
    def __init__(self,parent):
        super().__init__(parent)
        self.options=meteo_options()
        self.http=MeteoHttp(self)
        self.air_http=MeteoHttp(self)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.readings=None
        self.air_quality=None
        self.status= ""
        self.schedule()
    def schedule(self):
        self.timer.stop()
        if self.options.enabled and self.options.place is not None:
            self.timer.start(self.options.interval * 60 * 1000)
            self.refresh()
        else:
            self.http.cancel()
            self.air_http.cancel()
            self.air_quality=None
            self.status= ""
            self.changed.emit()
    def configure(self,options):
        options=MeteoOptions(options.enabled,meteo_interval(options.interval),options.place)
        previous=self.options
        meteo_save(options)
        self.options=options
        if previous.place != options.place or not options.enabled:
            self.readings=None
            self.air_quality=None
        if previous != options or not self.readings:
            self.http.cancel()
            self.air_http.cancel()
            self.schedule()
        else:
            self.changed.emit()
    def refresh(self):
        options=self.options
        if not options.enabled or options.place is None or self.http.reply is not None:
            return
        self.status= "Updating weather…"
        self.changed.emit()
        place=options.place
        def done(payload):
            if self.options.place != place or not self.options.enabled:
                return
            try:
                self.readings=meteo_weather(payload)
                self.status= ""
            except (ValueError,TypeError,OverflowError):
                self.status= "Weather unavailable"
            self.changed.emit()
        def air_done(payload):
            if self.options.place != place or not self.options.enabled:
                return
            self.air_quality=meteo_air_quality(payload)
            self.changed.emit()
        self.http.forecast(place,done)
        if self.air_http.reply is None:
            self.air_http.air_quality(place,air_done)
    def tooltip(self):
        options=self.options
        lines=[]
        if options.place:
            lines.append("<b>" + html.escape(options.place.name) + "</b>")
        else:
            lines.append("<b>" + html.escape(tr("Weather")) + "</b>")
        if not options.enabled:
            lines.append(html.escape(tr("Weather service disabled")))
        elif not options.place:
            lines.append(html.escape(tr("Choose a location to enable weather")))
        else:
            if self.readings:
                reading=self.readings
                if self.status == "Weather unavailable":
                    lines.append(html.escape(tr("Last available reading")))
                cloud=(tr("Unavailable") if reading.cloud_cover is None
                         else f"{reading.cloud_cover:.0f} %")
                rain=(tr("Unavailable") if reading.raining is None
                        else tr("Yes") if reading.raining else tr("No"))
                for key,value in (
                    ("Cloud cover",cloud),
                    ("Rain",rain),
                    ("Temperature", f"{reading.temperature:.1f} °C"),
                    ("Wind speed", f"{reading.wind:.1f} km/h"),
                    ("Humidity", f"{reading.humidity:.0f} %"),
                ):
                    lines.append(html.escape(tr(key) + ": " + value))
            if self.air_quality is not None:
                category=tr(meteo_air_category(self.air_quality))
                lines.append(html.escape(tr("Air quality (European AQI)") +
                                         f": {self.air_quality} ({category})"))
            if self.readings:
                lines.extend(html.escape(meteo_forecast_line(day)).replace("    ", "&nbsp;" * 4)
                             for day in self.readings.forecast)
            if self.status:
                lines.append(html.escape(tr(self.status)))
        if options.enabled and options.place:
            lines.append("Open-Meteo · CC BY 4.0" + (" · CAMS ENSEMBLE" if self.air_quality is not None else ""))
        return '<div align="left">' + "<br>".join(lines) + "</div>"
def meteo_icon():
    pixmap=QPixmap(24,24)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter=QPainter(pixmap)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#e6a51a"),1.8,Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap))
        for index in range(8):
            angle=index * math.pi / 4
            painter.drawLine(QPointF(12+7.5*math.cos(angle),12+7.5*math.sin(angle)),
                             QPointF(12+10.5*math.cos(angle),12+10.5*math.sin(angle)))
        painter.setPen(QPen(QColor("#bf7914"),1))
        painter.setBrush(QColor("#ffd34d"))
        painter.drawEllipse(QRectF(6.5,6.5,11,11))
    finally:
        painter.end()
    return QIcon(pixmap)
class MeteoButton(QPushButton):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setObjectName("taskbarMeteo")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setIcon(meteo_icon())
        self.setIconSize(QSize(20,20))
        self.setFixedWidth(30)
        self.service=MeteoService(self)
        self.dialog=None
        self.service.changed.connect(self.refresh)
        self.clicked.connect(self.open_dialog)
        i18n_subscribe(self.refresh)
        self.refresh()
    def refresh(self):
        if sip.isdeleted(self):
            return
        self.setAccessibleName(tr("Weather"))
        self.setToolTip(self.service.tooltip())
    def open_dialog(self,*ignored):
        manager=windows_manager()
        if manager is None:
            return
        if self.dialog is not None and not sip.isdeleted(self.dialog):
            manager.activate(self.dialog)
            return
        self.dialog=manager.open(MeteoDialog(self.service))
class MeteoDialog(WindowsFrame):
    def __init__(self,service):
        super().__init__(tr("Weather"))
        self.service=service
        self.search_http=MeteoHttp(self)
        self.place=service.options.place
        self.status_key= ""
        self.menu_bar.hide()
        self.tool_bar.hide()
        self.status_bar.hide()
        page=QWidget()
        layout=QVBoxLayout(page)
        self.enabled=QCheckBox()
        self.enabled.setChecked(service.options.enabled)
        layout.addWidget(self.enabled)
        form=QFormLayout()
        self.location_label=QLabel()
        self.location_name=QLabel()
        self.location_name.setTextFormat(Qt.TextFormat.PlainText)
        self.location_name.setWordWrap(True)
        self.interval_label=QLabel()
        self.interval=QSpinBox()
        self.interval.setRange(MIN_INTERVAL,MAX_INTERVAL)
        self.interval.setSuffix(" min")
        self.interval.setValue(service.options.interval)
        form.addRow(self.location_label,self.location_name)
        form.addRow(self.interval_label,self.interval)
        layout.addLayout(form)
        row=QHBoxLayout()
        self.query=QLineEdit()
        self.query.setMaxLength(120)
        self.search_button=QPushButton()
        row.addWidget(self.query,1)
        row.addWidget(self.search_button)
        layout.addLayout(row)
        self.results=QListWidget()
        layout.addWidget(self.results,1)
        self.status=QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.credit=QLabel()
        self.credit.setWordWrap(True)
        self.credit.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.credit)
        buttons=QHBoxLayout()
        self.apply_button=QPushButton()
        self.close_button=QPushButton()
        buttons.addStretch(1)
        buttons.addWidget(self.apply_button)
        buttons.addWidget(self.close_button)
        layout.addLayout(buttons)
        self.set_work(page)
        self.resize(540,420)
        self.query.returnPressed.connect(self.search)
        self.search_button.clicked.connect(self.search)
        self.results.currentItemChanged.connect(self.choose)
        self.apply_button.clicked.connect(self.apply)
        self.close_button.clicked.connect(self.close_window)
        self.closed.connect(self.search_http.cancel)
        i18n_subscribe(self.retranslate)
        self.retranslate()
    def message(self,key):
        self.status_key=key
        self.status.setText(tr(key) if key else "")
    def retranslate(self):
        if sip.isdeleted(self):
            return
        self.set_title(tr("Weather"))
        self.enabled.setText(tr("Enable weather service"))
        self.location_label.setText(tr("Location"))
        self.interval_label.setText(tr("Refresh interval"))
        self.location_name.setText(self.place.name if self.place else tr("No location selected"))
        self.query.setPlaceholderText(tr("Search for a city or postal code"))
        self.search_button.setText(tr("Search"))
        self.apply_button.setText(tr("Apply"))
        self.close_button.setText(tr("Close"))
        self.credit.setText(tr("Weather data: Open-Meteo (CC BY 4.0). Location data: GeoNames.")
                            + "\n" + tr("Air quality data: CAMS ENSEMBLE via Open-Meteo.")
                            + "\n" + tr("Free hosted service for non-commercial use. Searches and selected coordinates are sent to Open-Meteo."))
        self.credit.setToolTip(tr("Rain percentage is the daily maximum probability of precipitation, including snow."))
        self.message(self.status_key)
    def search(self,*ignored):
        query=self.query.text().strip()
        if len(query) < 2:
            self.message("Type at least two characters")
            return
        self.search_http.cancel()
        self.results.clear()
        self.message("Searching…")
        self.search_button.setEnabled(False)
        def done(payload):
            self.search_button.setEnabled(True)
            if payload is None:
                self.message("Search failed")
                return
            places=meteo_search_results(payload)
            for place in places:
                item=QListWidgetItem(place.name)
                item.setData(Qt.ItemDataRole.UserRole,place)
                self.results.addItem(item)
            self.message("Select a search result" if places else "No matching location")
        self.search_http.search(query,i18n_culture(),done)
    def choose(self,item,previous):
        if item is not None:
            place=item.data(Qt.ItemDataRole.UserRole)
            if isinstance(place,MeteoPlace):
                self.place=place
                self.location_name.setText(place.name)
                self.message("")
    def apply(self,*ignored):
        self.interval.interpretText()
        try:
            self.service.configure(MeteoOptions(self.enabled.isChecked(),self.interval.value(),self.place))
        except OSError:
            self.message("Cannot save weather settings")
            return
        self.message("Saved")
def meteo_setup(taskbar):
    button=taskbar.findChild(MeteoButton, "taskbarMeteo")
    if button is None:
        button=MeteoButton()
        taskbar.add_item("meteo",button)
    return button
