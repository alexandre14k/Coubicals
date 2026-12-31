def editor_palette(background,foreground,selection,selected,line,gutter,
                   muted,guide,keyword,string,comment,number,name):
    return dict(background=background,foreground=foreground,selection=selection,
                selected=selected,line=line,gutter=gutter,muted=muted,guide=guide,
                syntax=dict(keyword=keyword,string=string,comment=comment,
                            number=number,name=name))
EDITOR_STYLES={
    "Contrast Dark":editor_palette(
        "#272822", "#f8f8f2", "#ffe66d", "#202020", "#383930", "#30312b",
        "#a6a28c", "#77796d", "#f92672", "#e6db74", "#a6a28c", "#ae81ff", "#a6e22e"),
    "Slate Dark":editor_palette(
        "#2e3436", "#eeeeec", "#517795", "#ffffff", "#393f41", "#252a2c",
        "#a4aaa8", "#687477", "#729fcf", "#adcc77", "#a4aaa8", "#c4a0d4", "#8ae234"),
    "Classic Light":editor_palette(
        "#ffffff", "#202020", "#b8d8fa", "#171717", "#eef4fa", "#eeeeec",
        "#686868", "#b9bec5", "#0000a0", "#a31515", "#567b43", "#b34e00", "#79509b"),
    "Traditional Light":editor_palette(
        "#ffffff", "#202020", "#cadcf0", "#181818", "#f2f4e8", "#e9e9e9",
        "#707070", "#b8b8b8", "#000080", "#008000", "#777777", "#a00000", "#804000"),
    "Developer Light":editor_palette(
        "#ffffff", "#252525", "#b9d7f0", "#202020", "#e8f2ff", "#f0f0f0",
        "#777777", "#bec5ce", "#7f0055", "#2a00ff", "#3f7f5f", "#875b00", "#006699"),
}
ANSI_NAMES=("black", "red", "green", "brown", "blue", "magenta", "cyan", "white")
def terminal_palette(background,foreground,selection,selected,colors):
    names=ANSI_NAMES + tuple("bright" + name for name in ANSI_NAMES)
    return dict(background=background,foreground=foreground,selection=selection,
                selected=selected,ansi=dict(zip(names,colors.split())))
TERMINAL_STYLES={
    "Standard Dark":terminal_palette("#000000", "#d3d7cf", "#4b647b", "#ffffff",
        "#000000 #cc0000 #4e9a06 #c4a000 #3465a4 #75507b #06989a #d3d7cf "
        "#555753 #ef2929 #8ae234 #fce94f #729fcf #ad7fa8 #34e2e2 #eeeeec"),
    "Standard Light":terminal_palette("#ffffff", "#555753", "#c5d6e6", "#202020",
        "#000000 #cc0000 #4e9a06 #c4a000 #3465a4 #75507b #06989a #d3d7cf "
        "#555753 #ef2929 #8ae234 #fce94f #729fcf #ad7fa8 #34e2e2 #eeeeec"),
    "Soft Dark":terminal_palette("#282c34", "#dcdfe4", "#4f596b", "#ffffff",
        "#282c34 #e06c75 #98c379 #e5c07b #61afef #c678dd #56b6c2 #dcdfe4 "
        "#5a6374 #e06c75 #98c379 #e5c07b #61afef #c678dd #56b6c2 #ffffff"),
    "Soft Light":terminal_palette("#fafafa", "#383a42", "#d5d9e2", "#252525",
        "#383a42 #e45649 #50a14f #c18401 #0184bc #a626a4 #0997b3 #fafafa "
        "#696c77 #e45649 #50a14f #c18401 #0184bc #a626a4 #0997b3 #ffffff"),
    "Console Dark":terminal_palette("#0c0c0c", "#cccccc", "#465970", "#ffffff",
        "#0c0c0c #c50f1f #13a10e #c19c00 #0037da #881798 #3a96dd #cccccc "
        "#767676 #e74856 #16c60c #f9f1a5 #3b78ff #b4009e #61d6d6 #f2f2f2"),
}
LEGACY_STYLE_NAMES={
    'Oblivion': 'Slate Dark',
    'Tango Dark': 'Standard Dark',
    'Tango Light': 'Standard Light',
    'One Half Dark': 'Soft Dark',
    'One Half Light': 'Soft Light',
    'Oblivion Monokai': 'Contrast Dark',
    'Gedit Classic': 'Classic Light',
    'Geany Classic': 'Traditional Light',
    'Eclipse': 'Developer Light',
    'Campbell': 'Console Dark',
}
def style_name(styles,value):
    value=LEGACY_STYLE_NAMES.get(value,value)
    return value if value in styles else next(iter(styles))
def text_stylesheet(style):
    return ("QPlainTextEdit { background: " + style["background"] +
            "; color: " + style["foreground"] +
            "; selection-background-color: " + style["selection"] +
            "; selection-color: " + style["selected"] + "; }")
