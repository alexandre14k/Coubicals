import locale
import ntpath
import os
import re
import runpy
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote,urlsplit
def paths_language():
    explicit=os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG")
    def code(value):
        name=re.split(r"[_@.\-]",str(value or "").strip().lower(),maxsplit=1)[0]
        return {"english":"en","french":"fr","german":"de","italian":"it","spanish":"es"}.get(name,name)
    if explicit and code(explicit) in ("c","posix"):
        return "en"
    candidates=os.environ.get("LANGUAGE","").split(":")
    if explicit:
        candidates.append(explicit)
    else:
        try:
            candidates.append(locale.getlocale(locale.LC_MESSAGES)[0])
        except (AttributeError,ValueError):
            pass
        try:
            candidates.append(locale.getlocale()[0])
        except (ValueError,TypeError):
            pass
    for value in candidates:
        language=code(value)
        if language in ("en","fr","de","it","es"):
            return language
    return "en"
PATHS_TRANSLATIONS={
    's -- setup env':('s -- installer', 's -- Umgebung installieren', 's -- installare l’ambiente', 's -- instalar el entorno'),
    'b -- boot env':('b -- démarrer Coubicals', 'b -- Coubicals starten', 'b -- avviare Coubicals', 'b -- iniciar Coubicals'),
    'c -- clean env':('c -- nettoyer', 'c -- Umgebung bereinigen', 'c -- pulire l’ambiente', 'c -- limpiar el entorno'),
    'e -- export':('e -- exporter', 'e -- exportieren', 'e -- esportare', 'e -- exportar'),
    'k -- clear':('k -- effacer l’écran', 'k -- Bildschirm leeren', 'k -- pulire lo schermo', 'k -- limpiar la pantalla'),
    'm -- show menu':('m -- afficher le menu', 'm -- Menü anzeigen', 'm -- mostrare il menu', 'm -- mostrar el menú'),
    'x -- exit':('x -- quitter', 'x -- beenden', 'x -- uscire', 'x -- salir'),
    'setup done':('installation réussie', 'Installation erfolgreich', 'installazione riuscita', 'instalación completada'),
    'setup incomplete':('installation incomplète', 'Installation unvollständig', 'installazione incompleta', 'instalación incompleta'),
    'clean done':('nettoyage réussi', 'Bereinigung abgeschlossen', 'pulizia completata', 'limpieza completada'),
    'env missing, run setup':('environnement absent, lancez l’installation', 'Umgebung fehlt, Installation starten', 'ambiente assente, avviare l’installazione', 'falta el entorno, ejecute la instalación'),
    'out/ is not a regular directory':('out/ n’est pas un dossier normal', 'out/ ist kein reguläres Verzeichnis', 'out/ non è una cartella normale', 'out/ no es una carpeta normal'),
    'out/env/ is not a regular directory':('out/env/ n’est pas un dossier normal', 'out/env/ ist kein reguläres Verzeichnis', 'out/env/ non è una cartella normale', 'out/env/ no es una carpeta normal'),
    'error: {error}':('erreur : {error}', 'Fehler: {error}', 'errore: {error}', 'error: {error}'),
    'command exited with status {code}':('la commande s’est terminée avec le code {code}', 'Befehl mit Status {code} beendet', 'comando terminato con codice {code}', 'el comando terminó con el código {code}'),
    'failed':('échec', 'fehlgeschlagen', 'errore', 'fallido'),
    'PyMuPDF: OK':('PyMuPDF : OK', 'PyMuPDF: OK', 'PyMuPDF: OK', 'PyMuPDF: OK'),
    'Qt WebEngine: OK':('Qt WebEngine : OK', 'Qt WebEngine: OK', 'Qt WebEngine: OK', 'Qt WebEngine: OK'),
    '7z / ZIP AES: OK':('7z / ZIP AES : OK', '7z / ZIP AES: OK', '7z / ZIP AES: OK', '7z / ZIP AES: OK'),
    'PyMuPDF verification failed in out/env; repair the installation and run setup':('Échec de la vérification de PyMuPDF dans out/env ; réparez l’installation et relancez-la', 'PyMuPDF-Prüfung in out/env fehlgeschlagen; Installation reparieren und neu starten', 'Verifica PyMuPDF fallita in out/env; riparare e ripetere l’installazione', 'Falló la verificación de PyMuPDF en out/env; repare y repita la instalación'),
    'Qt WebEngine verification failed in out/env; repair the installation and run setup':('Échec de la vérification de Qt WebEngine dans out/env ; réparez l’installation et relancez-la', 'Qt-WebEngine-Prüfung in out/env fehlgeschlagen; Installation reparieren und neu starten', 'Verifica Qt WebEngine fallita in out/env; riparare e ripetere l’installazione', 'Falló la verificación de Qt WebEngine en out/env; repare y repita la instalación'),
    'Archive verification failed in out/env; repair the installation and run setup':('Échec de la vérification des archives dans out/env ; réparez l’installation et relancez-la', 'Archivprüfung in out/env fehlgeschlagen; Installation reparieren und neu starten', 'Verifica archivi fallita in out/env; riparare e ripetere l’installazione', 'Falló la verificación de archivos en out/env; repare y repita la instalación'),
    'License metadata: configure copyright holder in src/about.py before publication':('Métadonnées de licence : renseignez le titulaire des droits dans src/about.py avant publication', 'Lizenzmetadaten: Rechteinhaber vor Veröffentlichung in src/about.py eintragen', 'Metadati licenza: indicare il titolare dei diritti in src/about.py prima della pubblicazione', 'Metadatos de licencia: indique el titular de derechos en src/about.py antes de publicar'),
    'Cannot read dependency license metadata':('Impossible de lire les métadonnées de licence des dépendances', 'Lizenzmetadaten der Abhängigkeiten können nicht gelesen werden', 'Impossibile leggere i metadati delle licenze delle dipendenze', 'No se pueden leer los metadatos de licencia de las dependencias'),
    'Cannot parse dependency license metadata':('Impossible d’analyser les métadonnées de licence des dépendances', 'Lizenzmetadaten der Abhängigkeiten können nicht ausgewertet werden', 'Impossibile analizzare i metadati delle licenze delle dipendenze', 'No se pueden analizar los metadatos de licencia de las dependencias'),
    'Dependency license inventory: out/res/THIRD-PARTY-INSTALLED.md':('Inventaire des licences des dépendances : out/res/THIRD-PARTY-INSTALLED.md', 'Lizenzübersicht der Abhängigkeiten: out/res/THIRD-PARTY-INSTALLED.md', 'Inventario licenze delle dipendenze: out/res/THIRD-PARTY-INSTALLED.md', 'Inventario de licencias de dependencias: out/res/THIRD-PARTY-INSTALLED.md'),
    'Obsolete Mail dependency check: skipped (cannot verify isolated dependency graph)':('Vérification des anciennes dépendances de Mail ignorée (graphe non vérifiable)', 'Prüfung alter Mail-Abhängigkeiten übersprungen (Abhängigkeitsgraph nicht prüfbar)', 'Controllo vecchie dipendenze Mail saltato (grafo non verificabile)', 'Comprobación de dependencias antiguas de Mail omitida (grafo no verificable)'),
    'Obsolete Mail dependency check: skipped (invalid metadata)':('Vérification des anciennes dépendances de Mail ignorée (métadonnées invalides)', 'Prüfung alter Mail-Abhängigkeiten übersprungen (ungültige Metadaten)', 'Controllo vecchie dipendenze Mail saltato (metadati non validi)', 'Comprobación de dependencias antiguas de Mail omitida (metadatos no válidos)'),
    'Removing unused Mail dependencies: {names}':('Suppression des dépendances inutilisées de Mail : {names}', 'Ungenutzte Mail-Abhängigkeiten werden entfernt: {names}', 'Rimozione dipendenze Mail inutilizzate: {names}', 'Eliminando dependencias de Mail sin uso: {names}'),
    'Unable to clean obsolete Mail dependencies in out/env':('Impossible de supprimer les anciennes dépendances de Mail dans out/env', 'Alte Mail-Abhängigkeiten in out/env konnten nicht entfernt werden', 'Impossibile rimuovere vecchie dipendenze Mail in out/env', 'No se pudieron eliminar dependencias antiguas de Mail en out/env'),
    'Obsolete Mail dependencies: removed':('Anciennes dépendances de Mail supprimées', 'Alte Mail-Abhängigkeiten entfernt', 'Vecchie dipendenze Mail rimosse', 'Dependencias antiguas de Mail eliminadas'),
    'Installed dependencies':('Dépendances installées', 'Installierte Abhängigkeiten', 'Dipendenze installate', 'Dependencias instaladas'),
    'Package / version':('Paquet / version', 'Paket / Version', 'Pacchetto / versione', 'Paquete / versión'),
    'Size (KiB)':('Taille (Kio)', 'Größe (KiB)', 'Dimensione (KiB)', 'Tamaño (KiB)'),
    'KiB':('Kio', 'KiB', 'KiB', 'KiB'),
    'Common to all applications / setup and system utilities':('Commun à toutes les applications / installation et utilitaires système', 'Für alle Anwendungen / Installation und Systemwerkzeuge', 'Comune a tutte le applicazioni / installazione e utilità di sistema', 'Común a todas las aplicaciones / instalación y utilidades del sistema'),
    'Web browser':('Navigateur web', 'Webbrowser', 'Browser web', 'Navegador web'),
    'PDF viewer / PDF handling':('Lecteur PDF / traitement des PDF', 'PDF-Betrachter / PDF-Verarbeitung', 'Lettore PDF / gestione PDF', 'Visor PDF / gestión de PDF'),
    'Archive manager / compression and encryption':('Gestionnaire d’archives / compression et chiffrement', 'Archivverwaltung / Komprimierung und Verschlüsselung', 'Gestore archivi / compressione e cifratura', 'Gestor de archivos / compresión y cifrado'),
    'Terminal / IDE':('Terminal / EDI', 'Terminal / IDE', 'Terminale / IDE', 'Terminal / IDE'),
    'Windows audio controls':('Commandes audio Windows', 'Windows-Audiosteuerung', 'Controlli audio Windows', 'Controles de audio de Windows'),
    'Other installed packages':('Autres paquets installés', 'Weitere installierte Pakete', 'Altri pacchetti installati', 'Otros paquetes instalados'),
    'unavailable':('indisponible', 'nicht verfügbar', 'non disponibile', 'no disponible'),
    'Coubicals setup: {timestamp}':('Installation de Coubicals : {timestamp}', 'Coubicals-Installation: {timestamp}', 'Installazione di Coubicals: {timestamp}', 'Instalación de Coubicals: {timestamp}'),
    'Status: {status}':('État : {status}', 'Status: {status}', 'Stato: {status}', 'Estado: {status}'),
    'complete':('terminée', 'abgeschlossen', 'completata', 'completada'),
    'incomplete':('incomplète', 'unvollständig', 'incompleta', 'incompleta'),
    'Sizes: KiB (1 KiB = 1024 bytes), installed regular file lengths.':('Tailles : Kio (1 Kio = 1024 octets), longueurs des fichiers installés.', 'Größen: KiB (1 KiB = 1024 Byte), Länge der installierten regulären Dateien.', 'Dimensioni: KiB (1 KiB = 1024 byte), lunghezze dei file installati.', 'Tamaños: KiB (1 KiB = 1024 bytes), longitud de los archivos instalados.'),
    'Symlinks and junction targets are excluded.':('Les liens symboliques et les cibles de jonctions sont exclus.', 'Symbolische Links und Verknüpfungsziele sind ausgeschlossen.', 'I collegamenti simbolici e le destinazioni delle giunzioni sono esclusi.', 'Se excluyen los enlaces simbólicos y los destinos de las uniones.'),
    'Setup output':('Sortie de l’installation', 'Installationsausgabe', 'Output dell’installazione', 'Salida de la instalación'),
    'Warning: {count} inaccessible entries; out/ total is partial.':('Attention : {count} entrées inaccessibles ; le total de out/ est partiel.', 'Warnung: {count} unzugängliche Einträge; Gesamtgröße von out/ ist unvollständig.', 'Attenzione: {count} voci inaccessibili; totale di out/ parziale.', 'Aviso: {count} entradas inaccesibles; el total de out/ es parcial.'),
    'out/ includes the environment, resources, exports, other files and this report.':('out/ contient l’environnement, les ressources, les exports, les autres fichiers et ce rapport.', 'out/ enthält Umgebung, Ressourcen, Exporte, weitere Dateien und diesen Bericht.', 'out/ contiene ambiente, risorse, esportazioni, altri file e questo rapporto.', 'out/ incluye el entorno, recursos, exportaciones, otros archivos y este informe.'),
    'out/ total: {size} KiB':('Total out/ : {size} Kio', 'out/ gesamt: {size} KiB', 'Totale out/: {size} KiB', 'Total out/: {size} KiB'),
    'report: out/stats.log':('rapport : out/stats.log', 'Bericht: out/stats.log', 'rapporto: out/stats.log', 'informe: out/stats.log'),
    'Use run/run.bat with Python 3.14 on Windows':('Utilisez run/run.bat avec Python 3.14 sous Windows', 'Unter Windows run/run.bat mit Python 3.14 verwenden', 'Usare run/run.bat con Python 3.14 su Windows', 'Use run/run.bat con Python 3.14 en Windows'),
    'Incompatible out/env. Run run/run.bat to migrate it safely.':('out/env incompatible. Lancez run/run.bat pour le migrer en toute sécurité.', 'out/env inkompatibel. run/run.bat zur sicheren Migration starten.', 'out/env incompatibile. Eseguire run/run.bat per una migrazione sicura.', 'out/env incompatible. Ejecute run/run.bat para migrarlo de forma segura.'),
    'run/run.py: export command was not fully removed':('run/run.py : commande d’export non entièrement supprimée', 'run/run.py: Exportbefehl nicht vollständig entfernt', 'run/run.py: comando di esportazione non rimosso completamente', 'run/run.py: comando de exportación no eliminado por completo'),
    'img/ must be a regular directory':('img/ doit être un dossier normal', 'img/ muss ein reguläres Verzeichnis sein', 'img/ deve essere una cartella normale', 'img/ debe ser una carpeta normal'),
    '{folder}/ must be a regular directory':('{folder}/ doit être un dossier normal', '{folder}/ muss ein reguläres Verzeichnis sein', '{folder}/ deve essere una cartella normale', '{folder}/ debe ser una carpeta normal'),
    'Missing project directory: {folder}/':('Dossier du projet manquant : {folder}/', 'Projektverzeichnis fehlt: {folder}/', 'Cartella del progetto mancante: {folder}/', 'Falta la carpeta del proyecto: {folder}/'),
    'Missing regular license file: {path}':('Fichier de licence normal manquant : {path}', 'Reguläre Lizenzdatei fehlt: {path}', 'File di licenza normale mancante: {path}', 'Falta el archivo de licencia normal: {path}'),
    'License entry conflicts with export layout: {name}':('Entrée de licence incompatible avec l’export : {name}', 'Lizenzeintrag kollidiert mit Exportstruktur: {name}', 'Voce di licenza in conflitto con l’esportazione: {name}', 'Entrada de licencia incompatible con la exportación: {name}'),
    'Symbolic links are not allowed in license files: {name}':('Les liens symboliques sont interdits dans les fichiers de licence : {name}', 'Symbolische Links in Lizenzdateien sind nicht zulässig: {name}', 'Collegamenti simbolici non consentiti nei file di licenza: {name}', 'No se permiten enlaces simbólicos en archivos de licencia: {name}'),
    'Invalid license file: {name}':('Fichier de licence invalide : {name}', 'Ungültige Lizenzdatei: {name}', 'File di licenza non valido: {name}', 'Archivo de licencia no válido: {name}'),
    'Missing regular project directory: {folder}/':('Dossier normal du projet manquant : {folder}/', 'Reguläres Projektverzeichnis fehlt: {folder}/', 'Cartella normale del progetto mancante: {folder}/', 'Falta la carpeta normal del proyecto: {folder}/'),
    '{label} is not a regular directory':('{label} n’est pas un dossier normal', '{label} ist kein reguläres Verzeichnis', '{label} non è una cartella normale', '{label} no es una carpeta normal'),
    'out/exp/ already contains files and is not a generated Coubicals export':('out/exp/ contient déjà des fichiers et n’est pas un export Coubicals généré', 'out/exp/ enthält bereits Dateien und ist kein erzeugter Coubicals-Export', 'out/exp/ contiene già file e non è un’esportazione Coubicals generata', 'out/exp/ ya contiene archivos y no es una exportación generada de Coubicals'),
    'Export Coubicals source code':('Exporter le code source de Coubicals', 'Coubicals-Quellcode exportieren', 'Esportare il codice sorgente di Coubicals', 'Exportar el código fuente de Coubicals'),
    'Keep comments and formatting after header removal':('Conserver les commentaires et la mise en forme après suppression des en-têtes', 'Kommentare und Formatierung nach Entfernen der Kopfzeilen behalten', 'Mantenere commenti e formattazione dopo la rimozione delle intestazioni', 'Conservar comentarios y formato tras eliminar encabezados'),
    'export done: out/exp/ ({files} files, {stripped} Python markers removed, {minified} Python files minified, {saved:.2f} KiB saved, {images} img/ files, {legal} license files, {skipped} skipped)':('export réussi : out/exp/ ({files} fichiers, {stripped} marqueurs Python supprimés, {minified} fichiers Python minifiés, {saved:.2f} Kio économisés, {images} fichiers img/, {legal} fichiers de licence, {skipped} ignorés)', 'Export abgeschlossen: out/exp/ ({files} Dateien, {stripped} Python-Markierungen entfernt, {minified} Python-Dateien minifiziert, {saved:.2f} KiB gespart, {images} img/-Dateien, {legal} Lizenzdateien, {skipped} übersprungen)', 'esportazione completata: out/exp/ ({files} file, {stripped} marcatori Python rimossi, {minified} file Python minimizzati, {saved:.2f} KiB risparmiati, {images} file img/, {legal} file di licenza, {skipped} saltati)', 'exportación completada: out/exp/ ({files} archivos, {stripped} marcadores Python eliminados, {minified} archivos Python minificados, {saved:.2f} KiB ahorrados, {images} archivos img/, {legal} archivos de licencia, {skipped} omitidos)'),
    'usage: opt.py setup|boot':('utilisation : opt.py setup|boot', 'Verwendung: opt.py setup|boot', 'uso: opt.py setup|boot', 'uso: opt.py setup|boot'),
    'usage: stats.py capture|report <transcript> [status]':('utilisation : stats.py capture|report <journal> [état]', 'Verwendung: stats.py capture|report <Protokoll> [Status]', 'uso: stats.py capture|report <registro> [stato]', 'uso: stats.py capture|report <registro> [estado]'),
    'Press Enter to continue (Ctrl+C to cancel): ':('Appuyez sur Entrée pour continuer (Ctrl+C pour annuler) : ', 'Eingabetaste zum Fortfahren (Strg+C zum Abbrechen): ', 'Premere Invio per continuare (Ctrl+C per annullare): ', 'Pulse Intro para continuar (Ctrl+C para cancelar): '),
    'Add the Python launcher directory to your user PATH: {path}':('Ajouter le dossier du lanceur Python au PATH utilisateur : {path}', 'Verzeichnis des Python-Startprogramms zum Benutzer-PATH hinzufügen: {path}', 'Aggiungere la cartella del launcher Python al PATH utente: {path}', 'Añadir la carpeta del lanzador de Python al PATH de usuario: {path}'),
    'Python launcher directory already in user PATH':('Dossier du lanceur Python déjà présent dans le PATH utilisateur', 'Verzeichnis des Python-Startprogramms bereits im Benutzer-PATH', 'Cartella del launcher Python già presente nel PATH utente', 'La carpeta del lanzador Python ya está en el PATH de usuario'),
    'Python launcher directory added to user PATH':('Dossier du lanceur Python ajouté au PATH utilisateur', 'Verzeichnis des Python-Startprogramms zum Benutzer-PATH hinzugefügt', 'Cartella del launcher Python aggiunta al PATH utente', 'Carpeta del lanzador Python añadida al PATH de usuario'),
    'Python launcher not found; run run/run.bat first':('Lanceur Python introuvable ; lancez d’abord run/run.bat', 'Python-Startprogramm nicht gefunden; zuerst run/run.bat starten', 'Launcher Python non trovato; avviare prima run/run.bat', 'No se encontró el lanzador Python; ejecute primero run/run.bat'),
    'Prepare the Coubicals virtual environment in out/env/':('Préparer l’environnement virtuel Coubicals dans out/env/', 'Virtuelle Coubicals-Umgebung in out/env/ vorbereiten', 'Preparare l’ambiente virtuale Coubicals in out/env/', 'Preparar el entorno virtual de Coubicals en out/env/'),
    'Install and verify application dependencies':('Installer et vérifier les dépendances des applications', 'Anwendungsabhängigkeiten installieren und prüfen', 'Installare e verificare le dipendenze delle applicazioni', 'Instalar y verificar las dependencias de las aplicaciones'),
    'Copy resources and write the setup report':('Copier les ressources et écrire le rapport d’installation', 'Ressourcen kopieren und Installationsbericht schreiben', 'Copiare le risorse e scrivere il rapporto di installazione', 'Copiar recursos y escribir el informe de instalación'),
    'setup cancelled':('installation annulée', 'Installation abgebrochen', 'installazione annullata', 'instalación cancelada'),
}
def paths_tr(message,**values):
    language=paths_language()
    translations=PATHS_TRANSLATIONS.get(message)
    if translations and language!="en":
        message=translations[("fr","de","it","es").index(language)]
    return message.format(**values) if values else message
