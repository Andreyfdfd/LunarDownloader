import QtQuick
import QtQuick.Controls

Item {
    id: nav

    property int currentIndex: 0
    property bool compact: false
    property bool reducedMotion: false

    signal requested(int index)

    readonly property var names: [
        "Главная", "YouTube", "Яндекс Музыка",
        "Загрузки", "История", "Настройки"
    ]

    width: compact ? 76 : 196

    Text {
        x: nav.compact ? 22 : 26
        y: 34
        text: nav.compact ? "L" : "LUNAR"
        font.family: "Segoe UI"
        font.pixelSize: 25
        font.weight: Font.DemiBold
        font.letterSpacing: 4
        color: "#F4F4F6"
    }

    Text {
        x: 27
        y: 69
        visible: !nav.compact
        text: "D O W N L O A D E R"
        font.pixelSize: 9
        color: "#85858F"
    }

    Rectangle {
        x: 12
        y: 132 + nav.currentIndex * 51
        width: 3
        height: 30
        radius: 2
        color: "#FFDF00"

        Behavior on y {
            enabled: !nav.reducedMotion
            NumberAnimation {
                duration: 270
                easing.type: Easing.OutCubic
            }
        }
    }

    Repeater {
        model: nav.names

        delegate: AbstractButton {
            id: entry

            required property int index
            required property string modelData

            x: 20
            y: 125 + index * 51
            width: nav.width - 30
            height: 44
            hoverEnabled: true

            Accessible.name: modelData

            background: Rectangle {
                radius: 12
                color: nav.currentIndex === entry.index
                    ? "#202025"
                    : entry.hovered ? "#1B1B20" : "transparent"

                border.width: entry.activeFocus ? 1 : 0
                border.color: "#FFDF00"

                Behavior on color {
                    enabled: !nav.reducedMotion
                    ColorAnimation { duration: 180 }
                }
            }

            contentItem: Item {
                Canvas {
                    id: glyph

                    x: 14
                    anchors.verticalCenter: parent.verticalCenter
                    width: 20
                    height: 20

                    property color ink:
                        nav.currentIndex === entry.index
                        ? "#FFDF00" : "#A0A0AA"

                    onInkChanged: requestPaint()

                    onPaint: {
                        let c = getContext("2d")
                        c.reset()
                        c.strokeStyle = ink
                        c.lineWidth = 1.6
                        c.lineCap = "round"
                        c.lineJoin = "round"
                        c.beginPath()

                        switch (entry.index) {
                        case 0:
                            c.moveTo(2, 9)
                            c.lineTo(10, 2)
                            c.lineTo(18, 9)
                            c.lineTo(16, 9)
                            c.lineTo(16, 18)
                            c.lineTo(4, 18)
                            c.lineTo(4, 9)
                            break
                        case 1:
                            c.rect(2, 4, 16, 12)
                            c.moveTo(8, 7)
                            c.lineTo(13, 10)
                            c.lineTo(8, 13)
                            c.closePath()
                            break
                        case 2:
                            c.moveTo(7, 15)
                            c.lineTo(7, 4)
                            c.lineTo(17, 2)
                            c.lineTo(17, 13)
                            c.moveTo(7, 15)
                            c.arc(4, 15, 3, 0, Math.PI * 2)
                            c.moveTo(17, 13)
                            c.arc(14, 13, 3, 0, Math.PI * 2)
                            break
                        case 3:
                            c.moveTo(10, 2)
                            c.lineTo(10, 13)
                            c.moveTo(5, 8)
                            c.lineTo(10, 13)
                            c.lineTo(15, 8)
                            c.moveTo(3, 16)
                            c.lineTo(3, 18)
                            c.lineTo(17, 18)
                            c.lineTo(17, 16)
                            break
                        case 4:
                            c.arc(10, 10, 8, 0, Math.PI * 2)
                            c.moveTo(10, 5)
                            c.lineTo(10, 10)
                            c.lineTo(14, 12)
                            break
                        default:
                            c.arc(10, 10, 7, 0, Math.PI * 2)
                            c.moveTo(13, 10)
                            c.arc(10, 10, 3, 0, Math.PI * 2)
                        }

                        c.stroke()
                    }
                }

                Text {
                    x: 45
                    anchors.verticalCenter: parent.verticalCenter
                    visible: !nav.compact
                    text: entry.modelData
                    color: nav.currentIndex === entry.index
                        ? "#F4F4F6" : "#A5A5AF"
                    font.family: "Segoe UI"
                    font.pixelSize: 13
                }
            }

            onClicked: nav.requested(index)
        }
    }

    Text {
        x: 26
        y: nav.height - 42
        visible: !nav.compact
        text: "LUNAR PROJECT"
        font.pixelSize: 10
        font.letterSpacing: 2
        color: "#686872"
    }
}