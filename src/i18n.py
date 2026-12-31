import importlib.util
import sys
import weakref
from functools import lru_cache
from pathlib import Path
from session import session_get,session_set
def i18n_cultures():
    return {
        "en": "English",
        "fr": "Français",
        "de": "Deutsch",
        "it": "Italiano",
        "es": "Español",
    }
I18N_CATALOG_CULTURES=("fr", "de", "it", "es")
I18N_INDEX={
    culture:index
    for index,culture in enumerate(I18N_CATALOG_CULTURES)
}
@lru_cache(maxsize=1)
def i18n_shared_table():
    return {
        'Copies':('Copies', 'Kopien', 'Copie', 'Copias'),
        'Pages':('Pages', 'Seiten', 'Pagine', 'Páginas'),
        'All pages':('Toutes les pages', 'Alle Seiten', 'Tutte le pagine', 'Todas las páginas'),
        'Fit page':('Ajuster à la page', 'Ganze Seite', 'Adatta alla pagina', 'Ajustar a la página'),
        'Air quality (European AQI)':('Qualité de l’air (AQI européen)', 'Luftqualität (europäischer AQI)', 'Qualità dell’aria (AQI europeo)', 'Calidad del aire (ICA europeo)'),
        'Air quality data: CAMS ENSEMBLE via Open-Meteo.':('Qualité de l’air : CAMS ENSEMBLE via Open-Meteo.', 'Luftqualitätsdaten: CAMS ENSEMBLE über Open-Meteo.', 'Dati qualità dell’aria: CAMS ENSEMBLE tramite Open-Meteo.', 'Datos de calidad del aire: CAMS ENSEMBLE a través de Open-Meteo.'),
        'Application : filename':('Application : nom de fichier', 'Anwendung : Dateiname', 'Applicazione : nome file', 'Aplicación : nombre de archivo'),
        'Bottom center':('En bas au centre', 'Unten mittig', 'In basso al centro', 'Abajo en el centro'),
        'Bottom left':('En bas à gauche', 'Unten links', 'In basso a sinistra', 'Abajo a la izquierda'),
        'Bottom offset':('Décalage inférieur', 'Unterer Abstand', 'Distanza inferiore', 'Desplazamiento inferior'),
        'Bottom right':('En bas à droite', 'Unten rechts', 'In basso a destra', 'Abajo a la derecha'),
        'Cannot save weather settings':('Impossible d’enregistrer les paramètres météo', 'Wettereinstellungen konnten nicht gespeichert werden', 'Impossibile salvare le impostazioni meteo', 'No se pudo guardar la configuración meteorológica'),
        'Choose a location to enable weather':('Choisissez un lieu pour activer la météo', 'Ort für Wetterdaten auswählen', 'Scegli una località per attivare il meteo', 'Elige una ubicación para activar el tiempo'),
        'Cloud cover':('Couverture nuageuse', 'Bewölkung', 'Copertura nuvolosa', 'Nubosidad'),
        'Enable weather service':('Activer le service météo', 'Wetterdienst aktivieren', 'Attiva il servizio meteo', 'Activar el servicio meteorológico'),
        'Extremely poor':('Extrêmement mauvaise', 'Extrem schlecht', 'Estremamente scarsa', 'Extremadamente mala'),
        'Fair':('Acceptable', 'Befriedigend', 'Discreta', 'Aceptable'),
        'Free hosted service for non-commercial use. Searches and selected coordinates are sent to Open-Meteo.':('Service hébergé gratuit pour un usage non commercial. Les recherches et coordonnées choisies sont envoyées à Open-Meteo.', 'Kostenloser gehosteter Dienst für nichtkommerzielle Nutzung. Suchanfragen und ausgewählte Koordinaten werden an Open-Meteo gesendet.', 'Servizio gratuito ospitato per uso non commerciale. Ricerche e coordinate selezionate sono inviate a Open-Meteo.', 'Servicio alojado gratuito para uso no comercial. Las búsquedas y coordenadas seleccionadas se envían a Open-Meteo.'),
        'Good':('Bonne', 'Gut', 'Buona', 'Buena'),
        'Humidity':('Humidité', 'Luftfeuchtigkeit', 'Umidità', 'Humedad'),
        'Last available reading':('Dernière mesure disponible', 'Letzter verfügbarer Messwert', 'Ultima lettura disponibile', 'Última lectura disponible'),
        'Location':('Lieu', 'Ort', 'Località', 'Ubicación'),
        'Midday':('Midi', 'Mittag', 'Mezzogiorno', 'Mediodía'),
        'Moderate':('Modérée', 'Mäßig', 'Moderata', 'Moderada'),
        'Morning':('Matin', 'Morgen', 'Mattina', 'Mañana'),
        'Night':('Nuit', 'Nacht', 'Notte', 'Noche'),
        'No':('Non', 'Nein', 'No', 'No'),
        'No location selected':('Aucun lieu sélectionné', 'Kein Ort ausgewählt', 'Nessuna località selezionata', 'Ninguna ubicación seleccionada'),
        'No matching location':('Aucun lieu correspondant', 'Kein passender Ort', 'Nessuna località corrispondente', 'No se encontró ninguna ubicación'),
        'Poor':('Mauvaise', 'Schlecht', 'Scarsa', 'Mala'),
        'Popup position':('Position des notifications', 'Benachrichtigungsposition', 'Posizione notifiche', 'Posición de notificaciones'),
        'Rain':('Pluie', 'Regen', 'Pioggia', 'Lluvia'),
        'Refresh interval':("Intervalle d'actualisation", 'Aktualisierungsintervall', 'Intervallo di aggiornamento', 'Intervalo de actualización'),
        'Search failed':('Échec de la recherche', 'Suche fehlgeschlagen', 'Ricerca non riuscita', 'Error de búsqueda'),
        'Search for a city or postal code':('Rechercher une ville ou un code postal', 'Stadt oder Postleitzahl suchen', 'Cerca città o codice postale', 'Buscar ciudad o código postal'),
        'Searching…':('Recherche…', 'Suche läuft…', 'Ricerca…', 'Buscando…'),
        'Select a search result':('Sélectionnez un résultat', 'Suchergebnis auswählen', 'Seleziona un risultato', 'Selecciona un resultado'),
        'Show task list':('Afficher la liste des tâches', 'Fensterliste anzeigen', 'Mostra elenco attività', 'Mostrar lista de tareas'),
        'Sunset':('Coucher du soleil', 'Sonnenuntergang', 'Tramonto', 'Puesta de sol'),
        'Temperature':('Température', 'Temperatur', 'Temperatura', 'Temperatura'),
        'Test':('Tester', 'Testen', 'Prova', 'Probar'),
        'Test notification':('Notification de test', 'Testbenachrichtigung', 'Notifica di prova', 'Notificación de prueba'),
        'This is a preview of your notification settings.':('Ceci est un aperçu des paramètres de notification.', 'Dies ist eine Vorschau Ihrer Benachrichtigungseinstellungen.', "Questa è un'anteprima delle impostazioni delle notifiche.", 'Esta es una vista previa de la configuración de notificaciones.'),
        'Time of day':('Moment de la journée', 'Tageszeit', 'Momento della giornata', 'Momento del día'),
        'Top center':('En haut au centre', 'Oben mittig', 'In alto al centro', 'Arriba en el centro'),
        'Top left':('En haut à gauche', 'Oben links', 'In alto a sinistra', 'Arriba a la izquierda'),
        'Top offset':('Décalage supérieur', 'Oberer Abstand', 'Distanza superiore', 'Desplazamiento superior'),
        'Top right':('En haut à droite', 'Oben rechts', 'In alto a destra', 'Arriba a la derecha'),
        'Type at least two characters':('Saisissez au moins deux caractères', 'Mindestens zwei Zeichen eingeben', 'Digita almeno due caratteri', 'Introduce al menos dos caracteres'),
        'Updating weather…':('Actualisation de la météo…', 'Wetter wird aktualisiert…', 'Aggiornamento meteo…', 'Actualizando el tiempo…'),
        'Very poor':('Très mauvaise', 'Sehr schlecht', 'Molto scarsa', 'Muy mala'),
        'Weather':('Météo', 'Wetter', 'Meteo', 'Tiempo'),
        'Weather data: Open-Meteo (CC BY 4.0). Location data: GeoNames.':('Données météo : Open-Meteo (CC BY 4.0). Lieux : GeoNames.', 'Wetterdaten: Open-Meteo (CC BY 4.0). Ortsdaten: GeoNames.', 'Dati meteo: Open-Meteo (CC BY 4.0). Località: GeoNames.', 'Datos meteorológicos: Open-Meteo (CC BY 4.0). Ubicaciones: GeoNames.'),
        'Weather service disabled':('Service météo désactivé', 'Wetterdienst deaktiviert', 'Servizio meteo disattivato', 'Servicio meteorológico desactivado'),
        'Weather unavailable':('Météo indisponible', 'Wetter nicht verfügbar', 'Meteo non disponibile', 'Tiempo no disponible'),
        'Wind speed':('Vitesse du vent', 'Windgeschwindigkeit', 'Velocità del vento', 'Velocidad del viento'),
        'Yes':('Oui', 'Ja', 'Sì', 'Sí'),
        'Start screen recording':(
            'Démarrer l’enregistrement de l’écran',
            'Bildschirmaufnahme starten',
            'Avvia registrazione dello schermo',
            'Iniciar grabación de pantalla',
        ),
        'Stop screen recording':(
            'Arrêter l’enregistrement de l’écran',
            'Bildschirmaufnahme beenden',
            'Interrompi registrazione dello schermo',
            'Detener grabación de pantalla',
        ),
        'Cancel screen recording':(
            'Annuler l’enregistrement de l’écran',
            'Bildschirmaufnahme abbrechen',
            'Annulla registrazione dello schermo',
            'Cancelar grabación de pantalla',
        ),
        'Finishing screen recording':(
            'Finalisation de l’enregistrement de l’écran',
            'Bildschirmaufnahme wird abgeschlossen',
            'Completamento registrazione dello schermo',
            'Finalizando grabación de pantalla',
        ),
        'Screen recording unavailable':(
            'Enregistrement de l’écran indisponible',
            'Bildschirmaufnahme nicht verfügbar',
            'Registrazione dello schermo non disponibile',
            'Grabación de pantalla no disponible',
        ),
        'MP4 recording unavailable':(
            'Enregistrement MP4 indisponible',
            'MP4-Aufnahme nicht verfügbar',
            'Registrazione MP4 non disponibile',
            'Grabación MP4 no disponible',
        ),
        'Screen recording stopped unexpectedly':(
            'Enregistrement de l’écran interrompu',
            'Bildschirmaufnahme unerwartet beendet',
            'Registrazione dello schermo interrotta',
            'Grabación de pantalla interrumpida',
        ),
        'Cannot save screen recording':(
            'Impossible d’enregistrer la capture vidéo',
            'Bildschirmaufnahme kann nicht gespeichert werden',
            'Impossibile salvare la registrazione dello schermo',
            'No se puede guardar la grabación de pantalla',
        ),
        "Apply":('Appliquer', 'Anwenden', 'Applica', 'Aplicar'),
        "Mounted devices":(
            'Périphériques montés',
            'Eingehängte Laufwerke',
            'Dispositivi montati',
            'Dispositivos montados',
        ),
        "Access denied":(
            'Accès refusé',
            'Zugriff verweigert',
            'Accesso negato',
            'Acceso denegado',
        ),
        "Cascade windows":(
            'Disposer les fenêtres en cascade',
            'Fenster stapeln',
            'Disponi finestre a cascata',
            'Cascada de ventanas',
        ),
        "Game":(
            'Jeux',
            'Spiele',
            'Giochi',
            'Juegos',
        ),
        "Notification":(
            'Notification',
            'Benachrichtigung',
            'Notifica',
            'Notificación',
        ),
        "Yellow":(
            'Jaune',
            'Gelb',
            'Giallo',
            'Amarillo',
        ),
        "Orange":(
            'Orange',
            'Orange',
            'Arancione',
            'Naranja',
        ),
        "Red":(
            'Rouge',
            'Rot',
            'Rosso',
            'Rojo',
        ),
        "Lime":(
            'Vert citron',
            'Limettengrün',
            'Verde lime',
            'Verde lima',
        ),
        "Light blue":(
            'Bleu clair',
            'Hellblau',
            'Azzurro',
            'Azul claro',
        ),
        "Magenta":(
            'Magenta',
            'Magenta',
            'Magenta',
            'Magenta',
        ),
        'Annotate':(
            'Annoter',
            'Annotieren',
            'Annota',
            'Anotar',
        ),
        'Clear annotations':(
            'Effacer les annotations',
            'Anmerkungen löschen',
            'Cancella annotazioni',
            'Borrar anotaciones',
        ),
        'Show shortcuts':(
            'Afficher les raccourcis',
            'Tastenkürzel anzeigen',
            'Mostra scorciatoie',
            'Mostrar atajos',
        ),
        'commercial':(
            'commerciale',
            'kommerziell',
            'commerciale',
            'comercial',
        ),
        'module-dependent':(
            'selon le module',
            'modulabhängig',
            'dipende dal modulo',
            'según el módulo',
        ),
        'Developer':(
            'Développeur',
            'Entwickler',
            'Sviluppatore',
            'Desarrollador',
        ),
        'License':(
            'Licence',
            'Lizenz',
            'Licenza',
            'Licencia',
        ),
        'Not configured':(
            'Non configuré',
            'Nicht konfiguriert',
            'Non configurato',
            'Sin configurar',
        ),
        'Third-party components':(
            'Composants tiers',
            'Drittanbieter-Komponenten',
            'Componenti di terze parti',
            'Componentes de terceros',
        ),
        'Third-party notices':(
            'Mentions des tiers',
            'Drittanbieterhinweise',
            'Avvisi di terze parti',
            'Avisos de terceros',
        ),
        'Coubicals application':(
            'Application Coubicals',
            'Coubicals-Anwendung',
            'Applicazione Coubicals',
            'Aplicación Coubicals',
        ),
        'Configure the Coubicals desktop and preferences':(
            'Configurer le bureau Coubicals et ses préférences',
            'Coubicals-Desktop und Einstellungen konfigurieren',
            'Configura il desktop Coubicals e le preferenze',
            'Configurar el escritorio Coubicals y sus preferencias',
        ),
        'Arrange items':(
            'Organiser les icônes',
            'Symbole anordnen',
            'Disponi icone',
            'Organizar elementos',
        ),
        'Vertical left top':(
            'Vertical, en haut à gauche',
            'Vertikal, oben links',
            'Verticale, in alto a sinistra',
            'Vertical, arriba a la izquierda',
        ),
        'Vertical right top':(
            'Vertical, en haut à droite',
            'Vertikal, oben rechts',
            'Verticale, in alto a destra',
            'Vertical, arriba a la derecha',
        ),
        'Horizontal left top':(
            'Horizontal, en haut à gauche',
            'Horizontal, oben links',
            'Orizzontale, in alto a sinistra',
            'Horizontal, arriba a la izquierda',
        ),
        'Horizontal right top':(
            'Horizontal, en haut à droite',
            'Horizontal, oben rechts',
            'Orizzontale, in alto a destra',
            'Horizontal, arriba a la derecha',
        ),
        'Horizontal left bottom':(
            'Horizontal, en bas à gauche',
            'Horizontal, unten links',
            'Orizzontale, in basso a sinistra',
            'Horizontal, abajo a la izquierda',
        ),
        'Horizontal right bottom':(
            'Horizontal, en bas à droite',
            'Horizontal, unten rechts',
            'Orizzontale, in basso a destra',
            'Horizontal, abajo a la derecha',
        ),
        'Vertical bottom left':(
            'Vertical, en bas à gauche',
            'Vertikal, unten links',
            'Verticale, in basso a sinistra',
            'Vertical, abajo a la izquierda',
        ),
        'Vertical bottom right':(
            'Vertical, en bas à droite',
            'Vertikal, unten rechts',
            'Verticale, in basso a destra',
            'Vertical, abajo a la derecha',
        ),
        "items":(
            'éléments',
            'Elemente',
            'elementi',
            'elementos',
        ),
        "selected":(
            'sélectionnés',
            'ausgewählt',
            'selezionati',
            'seleccionados',
        ),
        "Free space":(
            'Espace libre',
            'Freier Speicher',
            'Spazio libero',
            'Espacio libre',
        ),
        "File System":(
            'Système de fichiers',
            'Dateisystem',
            'File system',
            'Sistema de archivos',
        ),
        "Discard changes?":(
            'Ignorer les modifications ?',
            'Änderungen verwerfen?',
            'Scartare le modifiche?',
            '¿Descartar cambios?',
        ),
        "File":(
            'Fichier',
            'Datei',
            'File',
            'Archivo',
        ),
        "Edit":(
            'Édition',
            'Bearbeiten',
            'Modifica',
            'Editar',
        ),
        "View":(
            'Affichage',
            'Ansicht',
            'Visualizza',
            'Ver',
        ),
        "Help":(
            'Aide',
            'Hilfe',
            'Aiuto',
            'Ayuda',
        ),
        "New":(
            'Nouveau',
            'Neu',
            'Nuovo',
            'Nuevo',
        ),
        "New file":(
            'Nouveau fichier',
            'Neue Datei',
            'Nuovo file',
            'Nuevo archivo',
        ),
        "New folder":(
            'Nouveau dossier',
            'Neuer Ordner',
            'Nuova cartella',
            'Nueva carpeta',
        ),
        "New tab":(
            'Nouvel onglet',
            'Neuer Tab',
            'Nuova scheda',
            'Nueva pestaña',
        ),
        "New window":(
            'Nouvelle fenêtre',
            'Neues Fenster',
            'Nuova finestra',
            'Nueva ventana',
        ),
        "Open":(
            'Ouvrir',
            'Öffnen',
            'Apri',
            'Abrir',
        ),
        "Save":(
            'Enregistrer',
            'Speichern',
            'Salva',
            'Guardar',
        ),
        "Save as":(
            'Enregistrer sous',
            'Speichern unter',
            'Salva con nome',
            'Guardar como',
        ),
        "Search":(
            'Rechercher',
            'Suchen',
            'Cerca',
            'Buscar',
        ),
        "Close":(
            'Fermer',
            'Schließen',
            'Chiudi',
            'Cerrar',
        ),
        "Print":(
            'Imprimer',
            'Drucken',
            'Stampa',
            'Imprimir',
        ),
        "Exit":(
            'Quitter',
            'Beenden',
            'Esci',
            'Salir',
        ),
        "Copy":(
            'Copier',
            'Kopieren',
            'Copia',
            'Copiar',
        ),
        "Cut":(
            'Couper',
            'Ausschneiden',
            'Taglia',
            'Cortar',
        ),
        "Paste":(
            'Coller',
            'Einfügen',
            'Incolla',
            'Pegar',
        ),
        "Undo":(
            'Annuler',
            'Rückgängig',
            'Annulla',
            'Deshacer',
        ),
        "Redo":(
            'Rétablir',
            'Wiederholen',
            'Ripristina',
            'Rehacer',
        ),
        "Delete":(
            'Supprimer',
            'Löschen',
            'Elimina',
            'Eliminar',
        ),
        "Rename":(
            'Renommer',
            'Umbenennen',
            'Rinomina',
            'Renombrar',
        ),
        "Select all":(
            'Tout sélectionner',
            'Alles auswählen',
            'Seleziona tutto',
            'Seleccionar todo',
        ),
        "Zoom ++":(
            'Zoom ++',
            'Zoom ++',
            'Zoom ++',
            'Acercar',
        ),
        "Zoom --":(
            'Zoom --',
            'Zoom --',
            'Zoom --',
            'Alejar',
        ),
        "Zoom reset":(
            'Zoom initial',
            'Zoom zurücksetzen',
            'Ripristina zoom',
            'Restablecer zoom',
        ),
        "Fullscreen":(
            'Plein écran',
            'Vollbild',
            'Schermo intero',
            'Pantalla completa',
        ),
        "Rotate left":(
            'Pivoter à gauche',
            'Nach links drehen',
            'Ruota a sinistra',
            'Girar a la izquierda',
        ),
        "Rotate right":(
            'Pivoter à droite',
            'Nach rechts drehen',
            'Ruota a destra',
            'Girar a la derecha',
        ),
        "About":(
            'À propos',
            'Über',
            'Informazioni',
            'Acerca de',
        ),
        "OK":(
            'OK',
            'OK',
            'OK',
            'Aceptar',
        ),
        "Cancel":(
            'Annuler',
            'Abbrechen',
            'Annulla',
            'Cancelar',
        ),
        "apps":(
            'applications',
            'Anwendungen',
            'applicazioni',
            'aplicaciones',
        ),
        "places":(
            'emplacements',
            'Orte',
            'posizioni',
            'lugares',
        ),
        "Home":(
            'Dossier personnel',
            'Persönlicher Ordner',
            'Cartella personale',
            'Inicio',
        ),
        "Desktop":(
            'Bureau',
            'Schreibtisch',
            'Scrivania',
            'Escritorio',
        ),
        "Trash":(
            'Corbeille',
            'Papierkorb',
            'Cestino',
            'Papelera',
        ),
        "Settings":(
            'Paramètres',
            'Einstellungen',
            'Impostazioni',
            'Configuración',
        ),
        "Appearance":(
            'Apparence',
            'Erscheinungsbild',
            'Aspetto',
            'Apariencia',
        ),
        "Fonts":(
            'Polices',
            'Schriften',
            'Caratteri',
            'Fuentes',
        ),
        "Background":(
            'Arrière-plan',
            'Hintergrund',
            'Sfondo',
            'Fondo',
        ),
        "Themes":(
            'Thèmes',
            'Designs',
            'Temi',
            'Temas',
        ),
        "Mouse":(
            'Souris',
            'Maus',
            'Mouse',
            'Ratón',
        ),
        "Shortcuts":(
            'Raccourcis',
            'Tastenkürzel',
            'Scorciatoie',
            'Atajos',
        ),
        "Light":(
            'Clair',
            'Hell',
            'Chiaro',
            'Claro',
        ),
        "Dark":(
            'Sombre',
            'Dunkel',
            'Scuro',
            'Oscuro',
        ),
        "Volume":(
            'Volume',
            'Lautstärke',
            'Volume',
            'Volumen',
        ),
        "Battery":(
            'Batterie',
            'Akku',
            'Batteria',
            'Batería',
        ),
        "Remaining":(
            'Restant',
            'Verbleibend',
            'Rimanente',
            'Restante',
        ),
        "Notifications":(
            'Notifications',
            'Benachrichtigungen',
            'Notifiche',
            'Notificaciones',
        ),
        "Week":(
            'Semaine',
            'Woche',
            'Settimana',
            'Semana',
        ),
        "Line":(
            'Ligne',
            'Zeile',
            'Riga',
            'Línea',
        ),
        "Col":(
            'Col',
            'Spalte',
            'Col.',
            'Columna',
        ),
        "Chars":(
            'Car.',
            'Zeichen',
            'Car.',
            'Caracteres',
        ),
        "Default":(
            'Par défaut',
            'Standard',
            'Predefinito',
            'Predeterminado',
        ),
        "White":(
            'Blanc',
            'Weiß',
            'Bianco',
            'Blanco',
        ),
        "Black":(
            'Noir',
            'Schwarz',
            'Nero',
            'Negro',
        ),
        "Style":(
            'Style',
            'Stil',
            'Stile',
            'Estilo',
        ),
        "Size":(
            'Taille',
            'Größe',
            'Dimensione',
            'Tamaño',
        ),
        "Unavailable":(
            'Indisponible',
            'Nicht verfügbar',
            'Non disponibile',
            'No disponible',
        ),
        "Print preview":(
            'Aperçu avant impression',
            'Druckvorschau',
            'Anteprima di stampa',
            'Vista previa de impresión',
        ),
        "Confirm":(
            'Confirmer',
            'Bestätigen',
            'Conferma',
            'Confirmar',
        ),
        "Abort":(
            'Annuler',
            'Abbrechen',
            'Annulla',
            'Abortar',
        ),
        "Preview":(
            'Aperçu',
            'Vorschau',
            'Anteprima',
            'Vista previa',
        ),
        "Color":(
            'Couleur',
            'Farbe',
            'Colore',
            'Color',
        ),
        "Pick color":(
            'Choisir une couleur',
            'Farbe auswählen',
            'Scegli colore',
            'Elegir color',
        ),
        "Display mode":(
            'Mode d’affichage',
            'Anzeigemodus',
            'Modalità di visualizzazione',
            'Modo de visualización',
        ),
        "Central":(
            'Centré',
            'Zentriert',
            'Centrato',
            'Central',
        ),
        "Centered":(
            'Centré',
            'Zentriert',
            'Centrato',
            'Centrado',
        ),
        "Center":(
            'Centrer',
            'Zentrieren',
            'Centra',
            'Centro',
        ),
        "Zoomed":(
            'Zoomé',
            'Gezoomt',
            'Ingrandito',
            'Ampliado',
        ),
        "Zoom":(
            'Zoom',
            'Zoom',
            'Zoom',
            'Zoom',
        ),
        "Stretch":(
            'Étiré',
            'Gestreckt',
            'Esteso',
            'Estirar',
        ),
        "Stretched":(
            'Étiré',
            'Gestreckt',
            'Esteso',
            'Estirado',
        ),
        "Scaled":(
            'Ajusté',
            'Skaliert',
            'Ridimensionato',
            'Escalado',
        ),
        "Scale":(
            'Ajuster',
            'Skalieren',
            'Ridimensiona',
            'Escalar',
        ),
        "Tiled":(
            'Mosaïque',
            'Gekachelt',
            'Affiancato',
            'En mosaico',
        ),
        "Tile":(
            'Mosaïque',
            'Kacheln',
            'Affianca',
            'Mosaico',
        ),
        "Click effect":(
            'Effet de clic',
            'Klickeffekt',
            'Effetto clic',
            'Efecto de clic',
        ),
        "Show click effect":(
            'Afficher l’effet de clic',
            'Klickeffekt anzeigen',
            'Mostra effetto clic',
            'Mostrar efecto de clic',
        ),
        "Red click effect":(
            'Effet de clic rouge',
            'Roter Klickeffekt',
            'Effetto clic rosso',
            'Efecto de clic rojo',
        ),
        "Fixed font":(
            'Police à chasse fixe',
            'Festbreitenschrift',
            'Carattere monospaziato',
            'Fuente monoespaciada',
        ),
        "UI font":(
            'Police de l’interface',
            'Oberflächenschrift',
            'Carattere dell’interfaccia',
            'Fuente de interfaz',
        ),
        "Language":(
            'Langue',
            'Sprache',
            'Lingua',
            'Idioma',
        ),
        "Today":(
            'Aujourd’hui',
            'Heute',
            'Oggi',
            'Hoy',
        ),
        "Month":(
            'Mois',
            'Monat',
            'Mese',
            'Mes',
        ),
        "Year":(
            'Année',
            'Jahr',
            'Anno',
            'Año',
        ),
        "central":(
            'Centré',
            'Zentriert',
            'Centrato',
            'central',
        ),
        "center":(
            'Centrer',
            'Zentrieren',
            'Centra',
            'centro',
        ),
        "zoomed":(
            'Zoomé',
            'Gezoomt',
            'Ingrandito',
            'ampliado',
        ),
        "zoom":(
            'Zoom',
            'Zoom',
            'Zoom',
            'zoom',
        ),
        "stretch":(
            'Étiré',
            'Gestreckt',
            'Esteso',
            'estirar',
        ),
        "scaled":(
            'Ajusté',
            'Skaliert',
            'Ridimensionato',
            'escalado',
        ),
        "scale":(
            'Ajuster',
            'Skalieren',
            'Ridimensiona',
            'escalar',
        ),
        "tiled":(
            'Mosaïque',
            'Gekachelt',
            'Affiancato',
            'en mosaico',
        ),
        "tile":(
            'Mosaïque',
            'Kacheln',
            'Affianca',
            'mosaico',
        ),
        "Name":(
            'Nom',
            'Name',
            'Nome',
            'Nombre',
        ),
        "Save changes?":(
            'Enregistrer les modifications ?',
            'Änderungen speichern?',
            'Salvare le modifiche?',
            '¿Guardar cambios?',
        ),
        "Monitor":(
            'Moniteur',
            'Monitor',
            'Monitoraggio',
            'Monitor',
        ),
        "Memory":(
            'Mémoire',
            'Speicher',
            'Memoria',
            'Memoria',
        ),
        "CPU":(
            'CPU',
            'CPU',
            'CPU',
            'CPU',
        ),
        "RX":(
            'RX',
            'RX',
            'RX',
            'RX',
        ),
        "TX":(
            'TX',
            'TX',
            'TX',
            'TX',
        ),
        'Develop':(
            'Développement',
            'Entwicklung',
            'Sviluppo',
            'Desarrollo',
        ),
        'Image':(
            'Image',
            'Bild',
            'Immagini',
            'Imagen',
        ),
        'Internet':(
            'Internet',
            'Internet',
            'Internet',
            'Internet',
        ),
        'Media':(
            'Multimédia',
            'Medien',
            'Multimedia',
            'Multimedia',
        ),
        'Office':(
            'Bureautique',
            'Büro',
            'Ufficio',
            'Oficina',
        ),
        'Utility':(
            'Utilitaires',
            'Dienstprogramme',
            'Utilità',
            'Utilidades',
        ),
        'No applications':(
            'Aucune application',
            'Keine Anwendungen',
            'Nessuna applicazione',
            'Sin aplicaciones',
        ),
        'Move to top':(
            'Déplacer en haut',
            'Nach oben verschieben',
            'Sposta in alto',
            'Mover arriba',
        ),
        'Move to bottom':(
            'Déplacer en bas',
            'Nach unten verschieben',
            'Sposta in basso',
            'Mover abajo',
        ),
        'Shift+wheel to scroll hidden taskbar items':(
            'Maj+molette pour faire défiler les éléments masqués',
            'Umschalt+Mausrad für ausgeblendete Leistenobjekte',
            'Maiusc+rotellina per scorrere gli elementi nascosti',
            'Mayús+rueda para ver elementos ocultos de la barra de tareas',
        ),
        'Favourites':(
            'Favoris',
            'Favoriten',
            'Preferiti',
            'Favoritos',
        ),
        'Add to favourites':(
            'Ajouter aux favoris',
            'Zu Favoriten hinzufügen',
            'Aggiungi ai preferiti',
            'Añadir a favoritos',
        ),
        'Remove favourite':(
            'Retirer le favori',
            'Favorit entfernen',
            'Rimuovi preferito',
            'Quitar favorito',
        ),
        'Previous':(
            'Précédent',
            'Zurück',
            'Precedente',
            'Anterior',
        ),
        'Next':(
            'Suivant',
            'Weiter',
            'Successivo',
            'Siguiente',
        ),
        'Exit fullscreen':(
            'Quitter le plein écran',
            'Vollbild verlassen',
            'Esci da schermo intero',
            'Salir de pantalla completa',
        ),
        'Open folder':(
            'Ouvrir un dossier',
            'Ordner öffnen',
            'Apri cartella',
            'Abrir carpeta',
        ),
        'File not found':(
            'Fichier introuvable',
            'Datei nicht gefunden',
            'File non trovato',
            'Archivo no encontrado',
        ),
        'Drop local files only':(
            'Déposez uniquement des fichiers locaux',
            'Nur lokale Dateien ablegen',
            'Trascina solo file locali',
            'Soltar solo archivos locales',
        ),
        'Unsupported image or drawing project':(
            'Image ou projet de dessin non pris en charge',
            'Nicht unterstütztes Bild oder Malprojekt',
            'Immagine o progetto di disegno non supportato',
            'Imagen o proyecto de pintura no compatible',
        ),
        'Tools':(
            'Outils',
            'Werkzeuge',
            'Strumenti',
            'Herramientas',
        ),
        'Left':(
            'Gauche',
            'Links',
            'Sinistra',
            'Izquierda',
        ),
        'Right':(
            'Droite',
            'Rechts',
            'Destra',
            'Derecha',
        ),
        'Top':(
            'Haut',
            'Oben',
            'Alto',
            'Arriba',
        ),
        'Bottom':(
            'Bas',
            'Unten',
            'Basso',
            'Abajo',
        ),
        'Foreground':(
            'Premier plan',
            'Vordergrund',
            'Primo piano',
            'Primer plano',
        ),
        'Colors':(
            'Couleurs',
            'Farben',
            'Colori',
            'Colores',
        ),
        'Choose color':(
            'Choisir une couleur',
            'Farbe auswählen',
            'Scegli colore',
            'Elegir color',
        ),
        'Width':(
            'Largeur',
            'Breite',
            'Larghezza',
            'Ancho',
        ),
        'Height':(
            'Hauteur',
            'Höhe',
            'Altezza',
            'Alto',
        ),
        'Untitled':(
            'Sans titre',
            'Unbenannt',
            'Senza titolo',
            'Sin título',
        ),
        'Saved':(
            'Enregistré',
            'Gespeichert',
            'Salvato',
            'Guardado',
        ),
        'Export':(
            'Exporter',
            'Exportieren',
            'Esporta',
            'Exportar',
        ),
        'Pages':(
            'Pages',
            'Seiten',
            'Pagine',
            'Páginas',
        ),
        'Page':(
            'Page',
            'Seite',
            'Pagina',
            'Página',
        ),
        'Invalid destination folder':(
            'Dossier de destination invalide',
            'Ungültiger Zielordner',
            'Cartella di destinazione non valida',
            'Carpeta de destino no válida',
        ),
        'Remove from favourites':(
            'Retirer des favoris',
            'Aus Favoriten entfernen',
            'Rimuovi dai preferiti',
            'Quitar de favoritos',
        ),
        'Title':(
            'Titre',
            'Titel',
            'Titolo',
            'Título',
        ),
        'Font size':(
            'Taille de police',
            'Schriftgröße',
            'Dimensione carattere',
            'Tamaño de fuente',
        ),
        'Next tab':(
            'Onglet suivant',
            'Nächster Tab',
            'Scheda successiva',
            'Siguiente pestaña',
        ),
        'Previous tab':(
            'Onglet précédent',
            'Vorheriger Tab',
            'Scheda precedente',
            'Pestaña anterior',
        ),
        'Clear all browsing data on close':(
            'Effacer toutes les données de navigation à la fermeture',
            'Alle Browserdaten beim Schließen löschen',
            'Cancella tutti i dati di navigazione alla chiusura',
            'Borrar todos los datos de navegación al cerrar',
        ),
        'Changing form protection reloads the current page.':(
            'Modifier la protection des formulaires recharge la page actuelle.',
            'Eine Änderung des Formularschutzes lädt die aktuelle Seite neu.',
            'Modificare la protezione dei moduli ricarica la pagina corrente.',
            'Cambiar la protección de formularios recarga la página actual.',
        ),
        'Close tab':(
            'Fermer l’onglet',
            'Tab schließen',
            'Chiudi scheda',
            'Cerrar pestaña',
        ),
    }
