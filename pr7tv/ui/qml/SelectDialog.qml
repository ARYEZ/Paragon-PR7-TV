// Kodi's select dialog as skin.paragon draws it (720p DialogSelect.xml, the DialogSelect include: a 1280x720
// window, here scaled to 1920x1080). It only draws; Select (select.py) decides what, as `view`.
// The heading has no height: the skin's default label gives it 30. Rows are 51 apart; the list scrolls
// in 0.25 s (quadratic, out) and clips to its 185 px, so a fourth row peeks out at the bottom.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080
    visible: !!view.open || background.opacity > 0

    property var view: ({ open: false })
    property var rows: []              // the list's labels: set only when they change (app.py)
    property string media: ""
    property string fontFamily: "Bebas Neue"

    function art(name) { return root.media ? root.media + name : "" }

    component Label: KodiLabel { family: root.fontFamily }

    Item {
        width: 1280; height: 720
        transformOrigin: Item.TopLeft
        scale: 1.5

        // BackgroundTransition: fades in over 0.4 s, out over 0.2 s
        Image {
            id: background
            anchors.fill: parent
            // BackgroundItems33: TRANSIT SLOT BG.png while Paragon Transit is on screen, as skin.paragon draws it
            source: root.art(root.view.transit ? "TRANSIT SLOT BG.png" : "SETTINGS BG.png")
            opacity: 0
        }

        // DialogAnimation: fades in over 0.3 s zooming from 98 % about (640, 360), out over 0.2 s to 102 %
        Item {
            id: content
            anchors.fill: parent
            opacity: 0

            Label {
                x: 60; y: 205; width: 580; height: 30; font: 70 / 1.5; scroll: true; scrollSpeed: 20
                align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.view.heading || ""
            }

            // Dialog().multiselect's OK (button 5, in group 10000)
            Item {
                x: 870; y: 628; width: 165; height: 50
                visible: !!root.view.multi
                BorderImage {
                    anchors.fill: parent; visible: !!root.view.on_button
                    border { left: 30; right: 30 }
                    source: root.art("pstvButtonFocus.png")
                }
                Label {
                    width: 165; height: 50; font: 32 / 1.5; align: Text.AlignHCenter; valign: Text.AlignVCenter
                    color: root.view.on_button ? "black" : "#77ffffff"; text: "OK"
                }
            }

            // which way the focus last went (Kodi's Container.OnNext / OnPrevious): down, or round from the last row
            // to the first, is next; up, or round from the first to the last, is previous
            property int selected: (root.view.offset || 0) + (root.view.cursor || 0)
            property int lastSelected: 0
            property int moveDir: 1
            onSelectedChanged: {
                var step = selected - lastSelected
                moveDir = Math.abs(step) > 1 ? (step > 0 ? -1 : 1) : (step >= 0 ? 1 : -1)
                lastSelected = selected
            }

            KodiList {
                id: rows
                x: 100; y: 270; width: 553; height: 185
                source: root.rows || []
                offset: root.view.offset || 0
                rowHeight: 51; duration: 250; easing: Easing.OutQuad
                delegate: Item {
                            id: row
                            width: 450; height: 51
                            property bool focused: index === (root.view.offset || 0) + (root.view.cursor || 0)
                            // ListFocusAnimation (IncludesAnimations.xml, the first of its name, the one Kodi keeps):
                            // the focus picture comes in 30 from where the focus came from, fading up from 20 %,
                            // 250 ms with a little overshoot ("back")
                            onFocusedChanged: if (focused) focusIn.restart()
                            ParallelAnimation {
                                id: focusIn
                                NumberAnimation { target: focusImage; property: "y"; from: -30 * content.moveDir; to: 0
                                                  duration: 250; easing.type: Easing.OutBack }
                                NumberAnimation { target: focusImage; property: "opacity"; from: 0.2; to: 1
                                                  duration: 250; easing.type: Easing.OutBack }
                            }
                            BorderImage {
                                width: 450; height: 40; visible: !parent.focused
                                border { left: 30; right: 30 }
                                source: root.art("buttons/catbullet_nofo.png")
                            }
                            Label {
                                x: 30; width: 407; height: 40; font: 30 / 1.5; shadow: "#77000000"
                                valign: Text.AlignVCenter; text: modelData; visible: !parent.focused
                            }
                            BorderImage {     // <visible>Control.HasFocus(3)</visible>: not while OK has it
                                id: focusImage
                                width: 450; height: 47; visible: parent.focused && root.view.list_focused !== false
                                border { left: 20; right: 20 }
                                source: root.art("buttons/focus.png")
                            }
                            Label {
                                x: 30; width: 407; height: 45; font: 30 / 1.5; color: "black"; scroll: true
                                valign: Text.AlignVCenter; text: modelData; visible: parent.focused
                            }
                        }
            }
        }
    }

    states: State {
        name: "open"; when: !!root.view.open
        PropertyChanges { target: background; opacity: 1 }
        PropertyChanges { target: content; opacity: 1 }
    }
    transitions: [
        Transition {
            to: "open"
            NumberAnimation { target: background; property: "opacity"; duration: 400; easing.type: Easing.OutCubic }
            NumberAnimation { target: content; property: "opacity"; duration: 300; easing.type: Easing.OutCubic }
            NumberAnimation { target: content; property: "scale"; from: 0.98; to: 1; duration: 300; easing.type: Easing.OutCubic }
        },
        Transition {
            from: "open"
            NumberAnimation { targets: [background, content]; property: "opacity"; duration: 200; easing.type: Easing.InCubic }
            SequentialAnimation {
                NumberAnimation { target: content; property: "scale"; from: 1; to: 1.02; duration: 200; easing.type: Easing.InCubic }
                PropertyAction { target: content; property: "scale"; value: 1 }
            }
        }
    ]
}
