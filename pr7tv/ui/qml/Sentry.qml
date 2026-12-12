// Paragon Sentry's window (script.paragonsentry resources/skins/Default/720p/paragon_sentry_window.xml), a
// 1280x720 window drawn here at 1920x1080 (scaled 1.5), as Kodi draws a 720p window. `view` is
// pr7tv.sentry.viewer.Sentry.view(): images are local file paths ('' = none), labels are text.
//
// The screen is a portrait one: every rotated control has <animation effect="rotate" end="90" center="auto">,
// about its own centre. Kodi's rotate angles count anticlockwise on the screen (VisibleEffect.cpp's
// CRotateEffect turns the XML's angles negative "to account for our reversed Y axis"), so end="90" is
// rotation -90 here: the art's own words ("CHANNEL:", "PARAGON", the stats panels' "PROCESSOR:") read bottom
// to top, and the title / info labels land in the frame's dark column right of the poster.
//
// Positions are the XML's by Kodi's rules (tests/kodi_layout.py); a group with no size reaches the end of its
// parent: the title / info group is (-168, 262) 1448 x 458, turned about its centre (556, 491). Fonts are
// skin.paragon's (720p Font.xml, names looked up ignoring case): fontsize_N = FontSize_N, Bebas Neue at N px of
// this 720p window (`font: N / 1.5`, KodiLabel's 1080 convention). Not drawn, as Kodi doesn't draw them:
//   * 3015 / 3016 / 3017 / 3021 (channel 2) and 3030 (channel 4's plot): at x 2200..55800, off the screen; their
//     fonts (xxfontsize_N) aren't in the skin, and Kodi's fallback (font13) isn't either: no font, no text
//   * 3007 / 3009 (title / info shadows) and 3003 (station logo): never given anything
//   * 3011 ("Waiting for media..."): <visible>false</visible> wins over the add-on's setVisible(True)
//   * the CD art group (cd3 / cd2 / cdart.png): <visible>Player.HasAudio</visible> is the LOCAL player, and
//     a PR7-TV box showing Sentry isn't playing anything (view.has_audio is false)
// A label's <autoscroll> is a text box's tag: labels ignore it. Document order is drawing order: the
// background (1000), an RGBA frame, is drawn over the art and the channel 2-4 numbers, which show through
// its windows; the flags, title / info and channel number go on top.
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080

    property var view: ({ open: false })
    property string media: ""                 // file URL of ui/media/ (the view's paths are absolute)
    property string fontFamily: "Bebas Neue"
    visible: !!view.open

    function file(path) {
        return path ? "file://" + String(path).split("/").map(encodeURIComponent).join("/") : ""
    }
    function text(name) { return root.view[name] || "" }

    // a Kodi image with <aspectratio>keep</aspectratio>, turned as the XML turns it
    component Art: Image {
        property string path: ""
        source: root.file(path)
        fillMode: Image.PreserveAspectFit
        asynchronous: true
        smooth: true
        sourceSize: Qt.size(Math.max(1, width * 1.5), Math.max(1, height * 1.5))
    }
    // a label of the stats groups: white, black shadow, turned
    component Stat: KodiLabel {
        rotation: -90
        family: root.fontFamily
        color: "white"
        shadow: "black"
        valign: Text.AlignVCenter
    }

    Rectangle { anchors.fill: parent; color: "black" }

    Item {
        id: window
        objectName: "sentryWindow"
        width: 1280; height: 720
        transformOrigin: Item.TopLeft
        scale: 1.5

        Art { objectName: "genre"; x: -102; y: 200; width: 590; height: 332; rotation: -90; path: root.text("genre") }   // 3001
        Art { objectName: "poster"; x: 584; y: -21; width: 517; height: 776; rotation: -90; path: root.text("poster") }  // 3002

        Item {                                                     // channel 2: system
            objectName: "channel2"
            anchors.fill: parent
            visible: !!root.view.channel2
            // 3018 CPU: align right, aligny "left" (not a Kodi aligny: top)
            Stat { objectName: "cpu"; x: 380; y: 275; width: 300; height: 50; font: 120 / 1.5; align: Text.AlignRight
                   valign: Text.AlignTop; text: root.text("cpu") }
            Stat { objectName: "temperature"; x: 560; y: 215; width: 300; height: 50; font: 120 / 1.5   // 3019
                   align: Text.AlignHCenter; text: root.text("temperature") }
            Stat { objectName: "speed"; x: 682; y: 235; width: 300; height: 50; font: 90 / 1.5          // 3020
                   align: Text.AlignHCenter; text: root.text("speed") }
            Stat { objectName: "cache"; x: 800; y: 200; width: 300; height: 50; font: 100 / 1.5         // 3022
                   align: Text.AlignHCenter; text: root.text("cache") }
        }

        Item {                                                     // channel 3: network and memory
            objectName: "channel3"
            anchors.fill: parent
            visible: !!root.view.channel3
            Stat { objectName: "network"; x: 400; y: 255; width: 300; height: 50; font: 100 / 1.5       // 3023
                   align: Text.AlignRight; valign: Text.AlignTop; text: root.text("network") }
            Stat { objectName: "ip"; x: 567; y: 225; width: 300; height: 50; font: 90 / 1.5             // 3024
                   align: Text.AlignHCenter; text: root.text("ip") }
            Stat { objectName: "memory"; x: 682; y: 175; width: 300; height: 50; font: 100 / 1.5        // 3025
                   align: Text.AlignHCenter; text: root.text("memory") }
            Stat { objectName: "memoryTotal"; x: 803; y: 210; width: 300; height: 50; font: 90 / 1.5    // 3026
                   align: Text.AlignHCenter; text: root.text("memory_total") }
        }

        Item {                                                     // channel 4: recently added episodes
            objectName: "channel4"
            anchors.fill: parent
            visible: !!root.view.channel4
            Art { objectName: "stats"; x: 584; y: -21; width: 517; height: 776; rotation: -90; path: root.text("stats") }  // 3031
            Stat { objectName: "dateAdded"; x: 380; y: 305; width: 400; height: 50; font: 70 / 1.5      // 3027
                   align: Text.AlignRight; valign: Text.AlignTop; text: root.text("date_added") }
            Stat { objectName: "seasonEpisode"; x: 577; y: 195; width: 300; height: 50; font: 70 / 1.5  // 3028
                   align: Text.AlignHCenter; text: root.text("season_episode") }
            Stat { objectName: "episodeTitle"; x: 673; y: 270; width: 350; height: 50; font: 50 / 1.5   // 3029
                   align: Text.AlignHCenter; scroll: true; text: root.text("episode_title") }
        }

        Art {                                                      // 3014: music's album art
            objectName: "album"
            x: 729; y: -18; width: 517; height: 775; rotation: -90
            visible: !!root.view.IsMusic
            path: root.text("album")
        }

        Image {                                                    // 1000: the frame, stretched (no aspectratio)
            objectName: "background"
            x: 0; y: 0; width: 1280; height: 720
            source: root.file(root.text("background"))
            asynchronous: true
            sourceSize: Qt.size(1920, 1080)
        }

        Art { objectName: "flagChannels"; x: 355; y: 208; width: 120; height: 305; rotation: -90; path: root.text("flag_channels") }     // 3004
        Art { objectName: "flagCodec"; x: 355; y: 97; width: 120; height: 305; rotation: -90; path: root.text("flag_codec") }            // 3005
        Art { objectName: "flagResolution"; x: 355; y: 318; width: 120; height: 305; rotation: -90; path: root.text("flag_resolution") } // 3006

        Item {                                                     // the title / info group, turned about its centre
            objectName: "titleGroup"
            x: -168; y: 262; width: 1448; height: 458
            rotation: -90
            KodiLabel {                                            // 3008
                objectName: "title"
                x: 597; y: 769; width: 495; height: 30; font: 70 / 1.5
                align: Text.AlignHCenter; valign: Text.AlignVCenter
                family: root.fontFamily; color: "white"; shadow: "#99000000"; scroll: true
                text: root.text("title")
            }
            KodiLabel {                                            // 3010
                objectName: "info"
                x: 326; y: 837; width: 1050; height: 15; font: 40 / 1.5
                align: Text.AlignHCenter; valign: Text.AlignVCenter
                family: root.fontFamily; color: "white"; shadow: "#99000000"
                text: root.text("info")
            }
        }

        Art { objectName: "number"; x: -30; y: 0; width: 1280; height: 720; path: root.text("number") }   // 3013
    }
}