class I18nModel:
    """Inherited translator; app catalogs override the common vocabulary."""
    translations={}
    def text(self,key,culture=None):
        culture=culture or i18n_culture()
        index=I18N_INDEX.get(culture)
        if index is None:
            return key
        for entry in (self.translations.get(key),i18n_shared_table().get(key)):
            if entry is not None and index < len(entry) and entry[index]:
                return entry[index]
        entry=_i18n_combined_table().get(key)
        return entry[index] if entry is not None and index < len(entry) and entry[index] else key
    def __call__(self,key,culture=None):
        return self.text(key,culture)
def i18n_app_root():
    return Path(__file__).resolve().parent / "ui" / "app"
@lru_cache(maxsize=None)
def i18n_app(name):
    parts=name.split("/")
    if len(parts) != 2 or not all(part.isidentifier() for part in parts):
        raise ValueError("Invalid app translation name")
    path=i18n_app_root().joinpath(*parts, "i18n.py")
    if not path.is_file():
        return I18nModel()
    key= "_coubicals_i18n_" + "_".join(parts)
    spec=importlib.util.spec_from_file_location(key,path)
    module=importlib.util.module_from_spec(spec)
    sys.modules[key]=module
    try:
        spec.loader.exec_module(module)
        model=module.AppI18n()
        model.translations={
            key:tuple(entry[:len(I18N_CATALOG_CULTURES)])
            for key,entry in model.translations.items()
        }
        return model
    except Exception:
        sys.modules.pop(key,None)
        raise
