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
    // <scroll>true</scroll>: text wider than the label runs right to left (Kodi's CScrollInfo: 60 px a second,
    // the text, the suffix and the text again, a pause of about a second each time round)
    property bool scroll: false
    property real scrollSpeed: 40           // <scrollspeed>, skin units a second (720p: 1.5 px here); Kodi's default 60 px
    property string scrollSuffix: " | "
    // a textbox's <autoscroll time delay repeat>: after `delay` ms it moves up a line every `time` ms until the
    // last line shows, waits `repeat` ms and starts again from the top
    property bool autoscroll: false
    property int scrollTime: 3000
    property int scrollDelay: 4000
    property int scrollRepeat: 5000
    property real scrollOffset: 0
    readonly property bool scrolling: scroll && !wrap && visible && main.implicitWidth > width + 0.5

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
        x: 1; y: textBox.y + 1; width: main.width; height: main.height
        visible: label.shadow.a > 0 && !label.scrolling
        text: main.text; color: label.shadow; font: main.font
        horizontalAlignment: main.horizontalAlignment; verticalAlignment: Text.AlignTop
        elide: main.elide; wrapMode: main.wrapMode; clip: main.clip
        lineHeightMode: main.lineHeightMode; lineHeight: main.lineHeight
        maximumLineCount: main.maximumLineCount; renderType: main.renderType
    }
    // the text's box: where Kodi's label starts, clipped for a textbox. A scrolling textbox's text slides up inside
    // it: moved, not laid out again each frame (2026-12-13, "stiff" on Channel 99: its curve-drawn text was made
    // again for every line on every frame)
    Item {
        id: textBox
        y: label.lineBaseline - qtMetrics.ascent        // Qt's baseline onto Kodi's
        width: label.width
        height: label.wrap ? Math.max(0, label.height - y) : main.implicitHeight
        clip: label.wrap
    Text {
        id: main
        // Crisp outlines, as Kodi's FreeType glyphs: Qt Quick's default ("distance field") text rounds off
        // Bebas Neue's corners at these sizes on a graphics card and looked hand-drawn. Curves stay sharp
        // at any size and when the screen is scaled.
        renderType: Text.CurveRendering
        x: 0
        y: label.autoscroll ? -label.scrollOffset : 0
        width: label.width
        height: label.autoscroll ? implicitHeight : textBox.height
        color: label.color
        font.family: label.family
        font.pixelSize: Math.round(label.px)
        horizontalAlignment: label.align
        verticalAlignment: Text.AlignTop
        elide: label.wrap ? Text.ElideNone : Text.ElideRight
        wrapMode: label.wrap ? Text.WordWrap : Text.NoWrap
        clip: label.wrap && !label.autoscroll
        lineHeightMode: label.wrap ? Text.FixedHeight : Text.ProportionalHeight
        lineHeight: label.wrap ? label.lineStep : 1.0
        maximumLineCount: label.wrap ? (label.autoscroll ? 100000 : Math.max(1, Math.floor(label.height / label.lineStep))) : 1
        visible: !label.scrolling
    }
    }

    // the marquee, clipped as Kodi clips scrolling text (CGUIFont::ClippedRegionIsEmpty): to the label's width, and
    // up and down from the text's top for a line and a cell, not to the label's box (a big font in a short label
    // isn't cut off)
    Item {
        id: marqueeBox
        visible: label.scrolling
        y: label.lineBaseline - label.ascent
        width: label.width; height: label.lineStep + label.cell
        clip: true
        Text {
            id: marquee
            property real offset: 0
            x: -offset; y: textBox.y - marqueeBox.y
            text: label.text + label.scrollSuffix + label.text
            color: label.color; font: main.font; renderType: main.renderType
        }
        SequentialAnimation {
            running: label.scrolling
            loops: Animation.Infinite
            onRunningChanged: if (!running) marquee.offset = 0
            PropertyAction { target: marquee; property: "offset"; value: 0 }
            PauseAnimation { duration: 1000 }
            NumberAnimation {
                target: marquee; property: "offset"; from: 0; to: loop.advanceWidth
                duration: loop.advanceWidth / (label.scrollSpeed * 1.5) * 1000
            }
        }
        TextMetrics { id: loop; font: main.font; text: label.text + label.scrollSuffix }
    }

    // the textbox's scrolling
    readonly property int lineCount: main.lineCount
    readonly property int shownLines: Math.max(1, Math.floor(label.height / label.lineStep))
    readonly property real lastOffset: Math.max(0, (lineCount - shownLines) * lineStep)
    onTextChanged: { scrollOffset = 0; if (autoscrolling.running) autoscrolling.restart() }
    SequentialAnimation {
        id: autoscrolling
        running: label.autoscroll && label.wrap && label.visible && label.lastOffset > 0
        loops: Animation.Infinite
        onRunningChanged: if (!running) label.scrollOffset = 0
        PropertyAction { target: label; property: "scrollOffset"; value: 0 }
        PauseAnimation { duration: label.scrollDelay }
        NumberAnimation {
            target: label; property: "scrollOffset"; from: 0; to: label.lastOffset
            duration: Math.max(1, label.lastOffset / label.lineStep * label.scrollTime)
        }
        PauseAnimation { duration: label.scrollRepeat }
    }
}
