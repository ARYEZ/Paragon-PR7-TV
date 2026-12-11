// The TV overlay: what's drawn over the picture. A port of Paragon TV's
// script.paragontv.TVOverlay.xml (1920x1080 coordinates, scaled to the screen).
// It only draws; ScreenState (state.py) decides what, as `view`.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080

    property var view: ({ on: false })
    property var favorite: null        // a favorite show's pop-up: {title, channel, image, logo} or null
    property string media: ""          // file URL of pr7tv/ui/media/, ending in /
    property string fontFamily: "Bebas Neue"

    // channel 99's pages and properties ({props, time, date}: pr7tv/channel99/hub.py), or null off 99
    readonly property var c99: root.view.on && root.view.channel99 ? root.view.channel99 : null
    readonly property bool channel99: !!(root.c99 && root.c99.props && root.c99.props["PTV.Channel99"] === "true")

    function file(path) { return path ? "file://" + path : "" }
    function art(name) { return root.media ? root.media + name : "" }

    // Kodi's labels (KodiLabel.qml): `font` is the FontSize_ number from Paragon's window. Every label
    // below is at its rectangle as Kodi works it out from the window with the Paragon skin's defaults
    // filled in (a label with no height or aligny gets 30 and centre: tests/kodi_layout.py), with the
    // XML's colour and shadow; tests/test_qml_layout.py checks them against the window files.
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
        // Channel 99 (PTV.Channel99): LOADING BG in place of the music screen's, and no time, title or artist;
        // its pages (Channel99.qml) come and go over it
        Image { anchors.fill: parent; source: root.art("MUSIC VIZ BG.png"); visible: !root.channel99 }
        Image { anchors.fill: parent; source: root.art("LOADING BG.png"); visible: root.channel99 }
        Label {   // time left: a black copy behind, as Paragon's
            visible: !root.channel99
            x: -46; y: 660; width: 690; height: 180; font: 115; color: "black"; shadow: "#55000000"
            align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.view.music ? root.view.music.time_left : ""
        }
        Label {
            visible: !root.channel99
            x: -40; y: 655; width: 690; height: 180; font: 115; shadow: "#55000000"
            align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.view.music ? root.view.music.time_left : ""
        }
        Label {
            visible: !root.channel99
            x: 590; y: 728; width: 1290; height: 45; font: 90; shadow: "black"; valign: Text.AlignVCenter; scroll: true
            text: root.view.music ? root.view.music.title : ""
        }
        Label {
            visible: !root.channel99
            x: 592; y: 818; width: 1290; height: 45; font: 60; color: "#99ffffff"; shadow: "#55000000"
            valign: Text.AlignVCenter; text: root.view.music ? root.view.music.artist : ""
        }
    }

    // ---- the channel bug: the logo, faint, bottom right ---------------------------------------
    Image {
        x: 1920 - 240; y: 1080 - 200; width: 235; height: 235
        fillMode: Image.PreserveAspectFit
        source: root.view.on ? root.file(root.view.bug) : ""
        // Paragon TV's bug picture (cache/ChannelBug: the logo 40 % opaque) at the skin's 25 %, or the logo at 10 %
        opacity: root.view.bug_opacity || 0.1
        visible: source != ""
    }

    // ---- the info bar, with the channel number ----------------------------------------------
    Item {
        anchors.fill: parent
        visible: !!(root.view.on && root.view.info)
        Image { anchors.fill: parent; source: root.art("PARAGON MAIN OVERLAY BG.png") }
        Image {   // no aspectratio in the XML: Kodi stretches it
            x: 1610; y: 20; width: 275; height: 155
            source: root.view.on ? root.file(root.view.logo) : ""
            opacity: 0.5
        }
        // The channel number, black behind and white in front. Their group sits 51 px left and has no
        // width, so it reaches 51 px past the right edge: "290r" is 1630, not 1579.
        Label {
            x: 1630; y: 34; width: 230; height: 120; font: 120; color: "black"
            align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.view.label || ""
        }
        Label {
            x: 1633; y: 30; width: 230; height: 120; font: 120
            align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.view.label || ""
        }
        // The window also has the status, title, episode and plot (502-505), which Paragon TV fills in,
        // but with an empty <font/>: Kodi gives them no font and draws nothing (GUIFontManager::GetFont,
        // GUITextLayout::Render). So nothing here either.
    }

    // ---- paused ------------------------------------------------------------------------------------
    Item {
        id: pausedGroup
        anchors.fill: parent
        // group 104: fades in and out over 200 ms (Visible / Hidden), still showing its picture as it goes
        property bool shown: !!(root.view.on && root.view.paused)
        property string picture: ""
        onShownChanged: if (shown) picture = root.view.art || root.view.logo || ""
        opacity: shown ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 200 } }
        // From skin.paragon: Kodi looks in the skin's media before the add-on's.
        Image { anchors.fill: parent; source: root.art("CHANNEL PAUSED BG.png") }
        // No heights in the window: the Paragon skin's default label (height 30, centred) fills them in.
        Label {
            x: 71; y: 550; width: 885; height: 30; font: 160; color: "black"; shadow: "black"
            align: Text.AlignHCenter; valign: Text.AlignVCenter; text: "Paused"
        }
        Label {
            x: 75; y: 545; width: 885; height: 30; font: 160; shadow: "black"
            align: Text.AlignHCenter; valign: Text.AlignVCenter; text: "Paused"
        }
        Label {
            x: 265; y: 355; width: 400; height: 30; font: 90; color: "#99ffffff"; shadow: "black"
            valign: Text.AlignVCenter; text: "Channel"
        }
        Label {
            x: 655; y: 355; width: 200; height: 30; font: 90; color: "#99ffffff"; shadow: "black"
            valign: Text.AlignVCenter; text: root.view.channel || ""
        }
        Image {
            x: 1010; y: 300; width: 835; height: 470
            fillMode: Image.PreserveAspectFit
            source: pausedGroup.shown ? root.file(root.view.art || root.view.logo) : root.file(pausedGroup.picture)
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
            x: 593; y: 829; width: 1340; height: 40; font: 50; shadow: "black"; valign: Text.AlignVCenter; scroll: true
            text: root.view.coming_up ? root.view.coming_up.title : ""
        }
    }

    // ---- a favorite show's pop-up (Favorites: PTV.FavoriteShow) ----------------------------------
    Item {
        anchors.fill: parent
        visible: !!root.favorite
        Image { anchors.fill: parent; source: root.art("FAVORITES BG.png") }
        Image {
            x: 55; y: 633; width: 467; height: 322
            fillMode: Image.PreserveAspectFit
            source: root.favorite ? root.file(root.favorite.image) : ""
            opacity: 0.95
        }
        Image {
            x: 55; y: 633; width: 467; height: 322
            fillMode: Image.PreserveAspectFit
            source: root.art("faded.png")
        }
        Label {
            x: 593; y: 829; width: 1340; height: 40; font: 50; shadow: "black"; valign: Text.AlignVCenter; scroll: true
            text: root.favorite ? root.favorite.title : ""
        }
        Image {   // the show's channel's logo, faint (no aspectratio: stretched)
            x: 1610; y: 20; width: 275; height: 155
            source: root.favorite ? root.file(root.favorite.logo) : ""
            opacity: 0.5
        }
        // its channel number, black behind and white in front, as the info bar's
        Label {
            x: 1630; y: 34; width: 230; height: 120; font: 120; color: "black"
            align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.favorite ? String(root.favorite.channel) : ""
        }
        Label {
            x: 1633; y: 30; width: 230; height: 120; font: 120
            align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.favorite ? String(root.favorite.channel) : ""
        }
    }

    // ---- channel 99's pages: over everything above, as the window's channel-99 groups --------------------
    Channel99 {
        media: root.media
        fontFamily: root.fontFamily
        props: root.c99 ? root.c99.props : ({})
        clock: root.c99 ? root.c99.time : ""
        date: root.c99 ? root.c99.date : ""
    }
}