@lru_cache(maxsize=1)
def _i18n_combined_table():
    table=dict(i18n_shared_table())
    for path in sorted(i18n_app_root().glob("*/*/i18n.py")):
        name=path.parent.relative_to(i18n_app_root()).as_posix()
        for key,entry in i18n_app(name).translations.items():
            table.setdefault(key,entry)
    return table
def i18n_table():
    return dict(_i18n_combined_table())
_i18n_listeners=set()
def i18n_subscribe(callback):
    reference=weakref.WeakMethod(callback) if getattr(callback, "__self__",None) else weakref.ref(callback)
    _i18n_listeners.add(reference)
def i18n_unsubscribe(callback):
    for reference in tuple(_i18n_listeners):
        if reference() is None or reference() == callback:
            _i18n_listeners.discard(reference)
_coubicals_safe_notify=True
def i18n_notify():
    from PyQt6 import sip
    from PyQt6.QtCore import QObject
    from log import log_warning
    for reference in tuple(_i18n_listeners):
        callback=reference()
        owner=getattr(callback, "__self__",None)
        if callback is None or (isinstance(owner,QObject) and sip.isdeleted(owner)):
            _i18n_listeners.discard(reference)
            continue
        if isinstance(owner,QObject):
            for values in vars(owner).values():
                if isinstance(values,list):
                    values[:]=[
                        value for value in values
                        if not (
                            isinstance(value,tuple)
                            and len(value) == 2
                            and isinstance(value[0],QObject)
                            and sip.isdeleted(value[0])
                        )
                    ]
        try:
            callback()
        except RuntimeError as error:
            message=str(error)
            if "wrapped C/C++ object" not in message or "deleted" not in message:
                raise
            log_warning("i18n", "stale translation widget skipped")
def i18n_apply_locale(culture):
    from PyQt6.QtCore import QLocale
    QLocale.setDefault(QLocale(culture))
def i18n_setup(application=None):
    stored=session_get("culture")
    culture=stored if stored in i18n_cultures() else "en"
    if stored != culture:
        session_set("culture",culture)
    i18n_culture.value=culture
    i18n_apply_locale(culture)
    return culture
def i18n_culture():
    if not hasattr(i18n_culture, "value"):
        stored=session_get("culture")
        i18n_culture.value=(
            stored if stored in i18n_cultures() else "en"
        )
    return i18n_culture.value
def i18n_set_culture(culture):
    if culture not in i18n_cultures():
        return
    old=i18n_culture()
    session_set("culture",culture)
    i18n_culture.value=culture
    i18n_apply_locale(culture)
    if old != culture:
        from ui.retranslate import retranslate_application
        retranslate_application(old)
    i18n_notify()
def i18n_text(key,culture=None):
    return I18nModel().text(key,culture)
