// The TV overlay: what's drawn over the picture. A port of Paragon TV's
// script.paragontv.TVOverlay.xml (1920x1080 coordinates, scaled to the screen).
// It only draws; ScreenState (state.py) decides what, as `view`.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080

    property var view: ({ on: false })
    property string media: ""          // file URL of pr7tv/ui/media/, ending in /
    property string fontFamily: "Bebas Neue"

    function file(path) { return path ? "file://" + path : "" }
    function art(name) { return root.media ? root.media + name : "" }

    // Kodi's labels (KodiLabel.qml): `font` is the FontSize_ number from Paragon's window.
    component Label: KodiLabel { family: root.fontFamily }

    // ---- music channels: Paragon's full-screen music screen ------------------------------
    Item {
        anchors.fill: parent
        visible: !!(root.view.on && root.view.music)
        Rectangle { anchors.fill: parent; color: "black" }
        Image {
            y: 162; width: 1920; height: 1080
            fillMode: Image.PreserveAspectCrop
            source: root.view.music ? (root.file(root.view.music.fanart) || root.art("fanart.jpg")) : ""
            opacity: 0.55
        }
        Image { anchors.fill: parent; source: root.art("MUSIC VIZ BG.png") }
        Label {   // time left: a black copy behind, as Paragon's
            x: -46; y: 660; width: 690; height: 180; font: 115; color: "black"; shadow: "#55000000"
            align: Text.AlignHCenter; text: root.view.music ? root.view.music.time_left : ""
        }
        Label {
            x: -40; y: 655; width: 690; height: 180; font: 115; shadow: "#55000000"
            align: Text.AlignHCenter; text: root.view.music ? root.view.music.time_left : ""
        }
        Label { x: 590; y: 728; width: 1290; height: 45; font: 90; text: root.view.music ? root.view.music.title : "" }
        Label {
            x: 592; y: 818; width: 1290; height: 45; font: 60; color: "#99ffffff"; shadow: "#55000000"
            text: root.view.music ? root.view.music.artist : ""
        }
    }

    // ---- the channel bug: the logo, faint, bottom right ---------------------------------------
    Image {
        x: 1920 - 240; y: 1080 - 200; width: 235; height: 235
        fillMode: Image.PreserveAspectFit
        source: root.view.on ? root.file(root.view.bug) : ""
        opacity: 0.1          // Paragon's bug image is 40 % opaque, drawn at 25 %
        visible: source != ""
    }

    // ---- the info bar, with the channel number ----------------------------------------------
    Item {
        anchors.fill: parent
        visible: !!(root.view.on && root.view.info)
        Image { anchors.fill: parent; source: root.art("PARAGON MAIN OVERLAY BG.png") }
        Image {
            x: 1610; y: 20; width: 275; height: 155
            fillMode: Image.PreserveAspectFit
            source: root.view.on ? root.file(root.view.logo) : ""
            opacity: 0.5
        }
        Label {   // the channel number: black behind, white in front
            x: 1579; y: 34; width: 230; height: 120; font: 120; color: "black"; shadow: "transparent"
            align: Text.AlignHCenter; text: root.view.label || ""
        }
        Label {
            x: 1582; y: 30; width: 230; height: 120; font: 120; shadow: "transparent"
            align: Text.AlignHCenter; text: root.view.label || ""
        }
        // Where Paragon drew these isn't in its window file; placed in the bar for now.
        Label { x: 40; y: 30; width: 400; height: 44; font: 26; color: "#ffb36b"; text: root.view.status || "" }
        Label { x: 440; y: 26; width: 1130; height: 52; font: 35; text: root.view.title || "" }
        Label { x: 40; y: 84; width: 1530; height: 40; font: 24; color: "#ddffffff"; text: root.view.episode || "" }
        Text {
            x: 40; y: 124; width: 1530; height: 38
            text: root.view.plot || ""
            color: "#bbffffff"; font.family: root.fontFamily; font.pixelSize: 26
            elide: Text.ElideRight; maximumLineCount: 1; wrapMode: Text.WordWrap
        }
    }

    // ---- paused ------------------------------------------------------------------------------------
    Item {
        anchors.fill: parent
        visible: !!(root.view.on && root.view.paused)
        // From skin.paragon: Kodi looks in the skin's media before the add-on's.
        Image { anchors.fill: parent; source: root.art("CHANNEL PAUSED BG.png") }
        Label { x: 71; y: 550; width: 885; height: 200; font: 160; color: "black"; align: Text.AlignHCenter; text: "Paused" }
        Label { x: 75; y: 545; width: 885; height: 200; font: 160; align: Text.AlignHCenter; text: "Paused" }
        Label { x: 265; y: 355; width: 400; height: 100; font: 90; color: "#99ffffff"; text: "Channel" }
        Label { x: 655; y: 355; width: 200; height: 100; font: 90; color: "#99ffffff"; text: root.view.channel || "" }
        Image {
            x: 1010; y: 300; width: 835; height: 470
            fillMode: Image.PreserveAspectFit
            source: root.view.on ? root.file(root.view.art || root.view.logo) : ""
        }
    }

    // ---- coming up next -------------------------------------------------------------------------
    Item {
        anchors.fill: parent
        visible: !!(root.view.on && root.view.coming_up)
        Image { anchors.fill: parent; source: root.art("COMING UP BG.png") }
        Image {
            x: 55; y: 633; width: 467; height: 322
            fillMode: Image.PreserveAspectFit
            source: root.view.coming_up ? root.file(root.view.coming_up.image) : ""
            opacity: 0.95
        }
        Label {
            x: 593; y: 829; width: 1340; height: 40; font: 50
            text: root.view.coming_up ? root.view.coming_up.title : ""
        }
    }
}