def paths_root():
    return Path(__file__).resolve().parent.parent
def paths_relative(path):
    value=os.fspath(path)
    if os.name == "nt":
        value=value.replace("\\\\", "\\")
    elif ntpath.isabs(value) and not value.startswith("/"):
        return "external/" + (ntpath.basename(value.rstrip("\\/")) or ".")
    try:
        return os.path.relpath(value,start=paths_root()).replace(os.sep, "/")
    except ValueError:
        return "external/" + (ntpath.basename(value.rstrip("\\/")) or ".")
def paths_pattern():
    root=str(paths_root())
    roots={root,root.replace("\\", "/"),root.replace("\\", "\\\\")}
    prefix= "|".join(re.escape(item) for item in sorted(roots,key=len,reverse=True))
    start= r"(?:[A-Za-z]:[\\/]|\\\\|/)"
    tail= r"[^\s'\"><|,;()\[\]{}]*"
    quoted = rf"(?P<quote>['\"])(?P<quoted>{start}(?:(?!(?P=quote))[^\r\n])*)(?P=quote)"
    url= r"(?P<url>(?:[A-Za-z][A-Za-z0-9+.-]*://|qrc:/)[^\s'\"><]+)"
    bare = rf"(?P<bare>(?:{prefix})(?=[\\/]|$|[\s'\"]){tail}|{start}{tail})"
    return re.compile(
        rf"(?<![\w./\\+<>=-])(?:{url}|{quoted}|{bare})",
        re.IGNORECASE if os.name == "nt" else 0,
    )
