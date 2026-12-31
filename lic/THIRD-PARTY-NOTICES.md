# Third-party notices

Coubicals' original code is intended to use BSD-3-Clause. Third-party components remain
under their respective licenses. This inventory covers the direct Python
dependencies identified in the project setup; it is not a complete audit
of a binary distribution or of third-party artwork.

| Component | Purpose | Upstream license | Project |
| --- | --- | --- | --- |
| PyQt6 | GUI and multimedia | GPL-3.0 or commercial | https://www.riverbankcomputing.com/software/pyqt/ |
| PyQt6-WebEngine | Web browser bindings | GPL-3.0 or commercial | https://www.riverbankcomputing.com/software/pyqtwebengine/intro |
| Qt WebEngine / Chromium | Browser engine | Qt-specific and Chromium third-party terms | https://doc.qt.io/qt-6/qtwebengine-licensing.html |
| PyMuPDF / MuPDF | PDF rendering and page editing | AGPL-3.0 or commercial | https://pymupdf.io/licensing |
| Qt | Framework used by PyQt6 | LGPL-3.0, GPL or commercial; module-dependent | https://www.qt.io/licensing/ |
| pyte | Terminal emulation | LGPL-3.0 | https://github.com/selectel/pyte |
| pycaw | Windows audio volume | MIT | https://github.com/AndreMiras/pycaw |
| pywinpty | Windows terminal sessions | MIT | https://github.com/andfoy/pywinpty |
| py7zr | 7z archive support | LGPL-2.1-or-later; check version-specific notices | https://pypi.org/project/py7zr/ |
| pyzipper | ZIP AES archives | MIT; retain upstream notices | https://pypi.org/project/pyzipper/ |
| FFmpeg | Qt Multimedia codec backend | Build-dependent LGPL/GPL and other terms | https://ffmpeg.org/legal.html |

## License texts

- [BSD 3-Clause](../LICENSE) — original Coubicals code.
- [GNU AGPL v3](extra/AGPL-3.0.txt) — AGPL option for PyMuPDF/MuPDF.
- PyMuPDF and MuPDF are maintained by Artifex Software, Inc. Retain the
  upstream version-specific notices, COPYING and source availability information
  if bundling the libraries. See https://pymupdf.io/licensing.
- [GNU GPL v3](extra/GPL-3.0.txt) — GPL components; also accompanies LGPL v3.
- [GNU LGPL v3](extra/LGPL-3.0.txt) — LGPL components.
- [pycaw MIT notice](extra/pycaw-MIT.txt).
- [pywinpty MIT notice](extra/pywinpty-MIT.txt).

PyWinpty's upstream README also credits the Spyder Project Contributors
(2017–2022) and Edgar Andrés Margffoy Tuay (2022 onward).

## Qt WebEngine and Chromium

The browser uses PyQt6-WebEngine, whose open-source option is GPL v3.
The underlying Qt WebEngine includes Chromium and numerous third-party
components subject to separate licenses. If redistributing browser binaries,
include the exact version's Qt WebEngine and Chromium notices, licenses and
applicable source availability information. See the upstream licensing page:
https://doc.qt.io/qt-6/qtwebengine-licensing.html.

## Redistribution

The source export does not bundle an installed Python interpreter, Python
wheels, Qt binaries or system commands. If distributing those components,
retain their exact version-specific notices, source availability
information and other applicable requirements. Check transitive packages
(such as PyQt6-sip and Windows-specific dependencies), Qt modules and
multimedia codecs, including FFmpeg if bundled.

Coubicals uses standard icons from the installed Qt/system theme and draws
its own application mark in code. The source export excludes standalone
artwork, cursor/icon themes, fonts and other recognized resource assets.
Third-party resources are obtained with their licensed upstream packages
or supplied locally by the user; they are not relicensed by Coubicals.
If separately redistributing artwork, verify and comply with the applicable
license and attribution requirements.

None of these third-party projects is being relicensed by Coubicals.

## Installed dependencies and external services

Setup generates `out/res/THIRD-PARTY-INSTALLED.md` from the exact environment's
package metadata, including direct and transitive Python dependencies. These
are package authors' declarations, not a substitute for their actual license
texts or a review of bundled native libraries. The source export does not
include that environment. Consult the license material shipped with each
installed distribution and the upstream project for its exact version.

Weather uses Open-Meteo and its upstream data providers. Data-service terms
and attribution are separate from the license of Coubicals source code. See
https://open-meteo.com/en/terms and https://open-meteo.com/en/docs.

The rights holder must be confirmed before a public release. The project's
BSD-3-Clause notice does not replace the terms governing a combined
distribution with GPL and AGPL components.
