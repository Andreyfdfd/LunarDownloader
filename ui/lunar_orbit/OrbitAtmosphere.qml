import QtQuick

Item {
    id: atmosphere
    objectName: "orbitAtmosphere"

    property bool reducedMotion: false
    property bool windowAvailable: true

    readonly property bool ambientRunning:
        windowAvailable && visible && !reducedMotion

    property real ambientPhase: 0

    Rectangle {
        anchors.fill: parent

        gradient: Gradient {
            GradientStop {
                position: 0
                color: "#16161B"
            }

            GradientStop {
                position: 0.65
                color: "#111114"
            }

            GradientStop {
                position: 1
                color: "#0D0D10"
            }
        }
    }

    Canvas {
        id: light

        anchors.fill: parent

        opacity: 0.92 +
            0.08 * Math.cos(atmosphere.ambientPhase * Math.PI * 2)

        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()

        onPaint: {
            let c = getContext("2d")
            c.reset()
            c.clearRect(0, 0, width, height)

            let x = width * 0.68
            let y = height * 0.24
            let r = Math.max(width, height) * 0.55

            let glow = c.createRadialGradient(
                x, y, 0, x, y, r
            )

            glow.addColorStop(0, "rgba(165,126,37,0.10)")
            glow.addColorStop(0.45, "rgba(95,71,29,0.045)")
            glow.addColorStop(1, "rgba(0,0,0,0)")

            c.fillStyle = glow
            c.fillRect(0, 0, width, height)
        }
    }

    Canvas {
        anchors.fill: parent

        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()

        onPaint: {
            let c = getContext("2d")
            c.reset()
            c.clearRect(0, 0, width, height)

            for (let i = 0; i < 38; i++) {
                let px = ((i * 193 + 47) % 997) / 997 * width
                let py = ((i * 137 + 71) % 991) / 991 * height

                c.fillStyle = i % 7 === 0
                    ? "rgba(220,188,115,0.25)"
                    : "rgba(170,170,190,0.10)"

                c.beginPath()
                c.arc(
                    px, py,
                    i % 7 === 0 ? 1.2 : 0.65,
                    0, Math.PI * 2
                )
                c.fill()
            }
        }
    }

    Item {
        x: atmosphere.width * 0.79
        y: atmosphere.height * 0.36

        width: Math.min(
            atmosphere.width,
            atmosphere.height
        ) * 0.8

        height: width

        transform: Translate {
            x: -parent.width / 2
            y: -parent.height / 2
        }

        rotation: 2.5 * Math.sin(
            atmosphere.ambientPhase * Math.PI * 2
        )

        Canvas {
            anchors.fill: parent

            onWidthChanged: requestPaint()
            onHeightChanged: requestPaint()

            onPaint: {
                let c = getContext("2d")
                c.reset()
                c.clearRect(0, 0, width, height)

                let radius = width * 0.3

                c.lineWidth = 1

                for (let i = 0; i < 3; i++) {
                    c.beginPath()
                    c.strokeStyle = "rgba(200,165,80,0.045)"

                    c.arc(
                        width / 2,
                        height / 2,
                        radius + i * 36,
                        Math.PI * 0.65,
                        Math.PI * 1.92
                    )

                    c.stroke()
                }
            }
        }
    }

    Repeater {
        model: 12

        delegate: Rectangle {
            required property int index

            readonly property real angle:
                atmosphere.ambientPhase * Math.PI * 2 +
                index * 1.73

            width: index % 4 === 0 ? 2 : 1
            height: width
            radius: width / 2

            x: ((index * 193 + 83) % 997) / 997 *
                atmosphere.width + 12 * Math.sin(angle)

            y: ((index * 137 + 53) % 991) / 991 *
                atmosphere.height + 9 * Math.cos(angle)

            color: index % 4 === 0
                ? "#D5B56E" : "#B8B8C0"

            opacity: 0.11 + 0.07 * Math.sin(angle)
        }
    }

    Timer {
        id: ambientClock
        objectName: "ambientClock"

        interval: 50
        repeat: true
        running: atmosphere.ambientRunning

        onTriggered: {
            atmosphere.ambientPhase =
                (atmosphere.ambientPhase + interval / 24000) % 1
        }
    }
}