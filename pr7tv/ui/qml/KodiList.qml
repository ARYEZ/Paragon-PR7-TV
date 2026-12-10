// A Kodi list control's rows: only those on screen are made (Kodi draws only the rows it shows), and they are
// kept while the rows are the same. `source` is the view's list, handed over on every redraw (a new array each
// time); the rows are only replaced when what's in them changed. Rebuilding every row of a big folder on each
// redraw made scrolling a thousand-movie folder lag and jump (the owner, 2026-12-10).
// `offset`: the list's first row shown; the list slides there in `duration` ms, as the skin's scroll time.
import QtQuick

ListView {
    id: list
    property var source: []
    property var rows: []
    property int offset: 0
    property int rowHeight: 51
    property int duration: 250
    property int easing: Easing.OutQuad

    interactive: false
    clip: true
    model: rows
    cacheBuffer: rowHeight * 2
    boundsBehavior: Flickable.StopAtBounds

    function place(animated) {
        var to = list.rowHeight * list.offset
        if (animated && list.duration > 0) {
            mover.to = to
            mover.restart()
        } else {
            mover.stop()
            list.contentY = to
        }
    }
    onSourceChanged: {
        var fresh = list.source || []
        if (fresh.length !== list.rows.length || JSON.stringify(fresh) !== JSON.stringify(list.rows))
            list.rows = fresh
    }
    onOffsetChanged: list.place(true)
    onModelChanged: Qt.callLater(list.place, false)
    Component.onCompleted: list.place(false)

    NumberAnimation { id: mover; target: list; property: "contentY"; duration: list.duration; easing.type: list.easing }
}
