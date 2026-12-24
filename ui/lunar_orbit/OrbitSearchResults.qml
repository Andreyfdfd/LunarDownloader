import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: resultsPane

    required property var search
    property bool reducedMotion: false

    function durationText(value) {
        if (value === null || value === undefined)
            return "—"

        let total = Math.floor(value)
        let hours = Math.floor(total / 3600)
        let minutes = Math.floor((total % 3600) / 60)
        let seconds = total % 60

        return (hours > 0
            ? hours + ":" + String(minutes).padStart(2, "0")
            : String(minutes))
            + ":" + String(seconds).padStart(2, "0")
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 16

        RowLayout {
            Layout.fillWidth: true

            Text {
                Layout.fillWidth: true

                text: "Результаты · " +
                      resultsPane.search.model.count +
                      " / " + resultsPane.search.limit

                color: "#F4F4F6"
                font.pixelSize: 22
                font.weight: Font.DemiBold
            }

            OrbitActionButton {

                reducedMotion: resultsPane.reducedMotion
                visible: resultsPane.search.state === "searching"
                text: "Отменить"
                onClicked: resultsPane.search.cancel()
            }

            OrbitActionButton {

                reducedMotion: resultsPane.reducedMotion
                text: "На главную"
                onClicked: resultsPane.search.reset()
            }
        }

        BusyIndicator {
            Layout.alignment: Qt.AlignHCenter
            running: resultsPane.search.state === "searching"
            visible: running
        }

        Text {
            Layout.fillWidth: true
            Layout.fillHeight: resultsPane.search.model.count === 0

            visible: resultsPane.search.state !== "results" 

            text: {
                switch (resultsPane.search.state) {
                case "searching":
                    return "Ищем материалы..."
                case "empty":
                    return "Ничего не найдено."
                case "error":
                    return resultsPane.search.error
                default:
                    return "Поиск остановлен."
                }
            }

            color: "#B8B8C0"
            font.pixelSize: 16
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            wrapMode: Text.WordWrap
        }

        ListView {
            id: resultList
            objectName: "youtubeResultList"

            Layout.fillWidth: true
            Layout.fillHeight: true

            visible: resultsPane.search.model.count > 0
            clip: true
            spacing: 8

            model: resultsPane.search.model
            reuseItems: true
            cacheBuffer: 176

            ScrollBar.vertical: ScrollBar {}

            delegate: Item {
                id: resultRow

                required property int index
                required property var result

                width: resultList.width
                height: 88

                Rectangle {
                    anchors.fill: parent
                    radius: 12

                    color: pointer.containsMouse
                        ? "#242429" : "transparent"

                    border.width: 1

                    border.color:
                        resultsPane.search.selected.id
                        === resultRow.result.id
                        ? "#8F7D24" : "transparent"

                    Behavior on color {
                        enabled: !resultsPane.reducedMotion

                        ColorAnimation {
                            duration: 180
                        }
                    }
                }

                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 16

                    Rectangle {
                        Layout.preferredWidth: 112
                        Layout.preferredHeight: 64

                        radius: 8
                        color: "#19191D"
                        clip: true

                        Text {
                            anchors.centerIn: parent
                            text: "▶"
                            color: "#B8B8C0"
                            font.pixelSize: 22
                        }

                        Image {
                            anchors.fill: parent
                            source: resultRow.result.thumbnail || ""
                            asynchronous: true
                            cache: false
                            sourceSize.width: 224
                            sourceSize.height: 128
                            fillMode: Image.PreserveAspectCrop
                            visible: status === Image.Ready
                        }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 6

                        Text {
                            Layout.fillWidth: true

                            text: resultRow.result.title
                            textFormat: Text.PlainText
                            color: "#F4F4F6"
                            font.pixelSize: 15
                            font.weight: Font.Medium
                            elide: Text.ElideRight
                            maximumLineCount: 1
                        }

                        Text {
                            Layout.fillWidth: true

                            text: resultRow.result.author
                            textFormat: Text.PlainText
                            color: "#B8B8C0"
                            font.pixelSize: 13
                            elide: Text.ElideRight
                        }
                    }

                    Text {
                        text: resultsPane.durationText(
                            resultRow.result.duration
                        )

                        color: "#B8B8C0"
                        font.pixelSize: 13
                    }

                    Text {
                        text: "›"
                        color: "#FFDF00"
                        font.pixelSize: 24
                    }
                }

                MouseArea {
                    id: pointer
                    anchors.fill: parent
                    hoverEnabled: true

                    onClicked:
                        resultsPane.search.select(resultRow.index)
                }
            }
        }


        OrbitActionButton {
            Layout.alignment: Qt.AlignHCenter
            objectName: "showMoreResults"
            visible: resultsPane.search.canShowMore
            reducedMotion: resultsPane.reducedMotion
            text: "Показать ещё"
            onClicked: resultsPane.search.showMore()
        }

        ScrollView {
            id: mediaScroll

            Layout.fillWidth: true

            Layout.preferredHeight: Math.min(
                mediaOptions.implicitHeight,
                Math.max(120, resultsPane.height * 0.58)
            )

            visible: Boolean(resultsPane.search.selected.id)

            clip: true
            contentWidth: availableWidth
            contentHeight: mediaOptions.implicitHeight

            OrbitMediaOptions {
                id: mediaOptions
                objectName: "mediaOptions"

                width: mediaScroll.availableWidth
                height: implicitHeight

                config: resultsPane.search.media
                search: resultsPane.search
                reducedMotion: resultsPane.reducedMotion
            }
        }

    }
}