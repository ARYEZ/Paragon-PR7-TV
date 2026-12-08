// A Kodi label (or textbox, with wrap: true), placed as Kodi 17 places it.
//
// x / y / width / height are the control's rectangle as Kodi works it out from the window XML (a label
// with no height reaches the bottom of its group). Sizes: Paragon's fonts are skin.paragon's (a 720p
// skin) and Kodi sizes fonts for the skin, not the window, so FontSize_N is 1.5 * N in these 1920x1080
// windows: pass `font: N`. Up and down (GUILabel.cpp, GUIFontTTF.cpp): a line's "cell" is the font's
// ascender to descender at that size, rounded outwards; its baseline is that ascender below the line's
// top, and the line's top is the rectangle's top (aligny top) or the cell centred in it (aligny center).
// Lines of a textbox are FreeType's line height apart (the font's ascender - descender + line gap,
// rounded to whole pixels), and only whole lines show (Kodi's items per page). `kodiFont` (set by the
// app from the font file: fonts.py) gives the ascender, descender, line height and units per em.
import QtQuick

Item {
    id: label
    property alias text: main.text
    readonly property real textWidth: main.implicitWidth   // a width="auto" label's width
    property real font: 26                 // FontSize_N
    property string family: "Bebas Neue"
    property color color: "white"
    property color shadow: "transparent"   // Kodi draws no shadow unless the XML gives a shadowcolor
    property int align: Text.AlignLeft
    property int valign: Text.AlignTop     // Kodi's default aligny
    property bool wrap: false

    readonly property var metrics: (typeof kodiFont !== "undefined" && kodiFont) ? kodiFont
                                   : ({ upm: 1000, ascender: 912, descender: -300, height: 1200 })
    readonly property real px: font * 1.5
    readonly property int ascent: Math.round(metrics.ascender * px / metrics.upm + 0.5)
    readonly property int descent: Math.round(metrics.descender * px / metrics.upm - 0.5)
    readonly property int cell: ascent - descent
    readonly property int lineStep: Math.round((metrics.height || (metrics.ascender - metrics.descender)) * px / metrics.upm)
    readonly property real lineBaseline: (valign === Text.AlignVCenter ? (height - cell) / 2 : 0) + ascent

    FontMetrics { id: qtMetrics; font: main.font }

    Text {
        x: 1; y: main.y + 1; width: main.width; height: main.height
        visible: label.shadow.a > 0
        text: main.text; color: label.shadow; font: main.font
        horizontalAlignment: main.horizontalAlignment; verticalAlignment: Text.AlignTop
        elide: main.elide; wrapMode: main.wrapMode; clip: main.clip
        lineHeightMode: main.lineHeightMode; lineHeight: main.lineHeight
        maximumLineCount: main.maximumLineCount; renderType: main.renderType
    }
    Text {
        id: main
        // Crisp outlines, as Kodi's FreeType glyphs: Qt Quick's default ("distance field") text rounds off
        // Bebas Neue's corners at these sizes on a graphics card and looked hand-drawn. Curves stay sharp
        // at any size and when the screen is scaled.
        renderType: Text.CurveRendering
        x: 0
        y: label.lineBaseline - qtMetrics.ascent        // Qt's baseline onto Kodi's
        width: label.width
        height: label.wrap ? Math.max(0, label.height - y) : implicitHeight
        color: label.color
        font.family: label.family
        font.pixelSize: Math.round(label.px)
        horizontalAlignment: label.align
        verticalAlignment: Text.AlignTop
        elide: label.wrap ? Text.ElideNone : Text.ElideRight
        wrapMode: label.wrap ? Text.WordWrap : Text.NoWrap
        clip: label.wrap
        lineHeightMode: label.wrap ? Text.FixedHeight : Text.ProportionalHeight
        lineHeight: label.wrap ? label.lineStep : 1.0
        maximumLineCount: label.wrap ? Math.max(1, Math.floor(label.height / label.lineStep)) : 1
    }
}