def paths_text(message):
    def replace(match):
        url=match.group("url")
        if url is not None:
            if not url.lower().startswith("file://"):
                return url
            try:
                parts=urlsplit(url)
                value=unquote(parts.path)
                if parts.netloc and parts.netloc.lower() != "localhost":
                    value= "//" + parts.netloc + value
                if re.match(r"^/[A-Za-z]:/",value):
                    value=value[1:]
                return paths_relative(value)
            except ValueError:
                return "external/file"
        value=match.group("quoted") or match.group("bare")
        if value in ("/", "//", "\\") and match.group("quote") is None:
            return value
        suffix= ""
        if match.group("quote") is None:
            end=re.search(r"(?::\d+){1,2}:?$|[.!?:]+$",value)
            if end and end.start() > 0:
                suffix=end.group()
                value=value[:end.start()]
        quote=match.group("quote") or ""
        return quote + paths_relative(value) + suffix + quote
    return paths_pattern().sub(replace,str(message))
def paths_error(error):
    if isinstance(error,subprocess.CalledProcessError):
        return paths_tr("command exited with status {code}",code=error.returncode)
    return paths_text(error)
def paths_run(command,*,app_logs=False,**options):
    if app_logs:
        options["stdout"]=subprocess.PIPE
    show_output=True
    if app_logs:
        config=paths_root() / "src" / "init.py"
        if config.is_file():
            show_output=bool(runpy.run_path(str(config)).get("LOG_ENABLED",True))
    with subprocess.Popen(
        command,
        stderr=subprocess.STDOUT if app_logs else subprocess.PIPE,
        text=True,
        errors="replace",
        bufsize=1,
        **options,
    ) as process:
        stream=process.stdout if app_logs else process.stderr
        for line in stream:
            if show_output:
                sys.stderr.write(paths_text(line))
                sys.stderr.flush()
        code=process.wait()
    if code != 0:
        raise subprocess.CalledProcessError(code,command)
    return code
