import QtQuick
import QtQuick.Controls

ComboBox {
    id: control

    property bool reducedMotion: false

    implicitHeight: 42

    leftPadding: 12
    rightPadding: 34

    contentItem: Text {
        text: control.displayText
        color: "#F4F4F6"
        font.pixelSize: 14
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }

    background: Rectangle {
        radius: 10

        color: control.hovered
            ? "#25252B" : "#19191D"

        border.width: 1
        border.color: control.activeFocus
            ? "#FFDF00" : "#303036"

        Behavior on color {
            enabled: !control.reducedMotion

            ColorAnimation {
                duration: 180
            }
        }
    }

    indicator: Text {
        x: control.width - 26
        y: (control.height - height) / 2

        text: "⌄"
        color: "#D4B52C"
        font.pixelSize: 18
    }

    delegate: ItemDelegate {
        id: option

        required property int index
        required property var modelData

        width: control.width
        height: 38

        highlighted: control.highlightedIndex === index

        contentItem: Text {
            text: String(option.modelData)
            color: "#F4F4F6"
            font.pixelSize: 14
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }

        background: Rectangle {
            radius: 8

            color: option.highlighted
                ? "#303036" : "transparent"
        }
    }

    popup: Popup {
        y: control.height + 5
        width: control.width
        padding: 5

        implicitHeight: Math.min(
            contentItem.implicitHeight + 10, 300
        )

        contentItem: ListView {
            clip: true
            implicitHeight: contentHeight

            model: control.popup.visible
                ? control.delegateModel : null

            currentIndex: control.highlightedIndex

            ScrollIndicator.vertical: ScrollIndicator {}
        }

        background: Rectangle {
            radius: 12
            color: "#202025"
            border.color: "#383840"
        }
    }
}