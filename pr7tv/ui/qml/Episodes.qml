// A show's seasons and episodes: Paragon TV's script.paragontv.SeasonBrowserWindow.xml and, over it,
// script.paragontv.EpisodeListWindow.xml, at their 1920x1080 positions. They only draw; EpisodeBrowser
// (episodes.py) decides what, as `view`. Labels with a height but no aligny are centred: the Paragon skin's
// default label (aligny center) fills in what they leave out. Rows are 80 apart; the lists scroll
// (seasons 0.3 s, cubic out; episodes 0.2 s) and clip to their 250 px.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080
    visible: !!view.open

    property var view: ({ open: false })
    property string media: ""
    property string fontFamily: "Bebas Neue"

    function file(path) { return path ? "file://" + path : "" }
    function art(name) { return root.media ? root.media + name : "" }

    component Label: KodiLabel { family: root.fontFamily }

    // a row's background: buttons/MenuItemNF.png at 77 alpha, or buttons/focus.png when focused
    component RowBack: BorderImage {
        property bool focused: false
        y: 5; width: 800; height: 70
        border { left: 10; right: 10; top: 10; bottom: 10 }
        source: root.art(focused ? "buttons/focus.png" : "buttons/MenuItemNF.png")
        opacity: focused ? 1 : 0x77 / 255
    }

    // ---- the seasons --------------------------------------------------------------------------
    Rectangle {
        anchors.fill: parent
        color: "black"                                    // <backgroundcolor>0xFF000000</backgroundcolor>
        Image { anchors.fill: parent; source: root.art("FILE MANAGER BG.png") }
        Label {
            x: 0; y: 300; width: 1000; height: 70; font: 70; align: Text.AlignHCenter; valign: Text.AlignVCenter
            text: root.view.title || ""
        }
        Image {
            x: 978; y: 297; width: 890; height: 470
            fillMode: Image.PreserveAspectFit
            source: root.file(root.view.landscape)
        }
        Item {
            x: 60; y: 400; width: 800; height: 250
            clip: true
            Item {
                y: -80 * (root.view.season_offset || 0)
                Behavior on y { NumberAnimation { duration: 300; easing.type: Easing.OutCubic } }
                Repeater {
                    model: root.view.seasons || []
                    Item {
                        y: 80 * index
                        property bool focused: index === (root.view.season_offset || 0) + (root.view.season_cursor || 0)
                        RowBack { focused: parent.focused }
                        Label {
                            x: 40; y: 5; width: 350; height: 70; font: 36; valign: Text.AlignVCenter
                            color: parent.focused ? "black" : "#aaffffff"; text: modelData.label
                        }
                        Label {
                            x: 400; y: 5; width: 350; height: 70; font: 36; align: Text.AlignRight; valign: Text.AlignVCenter
                            color: parent.focused ? "black" : "#aaffffff"; text: modelData.label2
                        }
                    }
                }
            }
        }
    }

    // ---- the episodes, over the seasons ---------------------------------------------------------
    Rectangle {
        anchors.fill: parent
        color: "black"
        visible: root.view.window === "episodes"
        Image { anchors.fill: parent; source: root.art("FILE MANAGER BG.png") }
        Label {
            x: 0; y: 310; width: 1000; height: 70; font: 50; align: Text.AlignHCenter; valign: Text.AlignVCenter
            text: root.view.heading || ""
        }
        Item {
            x: 100; y: 410; width: 800; height: 250
            clip: true
            Item {
                y: -80 * (root.view.episode_offset || 0)
                Behavior on y { NumberAnimation { duration: 200 } }
                Repeater {
                    model: root.view.episodes || []
                    Item {
                        y: 80 * index
                        property bool focused: index === (root.view.episode_offset || 0) + (root.view.episode_cursor || 0)
                        RowBack { focused: parent.focused }
                        Label {
                            x: 40; y: 5; width: 350; height: 70; font: 36; valign: Text.AlignVCenter
                            color: parent.focused ? "black" : "#aaffffff"; text: modelData.year
                        }
                        Label {
                            x: 150; y: 5; width: 600; height: 70; font: 36; valign: Text.AlignVCenter
                            color: parent.focused ? "black" : "#ccffffff"; text: modelData.label
                        }
                        // the quality icon (special://skin/media/logos/bluray.png) isn't in the skin: nothing
                    }
                }
            }
        }
        // the focused episode's thumbnail (filling and cropping), faded.png over it, and its plot
        Image {
            x: 1005; y: 297; width: 835; height: 465
            fillMode: Image.PreserveAspectCrop; clip: true
            source: root.file(root.view.thumb)
        }
        Image {
            x: 1005; y: 297; width: 835; height: 465
            fillMode: Image.PreserveAspectCrop; clip: true
            source: root.art("faded.png")
        }
        Label {
            x: 1015; y: 307; width: 825; height: 435; font: 22; color: "#ccffffff"; wrap: true
            text: root.view.plot || ""
        }
    }
}
