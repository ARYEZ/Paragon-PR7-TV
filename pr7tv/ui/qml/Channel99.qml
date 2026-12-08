// Channel 99's pages: a port of the seven channel-99 groups of Paragon TV's script.paragontv.TVOverlay.xml
// (1920x1080), drawn over the overlay in the window's order. `props` holds Paragon TV's home-window properties
// (pr7tv/channel99/hub.py); each page shows while its gate is "true", as the window's <visible> conditions.
// Every label is at its rectangle as Kodi works it out (tests/test_qml_layout.py checks them).
import QtQuick

Item {
    id: root
    width: 1920
    height: 1080

    property var props: ({})
    property string media: ""
    property string fontFamily: "Bebas Neue"
    property string clock: ""          // System.Time
    property string date: ""           // System.Date

    function p(name) { var v = root.props ? root.props[name] : ""; return v === undefined || v === null ? "" : String(v) }
    function on(name) { return root.p(name) === "true" }
    function art(name) { return root.media ? root.media + name : "" }
    // a picture property: a file on the box or an address; Kodi's own DefaultVideo.png isn't here (nothing drawn)
    function picture(value) {
        if (!value || value === "DefaultVideo.png") return ""
        if (value.indexOf("http") === 0 || value.indexOf("file:") === 0) return value
        return value.charAt(0) === "/" ? "file://" + value : ""
    }
    // Paragon TV's weather pictures (resources/weather, the same files)
    function weather(name) { return name ? root.art("weather/" + name) : "" }

    component Label: KodiLabel { family: root.fontFamily }
    // a library or internet picture (Kodi's image://): Kodi draws its texture cache's copy, made to fit
    // 1280x720 (imageres 720), not the file itself; never made bigger
    component Cached: Image {
        fillMode: Image.PreserveAspectFit
        sourceSize.width: 1280
        sourceSize.height: 720
    }

    // ---- the weather across the bottom (every page has its own copy) ------------------------------------
    component Weather: Item {
        id: weatherPanel
        property string header: ""
        property bool clockFace: false       // the Recently Added / Server / MySQL pages: the time and date
        anchors.fill: parent
        visible: root.on("PTV.Weather")
        Image { anchors.fill: parent; source: root.art("WEATHER BG.png") }
        Image { anchors.fill: parent; source: root.art(weatherPanel.header) }
        Image {
            x: 55; y: 615; width: 475; height: 355
            fillMode: Image.PreserveAspectFit
            sourceSize.width: 475; sourceSize.height: 355     // shrunk once on loading (see the hourly pictures)
            source: root.weather(root.p("PTV.Weather.CurrentIcon"))
        }
        Image { anchors.fill: parent; source: root.art("WEATHER BG TINT.png") }
        Label {
            visible: !weatherPanel.clockFace
            x: -119; y: 504; width: 800; height: 520; font: 170; color: "black"; shadow: "#99000000"
            align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.p("PTV.Weather.Temperature")
        }
        Label {
            visible: !weatherPanel.clockFace
            x: -115; y: 500; width: 800; height: 520; font: 170; shadow: "#99000000"
            align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.p("PTV.Weather.Temperature")
        }
        Label {
            visible: weatherPanel.clockFace
            x: -109; y: 531; width: 800; height: 520; font: 110; color: "black"; shadow: "#99000000"
            align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.clock
        }
        Label {
            visible: weatherPanel.clockFace
            x: -105; y: 535; width: 800; height: 520; font: 110; shadow: "#99000000"
            align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.clock
        }
        Label {
            x: -10; y: 880; width: 600; height: 40; font: 30; shadow: "#99000000"
            align: Text.AlignHCenter; valign: Text.AlignVCenter
            text: weatherPanel.clockFace ? root.date : root.p("PTV.Weather.Conditions")
        }
        // the hourly strip: five columns (their groups are hand-placed, so the icons sit a little differently)
        Repeater {
            model: [[597, 550, 630], [865, 820, 900], [1132, 1092, 1172], [1398, 1358, 1438], [1665, 1620, 1700]]
            Item {
                anchors.fill: parent
                Image {     // fallback="Electronic.png": when there's no picture, or no such file
                    x: modelData[0]; y: 710; width: 253; height: 160
                    // The pictures are 1000x563, a quarter of this across: the graphics card shrinking them
                    // that much as it draws reads one pixel in four and they came out grainy (the owner, on
                    // the master). Shrunk once, smoothly, as they load (to 284x160, their own shape, then
                    // squeezed to the box as Kodi's stretch does).
                    sourceSize.width: 284; sourceSize.height: 160
                    property string named: root.weather(root.p("PTV.Weather.Hour" + index + ".Icon"))
                    property bool missing: false
                    onNamedChanged: missing = false
                    source: named && !missing ? named : root.art("Electronic.png")
                    onStatusChanged: if (status === Image.Error && named && !missing) missing = true
                }
                Image { x: modelData[0]; y: 710; width: 253; height: 160; source: root.art("WEATHER ICON TINT.png") }
                Label {
                    x: modelData[1]; y: 715; width: 188; height: 30; font: 20
                    align: Text.AlignHCenter; valign: Text.AlignVCenter; text: root.p("PTV.Weather.Hour" + index + ".Time")
                }
                Label {
                    x: modelData[2]; y: 825; width: 188; height: 30; font: 20
                    align: Text.AlignRight; valign: Text.AlignVCenter; text: root.p("PTV.Weather.Hour" + index + ".Temp")
                }
            }
        }
    }

    // a list line of the right-hand column: one label for each colour, as the window has
    component Line: Label {
        width: 500; height: 32; font: 22; valign: Text.AlignVCenter; scroll: true
    }

    // ---- 1. the calendar: AIRING TODAY / THIS WEEK ---------------------------------------------------
    Item {
        anchors.fill: parent
        visible: root.on("PTV.Calendar")
        Weather { header: "SonRad.png" }
        Cached {
            x: 100; y: 200; width: 320; height: 400
            source: root.picture(root.p("PTV.Calendar.Today.Poster"))
        }
        Label {
            x: 460; y: 250; width: 850; height: 70; font: 70; valign: Text.AlignVCenter; scroll: true
            text: root.p("PTV.Calendar.Today.Title")
        }
        Label {
            x: 462; y: 340; width: 750; height: 40; font: 28; color: "#ffaaaaaa"; valign: Text.AlignVCenter
            scroll: true; text: root.p("PTV.Calendar.Today.Episode")
        }
        Label {
            x: 462; y: 375; width: 750; height: 40; font: 24; valign: Text.AlignVCenter
            text: root.p("PTV.Calendar.Today.Status")
        }
        Repeater {
            model: 10
            Item {
                anchors.fill: parent
                property string line: root.p("PTV.Calendar.Week." + (index + 1))
                property bool owned: root.on("PTV.Calendar.Week." + (index + 1) + ".InLibrary")
                Line { x: 1330; y: 250 + 40 * index; visible: parent.line !== "" && parent.owned; text: "• " + parent.line }
                Line {
                    x: 1330; y: 250 + 40 * index; color: "#44ffffff"; visible: parent.line !== "" && !parent.owned
                    text: "• " + parent.line
                }
            }
        }
    }

    // ---- 2. recently added: NEWEST VIDEOS / PREVIOUSLY ADDED ---------------------------------------
    Item {
        id: recentPage
        anchors.fill: parent
        visible: root.on("PTV.RecentlyAdded")
        Weather { header: "NewPrev.png"; clockFace: true }
        Item {      // <animation effect="fade" time="500">VisibleChange</animation>
            anchors.fill: parent
            opacity: recentPage.visible ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 500 } }
            Cached {
                x: 100; y: 200; width: 320; height: 400
                source: root.picture(root.p("PTV.Recent.Featured.Poster"))
            }
            Label {
                x: 460; y: 250; width: 850; height: 70; font: 70; valign: Text.AlignVCenter; scroll: true
                text: root.p("PTV.Recent.Featured.Title")
            }
            Label {
                x: 462; y: 340; width: 750; height: 40; font: 28; color: "#ffaaaaaa"; valign: Text.AlignVCenter
                scroll: true; visible: text !== ""; text: root.p("PTV.Recent.Featured.EpisodeTitle")
            }
            Label {
                x: 462; y: 385; width: 750; height: 160; font: 18; wrap: true; autoscroll: true
                text: root.p("PTV.Recent.Featured.Plot")
            }
        }
        Rectangle {   // white.png, colordiffuse 88000000: the poster darkened when it's been watched
            x: 100; y: 200; width: 320; height: 400; color: "#88000000"
            visible: root.p("PTV.Recent.Featured.Watched") === "True"
        }
        Repeater {
            model: 5
            Item {
                anchors.fill: parent
                property string line: root.p("PTV.Recent.List." + (index + 1))
                property bool watched: root.p("PTV.Recent.List." + (index + 1) + ".Watched") === "True"
                Line {
                    x: 1330; y: 250 + 40 * index; color: "#66ffffff"; visible: parent.line !== "" && parent.watched
                    text: "• " + parent.line
                }
                Line { x: 1330; y: 250 + 40 * index; visible: parent.line !== "" && !parent.watched; text: "• " + parent.line }
            }
        }
    }

    // ---- 3. recommendations: SPOTLIGHT / CATCH IT ON ------------------------------------------------
    Item {
        id: spotlightPage
        anchors.fill: parent
        visible: root.on("PTV.Recommendations")
        Weather { header: "Spotlight.png" }
        Item {
            anchors.fill: parent
            opacity: spotlightPage.visible ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 500 } }
            Cached {
                x: 100; y: 200; width: 320; height: 400
                source: root.picture(root.p("PTV.Recommendations.Featured.Poster"))
            }
            Label {
                x: 462; y: 250; width: 820; height: 70; font: 70; valign: Text.AlignVCenter; scroll: true
                text: root.p("PTV.Recommendations.Featured.Title")
            }
            Label {
                x: 464; y: 340; width: 750; height: 40; font: 32; color: "#ffcccccc"; valign: Text.AlignVCenter
                scroll: true; visible: root.p("PTV.Recommendations.Featured.Type") === "Audio Track"
                text: root.p("PTV.Recommendations.Featured.Subtitle")
            }
            Label {
                x: 464; y: 340; width: 750; height: 40; font: 28; color: "#ffaaaaaa"; valign: Text.AlignVCenter
                scroll: true; visible: text !== ""; text: root.p("PTV.Recommendations.Featured.EpisodeTitle")
            }
            Label {
                x: 464; y: 340; width: 750; height: 40; font: 28; color: "#ffaaaaaa"; valign: Text.AlignVCenter
                visible: text !== ""; text: root.p("PTV.Recommendations.Featured.MPAA")
            }
            Label {
                x: 464; y: 385; width: 750; height: 160; font: 18; wrap: true; autoscroll: true
                text: root.p("PTV.Recommendations.Featured.Plot")
            }
            Image {
                x: 1345; y: 250; width: 500; height: 300
                fillMode: Image.PreserveAspectFit
                source: root.picture(root.p("PTV.Recommendations.GenreArtwork"))
            }
            Label {
                x: 1345; y: 570; width: 500; height: 50; font: 30; align: Text.AlignHCenter; valign: Text.AlignVCenter
                scroll: true; scrollSuffix: ""; text: root.p("PTV.Recommendations.AirtimeInfo")
            }
        }
    }

    // ---- 4. the server: SERVER NAME / CAPACITY ---------------------------------------------------------
    Item {
        anchors.fill: parent
        visible: root.on("PTV.ServerStats")
        Weather { header: "ServStats.png"; clockFace: true }
        Label { x: 462; y: 240; width: 500; height: 90; font: 70; valign: Text.AlignVCenter; text: root.p("PTV.ServerStats.Name") }
        Label {
            x: 462; y: 340; width: 500; height: 50; font: 38; color: "#ffcccccc"; valign: Text.AlignVCenter
            text: "Uptime: " + root.p("PTV.ServerStats.Uptime")
        }
        Label { x: 462; y: 392; width: 500; height: 40; font: 30; valign: Text.AlignVCenter; text: "CPU: " + root.p("PTV.ServerStats.CPUTemp") }
        Label {
            x: 462; y: 435; width: 500; height: 40; font: 30; valign: Text.AlignVCenter
            text: "CPU Usage: " + root.p("PTV.ServerStats.CPUUsage")
        }
        Label { x: 462; y: 478; width: 500; height: 40; font: 30; valign: Text.AlignVCenter; text: "RAM: " + root.p("PTV.ServerStats.RAMUsage") }
        Label {
            x: 462; y: 520; width: 600; height: 40; font: 30; valign: Text.AlignVCenter
            text: "Array: " + root.p("PTV.ServerStats.Array.Used") + " / " + root.p("PTV.ServerStats.Array.Total")
                  + " (" + root.p("PTV.ServerStats.Array.Percent") + "%)"
        }
        Repeater {
            model: 5
            Label {
                property string disk: "PTV.ServerStats.Disk." + (index + 1)
                x: 1330; y: 250 + 40 * index; width: 500; height: 32; font: 22; valign: Text.AlignVCenter
                visible: root.p(disk + ".Name") !== ""
                text: "• " + root.p(disk + ".Name") + ": " + root.p(disk + ".Percent") + "% (" + root.p(disk + ".Used")
                      + "/" + root.p(disk + ".Total") + ")"
            }
        }
        Label {
            x: 1330; y: 470; width: 500; height: 32; font: 22; valign: Text.AlignVCenter
            visible: root.p("PTV.ServerStats.Cache.Percent") !== ""
            text: "• Cache: " + root.p("PTV.ServerStats.Cache.Percent") + "% (" + root.p("PTV.ServerStats.Cache.Used") + "/"
                  + root.p("PTV.ServerStats.Cache.Total") + ") - " + root.p("PTV.ServerStats.Cache.Temp")
        }
    }

    // ---- 7 (drawn here, as in the window). knowledge: PARAGON PROFESSOR / ARTICLE INFO --------------------
    Item {
        id: knowledgePage
        anchors.fill: parent
        visible: root.on("PTV.ShowWikipedia")
        Weather { header: "ParaProf.png" }
        Label {
            x: 463; y: 250; width: 820; height: 70; font: 70; valign: Text.AlignVCenter; scroll: true
            text: root.p("PTV.Wikipedia.Title")
        }
        Label {
            x: 463; y: 348; width: 780; height: 283; font: 18; wrap: true; autoscroll: true
            text: root.p("PTV.Wikipedia.Text")
        }
        Cached {
            x: 1355; y: 265; width: 500; height: 280
            source: root.picture(root.p("PTV.Wikipedia.Image"))
            opacity: knowledgePage.visible ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 500 } }
        }
        Label { x: 1390; y: 580; width: 500; height: 32; font: 30; color: "#ffb4b4b4"; valign: Text.AlignVCenter; text: "Last Updated:" }
        Label { x: 1610; y: 580; width: 500; height: 32; font: 30; valign: Text.AlignVCenter; text: root.p("PTV.Wikipedia.Date") }
    }

    // ---- 5. the library (Paragon TV's MySQL page): SERVER NAME / LIBRARY TOTALS -------------------------
    Item {
        anchors.fill: parent
        visible: root.on("PTV.MySQLStats")
        Weather { header: "MySql.png"; clockFace: true }
        Label { x: 462; y: 240; width: 500; height: 90; font: 70; valign: Text.AlignVCenter; text: root.p("PTV.MySQLStats.Name") }
        Label {
            x: 462; y: 340; width: 500; height: 50; font: 38; color: "#ffcccccc"; valign: Text.AlignVCenter
            text: "Uptime: " + root.p("PTV.MySQLStats.Uptime")
        }
        Label { x: 462; y: 392; width: 500; height: 40; font: 30; valign: Text.AlignVCenter; text: "CPU: " + root.p("PTV.MySQLStats.CPUUsage") }
        Label {
            x: 462; y: 435; width: 500; height: 40; font: 30; valign: Text.AlignVCenter
            text: "Memory: " + root.p("PTV.MySQLStats.MemoryUsage")
        }
        Label {
            x: 462; y: 478; width: 600; height: 40; font: 30; valign: Text.AlignVCenter
            text: "Network: " + root.p("PTV.MySQLStats.NetworkIO")
        }
        Label {
            x: 462; y: 520; width: 600; height: 40; font: 30; valign: Text.AlignVCenter
            text: "Active Connections: " + root.p("PTV.MySQLStats.ActiveConnections")
        }
        Repeater {
            model: [["Movies: ", "Movies"], ["TV Shows: ", "TVShows"], ["Episodes: ", "Episodes"], ["Files: ", "Files"]]
            Label {
                x: 1335; y: 242 + 30 * index; width: 500; height: 32; font: 20; color: "#ffcccccc"; valign: Text.AlignVCenter
                text: modelData[0] + root.p("PTV.MySQLStats." + modelData[1])
            }
        }
        Repeater {     // three rows; "Connected" placed by hand in each
            model: [1565, 1605, 1595]
            Item {
                anchors.fill: parent
                property string client: "PTV.MySQLStats.Client." + (index + 1)
                Label {
                    x: 1335; y: 387 + 50 * index; width: 400; height: 32; font: 38; color: "#ff888888"; valign: Text.AlignVCenter
                    visible: root.p(parent.client + ".Name") !== ""; text: root.p(parent.client + ".Name") + ":"
                }
                Label {
                    x: modelData; y: 387 + 50 * index; width: 300; height: 32; font: 38; valign: Text.AlignVCenter
                    visible: root.p(parent.client + ".Online") === "true"; text: "Connected"
                }
                Label {
                    x: 1685; y: 387 + 50 * index; width: 300; height: 32; font: 38; color: "#ff888888"; valign: Text.AlignVCenter
                    visible: root.p(parent.client + ".Online") === "false"; text: "Offline"
                }
            }
        }
    }

    // ---- 6. the box: CLIENT NAME / SYSTEM INFO (fades in and out, 300 ms) ---------------------------
    Item {
        id: boxPage
        anchors.fill: parent
        property bool shown: root.on("PTV.KodiBoxStats")
        opacity: shown ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 300 } }
        Weather { header: "KodiBox.png" }
        Label { x: 462; y: 245; width: 800; height: 80; font: 70; valign: Text.AlignVCenter; text: root.p("PTV.KodiBoxStats.Name") }
        Repeater {
            model: ["Uptime", "CPUTemp", "KodiStatus", "MemoryUsage", "NetworkIO"]
            Label {
                x: 462; y: 345 + 50 * index; width: 800; height: 40; font: 32; valign: Text.AlignVCenter
                text: root.p("PTV.KodiBoxStats." + modelData)
            }
        }
        Repeater {
            model: ["LibreELECVersion", "IPAddress", "RootUsage"]
            Label {
                x: 1337; y: 245 + 40 * index; width: 900; height: 35; font: 28; valign: Text.AlignVCenter
                text: root.p("PTV.KodiBoxStats." + modelData)
            }
        }
        Repeater {
            model: 4
            Label {
                x: 1337; y: 380 + 35 * index; width: 900; height: 30; font: 28; valign: Text.AlignVCenter
                text: root.p("PTV.KodiBoxStats.Core" + index)
            }
        }
    }
}
