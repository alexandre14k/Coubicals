# User profile

Coubicals stores its application preferences in an XML file under the current operating-system user's home directory.

## Location

- Linux and macOS: `~/.config/coubicals/profile.xml`
- Windows: `%USERPROFILE%\.config\coubicals\profile.xml`

The paths refer to the current user's home directory. Coubicals creates the directory and profile on startup as needed. On first startup, it copies the most recent previous project profile, or the older Thunder profile if needed. The original profiles are kept unchanged.

## Stored preferences

The profile can contain:

- Language, theme, wallpaper and wallpaper mode.
- Interface and fixed-width fonts, cursor and icon sizes.
- Desktop icon positions.
- File-manager favourites and extension-to-application associations.
- Browser favourites and privacy preferences.
- Weather location and refresh settings.
- Window animations, notification preferences and recording settings.
- IDE editor and terminal styles.

The profile is a preferences file, not a backup of documents or an encrypted credential vault. The browser uses a memory-only profile for its web cache and cookies, although bookmarks and browser preferences are stored in the Coubicals configuration.

## Backup and reset

1. Close Coubicals before editing or copying the profile.
2. Keep a backup of `profile.xml` in a private location. Back up your documents and the project Trash separately when needed.
3. To reset preferences, rename the profile to a backup filename and restart Coubicals. A new profile is created with defaults once the initial migration has been recorded.
4. To restore a backup, close Coubicals and restore it to the original filename.

If the XML cannot be parsed, Coubicals attempts to move it to `profile.xml.bak` and use defaults. Review or back up this file before repeating recovery.

Do not publish your own profile with a source release. It may contain private paths, favourites and location preferences. The developer metadata in `me.py` is separate from the user profile.

See [Precautions](precautions.md) for privacy and file-handling notes.
