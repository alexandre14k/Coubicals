"""Default startup options; saved font preferences take priority."""
import sys
UI_FONT_FAMILY= "Sans Serif"
UI_FONT_SIZE=14
CONSOLE_FONT_FAMILY= "Consolas" if sys.platform == "win32" else "Monospace"
CONSOLE_FONT_SIZE=14
LOG_ENABLED=True
LOG_FFMPEG_INFO=False
LOG_QT_FFMPEG_DISCONNECT=False
MEDIA_HARDWARE_ACCELERATION=False
